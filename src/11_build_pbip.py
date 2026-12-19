"""
Phase 5 - Generate the Power BI project (PBIP: TMDL semantic model + PBIR report).

Writes dashboard/AIJobMarket.pbip, dashboard/AIJobMarket.SemanticModel/ and dashboard/AIJobMarket.Report/.
Data comes from data/processed/powerbi/*.csv (src/10_export_powerbi.py). OWID is not included.
Re-running overwrites the generated files, so make layout changes here, not in Desktop.

    python src/11_build_pbip.py [--data-folder "D:\\path\\to\\data\\processed\\powerbi\\"]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
DASH = ROOT / "dashboard"
NAME = "AIJobMarket"
SM = DASH / f"{NAME}.SemanticModel"
RP = DASH / f"{NAME}.Report"

ap = argparse.ArgumentParser()
ap.add_argument("--data-folder", default=str(ROOT / "data/processed/powerbi") + "\\")
ap.add_argument("--active-page", default="market", help="page shown when the report opens (used for screenshots)")
ARGS = ap.parse_args()
DATA_FOLDER = ARGS.data_folder

# Design system "Salmon paper" (financial-newspaper style): salmon page, white panels, warm charcoal text,
# charcoal sidebar with page navigation, serif page titles. Oxford blue and claret differ in hue and lightness
# for colour-blind readers; every chart also direct-labels its values and has a legend.
PAPER, PANEL = "#FFF1E5", "#FFFFFF"                   # page, panels
SIDE, SIDE2, SIDE_INK = "#33302E", "#4A4542", "#CCC1B7"  # sidebar, active page, sidebar text
INK, INK2, LINE = "#33302E", "#66605C", "#EBD9C8"     # text, secondary text, panel borders
CORE, BROAD, NOTAI = "#0F5499", "#990F3D", "#C2B8AE"  # core AI (oxford blue), broad AI only (claret), not AI (warm grey)
SERIF = "Georgia"


def tag(*parts) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "aijobmarket/" + "/".join(parts)))


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def wjson(path: Path, obj) -> None:
    write(path, json.dumps(obj, indent=2, ensure_ascii=False))


# =============================================================================
# Semantic model (TMDL)
# =============================================================================
TABLES = {
    # table: (csv, [(column, tmdl type, M type, extra column properties)])
    "Postings": ("postings.csv", [
        ("posting_id", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("company_id", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("country_iso3", "string", "type text", {"isHidden": True}),
        ("role_family", "string", "type text", {}),
        ("ai_category", "string", "type text", {"sortByColumn": "ai_category_sort"}),
        ("is_ai_core", "int64", "Int64.Type", {"summarizeBy": "none"}),
        ("is_ai_broad", "int64", "Int64.Type", {"summarizeBy": "none"}),
        ("is_possible_duplicate", "int64", "Int64.Type", {"summarizeBy": "none"}),
        ("work_model", "string", "type text", {"sortByColumn": "work_model_sort"}),
        ("job_level", "string", "type text", {"sortByColumn": "job_level_sort"}),
        ("years_band", "string", "type text", {"sortByColumn": "years_band_sort"}),
        ("salary_status", "string", "type text", {}),
        ("salary_mid", "double", "type number", {"summarizeBy": "none"}),
        ("salary_period_corrected", "int64", "Int64.Type", {"summarizeBy": "none"}),
        ("skills_count", "int64", "Int64.Type", {"summarizeBy": "none"}),
        ("eligibility_scope", "string", "type text", {"sortByColumn": "eligibility_scope_sort"}),
        ("job_level_sort", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("years_band_sort", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("work_model_sort", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("ai_category_sort", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("eligibility_scope_sort", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
    ]),
    "Companies": ("companies.csv", [
        ("company_id", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("company_name", "string", "type text", {}),
    ]),
    "Countries": ("countries.csv", [
        ("country_iso3", "string", "type text", {}),
        ("country_name", "string", "type text", {}),
    ]),
    "Skills": ("skills.csv", [
        ("skill_id", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("skill_name", "string", "type text", {}),
        ("skill_ai_type", "string", "type text", {}),
        ("core_ai_postings", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
    ]),
    "PostingSkill": ("posting_skill.csv", [
        ("posting_id", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("skill_id", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
    ]),
    "AnchorSkill": ("anchor_skills.csv", [
        ("anchor_skill_id", "int64", "Int64.Type", {"summarizeBy": "none", "isHidden": True}),
        ("anchor_skill", "string", "type text", {}),
    ]),
}

DUP = "Postings[is_possible_duplicate] = 0"
SEGS = {"Core AI": "Core AI", "Broad AI only": "Broad AI only", "Not AI": "Not AI"}


def seg_measures() -> list[tuple]:
    """Measures repeated for each AI group. (name, dax, format, folder)"""
    m = []
    for seg in SEGS:
        p = f"{seg} "
        f = f'Postings[ai_category] = "{seg}"'
        m += [
            (f"{seg} postings", f"CALCULATE ( [Distinct postings], {f} )", "#,0", "1 Demand"),
            (f"{seg} share", f"DIVIDE ( [{seg} postings], [Distinct postings] )", "0.0%", "1 Demand"),
            # skills
            (f"{seg} postings with skills", f"CALCULATE ( [{seg} postings], Postings[skills_count] > 0 )", "#,0", "2 Skills"),
            (f"{seg} skill postings", f"CALCULATE ( [Skill listings], {f} )", "#,0", "2 Skills"),
            (f"{seg} skill %", f"DIVIDE ( [{seg} skill postings], [{seg} postings with skills] )", "0.0%", "2 Skills"),
            # salary (valid USD annual midpoints only)
            (f"{p}salary n", f'CALCULATE ( [Annual salary postings], {f} )', "#,0", "3 Salary"),
            (f"{p}median salary", f'CALCULATE ( [Median annual salary], {f} )', "\\$#,0", "3 Salary"),
            (f"{p}median salary (n≥30)",
             f'IF ( SELECTEDVALUE ( Postings[job_level] ) <> "Unknown" && [{p}salary n] >= 30, [{p}median salary] )',
             "\\$#,0", "3 Salary"),
            (f"{p}median salary (flagged)",
             f'VAR n = [{p}salary n]\nRETURN IF ( n > 0, FORMAT ( [{p}median salary], "$#,0" ) & IF ( n < 30, "  ⚠", "" ) )',
             None, "3 Salary"),
            (f"{p}salary coverage", f"DIVIDE ( [{p}salary n], [{seg} postings] )", "0%", "3 Salary"),
            # career: shares among postings where the field is known
            (f"{p}entry-level share",
             f'DIVIDE ( CALCULATE ( [{seg} postings], Postings[job_level] IN {{ "Intern", "Entry" }} ), '
             f'CALCULATE ( [{seg} postings], Postings[job_level] <> "Unknown" ) )', "0.0%", "4 Career"),
            (f"{p}remote share",
             f'DIVIDE ( CALCULATE ( [{seg} postings], Postings[work_model] = "Remote" ), '
             f'CALCULATE ( [{seg} postings], Postings[work_model] <> "Unknown" ) )', "0.0%", "4 Career"),
        ]
        for col, label in [("job_level", "level"), ("years_band", "years"), ("work_model", "work model")]:
            m.append((f"{p}% by {label}",
                      f'IF ( SELECTEDVALUE ( Postings[{col}] ) <> "Unknown",\n'
                      f'    DIVIDE ( [{seg} postings],\n'
                      f'        CALCULATE ( [{seg} postings], REMOVEFILTERS ( Postings[{col}], Postings[{col}_sort] ), Postings[{col}] <> "Unknown" ) ) )',
                      "0%", "4 Career"))
    return m


ANCHOR_IDS = """VAR a = [Anchor skill id]
VAR ids = CALCULATETABLE ( VALUES ( PostingSkill[posting_id] ), REMOVEFILTERS ( Skills ), PostingSkill[skill_id] = a )"""

MEASURES = [
    # ---- demand
    ("Distinct postings", f"CALCULATE ( COUNTROWS ( Postings ), {DUP} )", "#,0", "1 Demand"),
    ("All rows (incl. possible duplicates)", "COUNTROWS ( Postings )", "#,0", "1 Demand"),
    ("Core AI postings (incl. possible duplicates)", 'CALCULATE ( COUNTROWS ( Postings ), Postings[ai_category] = "Core AI" )', "#,0", "1 Demand"),
    ("AI-related postings", f"CALCULATE ( [Distinct postings], Postings[is_ai_broad] = 1 )", "#,0", "1 Demand"),
    ("AI-related share", "DIVIDE ( [AI-related postings], [Distinct postings] )", "0.0%", "1 Demand"),
    ("Employers with core AI postings",
     f'CALCULATE ( DISTINCTCOUNT ( Postings[company_id] ), {DUP}, Postings[ai_category] = "Core AI" )', "#,0", "1 Demand"),
    ("Core AI postings (known country)",
     'IF ( SELECTEDVALUE ( Countries[country_iso3] ) <> "UNK", [Core AI postings] )', "#,0", "1 Demand"),
    ("Core AI country unknown %",
     'DIVIDE ( CALCULATE ( [Core AI postings], KEEPFILTERS ( Countries[country_iso3] = "UNK" ) ), [Core AI postings] )', "0%", "1 Demand"),
    ("Market note",
     'VAR n = [Core AI postings]\n'
     'RETURN "Sample: core AI n = " & FORMAT ( n, "#,0" ) & " · broad AI only n = " & FORMAT ( [Broad AI only postings], "#,0" )\n'
     '    & " · core AI incl. possible duplicates = " & FORMAT ( [Core AI postings (incl. possible duplicates)], "#,0" )\n'
     '    & ". Country unknown for " & FORMAT ( [Core AI country unknown %], "0%" ) & " of core AI postings."\n'
     '    & IF ( n < 30, "  ⚠ Fewer than 30 core AI postings in this selection: treat all shares as indicative.", "" )',
     None, "1 Demand"),
    # ---- skills
    ("Skill listings", f"CALCULATE ( COUNTROWS ( PostingSkill ), {DUP} )", "#,0", "2 Skills"),
    ("All postings skill %",
     f"DIVIDE ( [Skill listings], CALCULATE ( [Distinct postings], Postings[skills_count] > 0 ) )", "0.0%", "2 Skills"),
    ("Selected anchor skill", 'COALESCE ( SELECTEDVALUE ( AnchorSkill[anchor_skill] ), "Python" )', None, "2 Skills"),
    ("Anchor skill id",
     "VAR nm = [Selected anchor skill]\n"
     "RETURN COALESCE ( SELECTEDVALUE ( AnchorSkill[anchor_skill_id] ),\n"
     "    CALCULATE ( MIN ( Skills[skill_id] ), REMOVEFILTERS ( Skills ), Skills[skill_name] = nm ) )",
     "0", "2 Skills"),
    ("Core AI postings with anchor skill",
     ANCHOR_IDS + "\nRETURN CALCULATE ( [Core AI postings], TREATAS ( ids, Postings[posting_id] ) )", "#,0", "2 Skills"),
    ("Co-listed core AI postings",
     ANCHOR_IDS + "\nRETURN IF ( SELECTEDVALUE ( Skills[skill_id] ) <> a,\n"
                  "    CALCULATE ( [Core AI skill postings], TREATAS ( ids, Postings[posting_id] ) ) )", "#,0", "2 Skills"),
    ("Co-listed %", "DIVIDE ( [Co-listed core AI postings], [Core AI postings with anchor skill] )", "0%", "2 Skills"),
    ("Selected skill share", "DIVIDE ( [Core AI postings with anchor skill], [Core AI postings with skills] )", "0%", "2 Skills"),
    ("Combination title",
     '"Skills listed with " & [Selected anchor skill]',
     None, "2 Skills"),
    ("Skills note",
     'VAR n = [Core AI postings with skills]\n'
     'RETURN "Sample: core AI postings that list skills n = " & FORMAT ( n, "#,0" ) & " (" & FORMAT ( DIVIDE ( n, [Core AI postings] ), "0%" )\n'
     '    & " of core AI postings) · broad AI only n = " & FORMAT ( [Broad AI only postings with skills], "#,0" )\n'
     '    & ". Each skill is counted once per posting."\n'
     '    & IF ( [Core AI postings with anchor skill] < 30, "  ⚠ The selected combination has fewer than 30 postings.", "" )\n'
     '    & IF ( n < 30, "  ⚠ Fewer than 30 core AI postings with skills in this selection.", "" )', None, "2 Skills"),
    # ---- salary
    ("Annual salary postings",
     f'CALCULATE ( [Distinct postings], Postings[salary_status] = "valid_usd_annual", NOT ISBLANK ( Postings[salary_mid] ) )',
     "#,0", "3 Salary"),
    ("Median annual salary",
     f'CALCULATE ( MEDIAN ( Postings[salary_mid] ), {DUP}, Postings[salary_status] = "valid_usd_annual" )', "\\$#,0", "3 Salary"),
    ("US share of annual salaries",
     'DIVIDE ( CALCULATE ( [Annual salary postings], KEEPFILTERS ( Countries[country_iso3] = "USA" ) ), [Annual salary postings] )',
     "0%", "3 Salary"),
    ("Salary note",
     '"Advertised USD annual ranges (midpoint), not actual pay; " & FORMAT ( [US share of annual salaries], "0%" )\n'
     '    & " are US postings. Core AI n = " & FORMAT ( [Core AI salary n] + 0, "#,0" ) & " (" & FORMAT ( [Core AI salary coverage], "0%" )\n'
     '    & " of core AI postings). Charts hide n < 30; ⚠ marks n < 30."', None, "3 Salary"),
    # ---- career
    ("AI-related postings (known work model)",
     'IF ( SELECTEDVALUE ( Postings[work_model] ) <> "Unknown", [AI-related postings] )', "#,0", "4 Career"),
    ("AI-related remote % (n≥30)",
     'VAR known = CALCULATE ( [AI-related postings], Postings[work_model] <> "Unknown" )\n'
     'RETURN IF ( known >= 30 && SELECTEDVALUE ( Countries[country_iso3] ) <> "UNK",\n'
     '    DIVIDE ( CALCULATE ( [AI-related postings], Postings[work_model] = "Remote" ), known ) )', "0%", "4 Career"),
    ("Not AI remote % (same countries)",
     'IF ( NOT ISBLANK ( [AI-related remote % (n≥30)] ), [Not AI remote share] )', "0%", "4 Career"),
    ("Career note",
     'VAR lvl = CALCULATE ( [Core AI postings], Postings[job_level] IN { "Intern", "Entry" } )\n'
     'RETURN "Shares use postings where the field is known. Core AI: job level unknown for "\n'
     '    & FORMAT ( DIVIDE ( CALCULATE ( [Core AI postings], Postings[job_level] = "Unknown" ), [Core AI postings] ), "0%" )\n'
     '    & ", work model unknown for " & FORMAT ( DIVIDE ( CALCULATE ( [Core AI postings], Postings[work_model] = "Unknown" ), [Core AI postings] ), "0%" )\n'
     '    & ". Entry-level core AI n = " & FORMAT ( lvl + 0, "#,0" ) & IF ( lvl < 30, "  ⚠ n < 30: indicative only.", "." )', None, "4 Career"),
] + seg_measures()

# Display-only measures: KPI values as text so an empty selection reads "No data" instead of "(Blank)",
# and chart subtitles that state each percentage's denominator. They reuse the measures above; no new calculations.
KPI_KIND = {
    "Distinct postings": "n", "Core AI postings": "n", "Core AI share": "p1", "Broad AI only postings": "n",
    "Employers with core AI postings": "n",
    "Core AI postings with skills": "n", "Broad AI only postings with skills": "n",
    "Core AI postings with anchor skill": "n", "Selected skill share": "p0",
    "Core AI median salary": "k", "Broad AI only median salary": "k", "Not AI median salary": "k",
    "Core AI salary coverage": "p0", "US share of annual salaries": "p0",
    "Core AI entry-level share": "p1", "Not AI entry-level share": "p1",
    "Core AI remote share": "p1", "Broad AI only remote share": "p1", "Not AI remote share": "p1",
}
KPI_FMT = {"n": 'FORMAT ( v, "#,0" )', "p0": 'FORMAT ( v, "0%" )', "p1": 'FORMAT ( v, "0.0%" )',
           "k": '"$" & FORMAT ( v / 1000, "#,0" ) & "K"'}
MEASURES += [(f"KPI · {m}", f'VAR v = [{m}]\nRETURN IF ( ISBLANK ( v ), "No data", {KPI_FMT[k]} )', None, "9 Display")
             for m, k in KPI_KIND.items()]
MEASURES += [
    ("Core skills subtitle",
     '"% of the " & FORMAT ( [Core AI postings with skills] + 0, "#,0" ) & " core AI postings that list at least one skill"',
     None, "9 Display"),
    ("Broad skills subtitle",
     '"% of the " & FORMAT ( [Broad AI only postings with skills] + 0, "#,0" ) & " broad-AI-only postings that list at least one skill"',
     None, "9 Display"),
    ("Combination subtitle",
     '"% of the " & FORMAT ( [Core AI postings with anchor skill] + 0, "#,0" ) & " core AI postings that list " & [Selected anchor skill]',
     None, "9 Display"),
]


def tmdl_table(name: str) -> str:
    csv, cols = TABLES[name]
    lines = [f"table {name}", f"\tlineageTag: {tag(name)}", ""]
    if name == "Postings":
        for mname, dax, fmt, folder in MEASURES:
            body = "\n".join("\t\t\t" + ln for ln in dax.split("\n"))
            lines += [f"\tmeasure '{mname}' = ```", body, "\t\t\t```"]
            if fmt:
                lines.append(f"\t\tformatString: {fmt}")
            if folder == "9 Display":
                lines.append("\t\tisHidden")
            lines += [f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {tag(name, 'm', mname)}", ""]
    for col, dtype, _, props in cols:
        lines += [f"\tcolumn {col}", f"\t\tdataType: {dtype}"]
        if props.get("isHidden"):
            lines.append("\t\tisHidden")
        if dtype == "double":
            lines.append("\t\tformatString: \\$#,0")
        elif dtype == "int64":
            lines.append("\t\tformatString: 0")
        lines += [f"\t\tlineageTag: {tag(name, col)}", f"\t\tsummarizeBy: {props.get('summarizeBy', 'none')}",
                  f"\t\tsourceColumn: {col}"]
        if "sortByColumn" in props:
            lines.append(f"\t\tsortByColumn: {props['sortByColumn']}")
        lines += ["", "\t\tannotation SummarizationSetBy = Automatic", ""]
    types = ", ".join(f'{{"{c}", {m}}}' for c, _, m, _ in cols)
    num_cols = ", ".join(f'"{c}"' for c, d, _, _ in cols if d != "string")
    m = [
        "let",
        f'    Source = Csv.Document ( File.Contents ( DataFolder & "{csv}" ), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv] ),',
        "    Promoted = Table.PromoteHeaders ( Source, [PromoteAllScalars = true] ),",
        f'    Blanks = Table.ReplaceValue ( Promoted, "", null, Replacer.ReplaceValue, {{ {num_cols} }} ),',
        f'    Typed = Table.TransformColumnTypes ( Blanks, {{ {types} }}, "en-US" )',
        "in",
        "    Typed",
    ]
    lines += [f"\tpartition {name} = m", "\t\tmode: import", "\t\tsource ="]
    lines += ["\t\t\t\t" + ln for ln in m]
    lines += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(lines)


if SM.exists():
    shutil.rmtree(SM)
write(SM / "definition.pbism", json.dumps({
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
    "version": "4.2", "settings": {}}, indent=2))
write(SM / "definition/database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
order = ["DataFolder"] + list(TABLES)
write(SM / "definition/model.tmdl", "\n".join([
    "model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tsourceQueryCulture: en-US",
    "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
    f"annotation PBI_QueryOrder = {json.dumps(order)}", "", "annotation __PBI_TimeIntelligenceEnabled = 0", "",
    *[f"ref table {t}" for t in TABLES], ""]))
write(SM / "definition/expressions.tmdl", "\n".join([
    f'expression DataFolder = "{DATA_FOLDER}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]',
    f"\tlineageTag: {tag('DataFolder')}", "", "\tannotation PBI_ResultType = Text", ""]))
for t in TABLES:
    write(SM / f"definition/tables/{t}.tmdl", tmdl_table(t))
RELS = [("Postings", "company_id", "Companies", "company_id"), ("Postings", "country_iso3", "Countries", "country_iso3"),
        ("PostingSkill", "posting_id", "Postings", "posting_id"), ("PostingSkill", "skill_id", "Skills", "skill_id")]
write(SM / "definition/relationships.tmdl", "\n".join(
    f"relationship {tag('rel', a, b, c, d)}\n\tfromColumn: {a}.{b}\n\ttoColumn: {c}.{d}\n" for a, b, c, d in RELS))

# =============================================================================
# Report (PBIR)
# =============================================================================
S = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
VC = f"{S}/visualContainer/2.15.0/schema.json"
E = "Postings"  # all measures live on the Postings table


def lit(v):
    if isinstance(v, bool):
        val = "true" if v else "false"
    elif isinstance(v, (int, float)):
        val = f"{v}D"
    else:
        val = "'" + str(v).replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": val}}}


def color(c):
    return {"solid": {"color": lit(c)}}


def col(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def meas(prop, entity=E):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def proj(field, display=None):
    inner = field.get("Column") or field.get("Measure")
    ent, prop = inner["Expression"]["SourceRef"]["Entity"], inner["Property"]
    out = {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop}
    if display:
        out["displayName"] = display
    return out


def props(**kw):
    return [{"properties": {k: (v if isinstance(v, dict) else lit(v)) for k, v in kw.items()}}]


def title(text, size=10.5, show=True):
    t = {"show": lit(show), "fontColor": color(INK), "fontSize": lit(size), "fontFamily": lit("Segoe UI Semibold"),
         "alignment": lit("left")}
    if isinstance(text, dict):
        t["text"] = {"expr": text}
    elif text:
        t["text"] = lit(text)
    return [{"properties": t}]


def subtitle(text):
    t = {"show": lit(True), "fontColor": color(INK2), "fontSize": lit(9), "fontFamily": lit("Segoe UI"),
         "alignment": lit("left"), "titleWrap": lit(True)}
    t["text"] = {"expr": text} if isinstance(text, dict) else lit(text)
    return [{"properties": t}]


def container(name, x, y, w, h, z, visual, filters=None):
    obj = {"$schema": VC, "name": name,
           "position": {"x": x, "y": y, "z": z * 1000, "height": h, "width": w, "tabOrder": z * 1000},
           "visual": visual}
    if filters:
        obj["filterConfig"] = {"filters": filters}
    return obj


def flat(vco=None):
    """No box: transparent background, no border, no shadow, no padding."""
    vco = vco or {}
    vco.setdefault("background", props(show=False))
    vco.setdefault("border", props(show=False))
    vco.setdefault("dropShadow", props(show=False))
    vco.setdefault("padding", props(top=0, bottom=0, left=0, right=0))
    return vco


def panel(vco=None):
    """White panel on the salmon page: thin warm border, small radius, inner padding."""
    vco = vco or {}
    vco.setdefault("background", props(show=True, color=color(PANEL), transparency=0))
    vco.setdefault("border", props(show=True, color=color(LINE), radius=4))
    vco.setdefault("dropShadow", props(show=False))
    vco.setdefault("padding", props(top=8, bottom=8, left=10, right=10))
    return vco


def panel_bg():
    """Empty white panel placed behind a group of flat visuals (footer text, skill explorer)."""
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": []}}]},
            "visualContainerObjects": panel({"title": title(None, show=False)})}


def shape(fill):
    d = {"id": "default"}
    return {"visualType": "shape",
            "objects": {"shape": [{"properties": {"tileShape": lit("rectangle")}}],
                        "fill": [{"properties": {"show": lit(True)}},
                                 {"properties": {"fillColor": color(fill), "transparency": lit(0)}, "selector": d}],
                        "outline": [{"properties": {"show": lit(False)}}]},
            "visualContainerObjects": flat({"title": title(None, show=False)})}


def nav_button(label, target, active):
    """Sidebar page link (Ctrl+click in Desktop, plain click in the service)."""
    d = {"id": "default"}
    return {"visualType": "actionButton",
            "objects": {"icon": [{"properties": {"show": lit(False)}}],
                        "text": [{"properties": {"show": lit(True)}},
                                 {"properties": {"text": lit(label), "fontColor": color(PAPER if active else SIDE_INK),
                                                 "fontSize": lit(10),
                                                 "fontFamily": lit("Segoe UI Semibold" if active else "Segoe UI"),
                                                 "horizontalAlignment": lit("left"), "verticalAlignment": lit("middle"),
                                                 "leftMargin": lit(16)}, "selector": d}],
                        "fill": [{"properties": {"show": lit(True)}},
                                 {"properties": {"fillColor": color(SIDE2 if active else SIDE), "transparency": lit(0)},
                                  "selector": d}],
                        "outline": [{"properties": {"show": lit(False)}}]},
            "visualContainerObjects": flat({"visualLink": props(show=True, type="PageNavigation", navigationSection=target),
                                            "title": title(None, show=False)}),
            "drillFilterOtherVisuals": True}


def textbox(runs_by_para):
    paras = [{"textRuns": [{"value": v, "textStyle": {"fontFamily": f, "fontSize": f"{s}pt", "color": c}}
                           for v, f, s, c in para]} for para in runs_by_para]
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paras}}]},
            "visualContainerObjects": flat()}


def kpi_card(measure, label):
    """Flat KPI: text value ("No data" when empty) over a small grey label."""
    return {"visualType": "card",
            "query": {"queryState": {"Values": {"projections": [proj(meas(f"KPI · {measure}"), label)]}}},
            "objects": {"labels": props(color=color(INK), fontSize=20, fontFamily="Segoe UI Semibold"),
                        "categoryLabels": props(show=True, color=color(INK2), fontSize=9, fontFamily="Segoe UI"),
                        "wordWrap": props(show=True)},
            "visualContainerObjects": panel({"title": title(None, show=False),
                                             "padding": props(top=4, bottom=4, left=10, right=10)}),
            "drillFilterOtherVisuals": True}


def note(measure):
    """Left-aligned dynamic text (sample sizes and warnings that follow the filters)."""
    return {"visualType": "card",
            "query": {"queryState": {"Values": {"projections": [proj(meas(measure))]}}},
            "objects": {"labels": props(color=color(INK2), fontSize=8, fontFamily="Segoe UI"),
                        "categoryLabels": props(show=False), "wordWrap": props(show=True)},
            "visualContainerObjects": flat({"title": title(None, show=False)}), "drillFilterOtherVisuals": True}


def slicer(field, header, group, single=False, boxed=True):
    return {"visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [proj(field)]}}},
            "objects": {"data": props(mode="Dropdown"),
                        "selection": props(singleSelect=single, selectAllCheckboxEnabled=not single),
                        "header": props(show=True, text=header, fontColor=color(INK2), textSize=9, fontFamily="Segoe UI"),
                        "items": props(fontColor=color(INK), textSize=9, fontFamily="Segoe UI")},
            "visualContainerObjects": (panel if boxed else flat)({"title": title(None, show=False)}),
            "syncGroup": {"groupName": group, "fieldChanges": True, "filterChanges": True},
            "drillFilterOtherVisuals": True}


def clear_button():
    d = {"id": "default"}
    return {"visualType": "actionButton",
            "objects": {"icon": [{"properties": {"show": lit(False)}, "selector": d}],
                        "text": [{"properties": {"show": lit(True), "text": lit("Clear filters"), "fontColor": color(CORE),
                                                 "fontSize": lit(9), "fontFamily": lit("Segoe UI Semibold")}, "selector": d}],
                        "fill": [{"properties": {"show": lit(True), "fillColor": color("#FFFFFF")}, "selector": d}],
                        "outline": [{"properties": {"show": lit(True), "lineColor": color(LINE), "weight": lit(1),
                                                    "roundEdge": lit(4)}, "selector": d}]},
            "visualContainerObjects": {"visualLink": props(show=True, type="ClearAllSlicers"),
                                       "title": title(None, show=False)},
            "drillFilterOtherVisuals": True}


def bar(vtype, category, measures, colors, chart_title, sub=None, sort_measure=None, legend=True, label_units=0,
        sort_category=False, category_field=None, names=None, margin=50, legend_pos="Top", boxed=True):
    cat_field = category_field or col(*category)
    names = names or [None] * len(measures)
    qs = {"Category": {"projections": [dict(proj(cat_field), active=True)]},
          "Y": {"projections": [proj(meas(m), nm) for m, nm in zip(measures, names)]}}
    query = {"queryState": qs}
    if sort_measure:
        query["sortDefinition"] = {"sort": [{"field": meas(sort_measure), "direction": "Descending"}], "isDefaultSort": True}
    elif sort_category:
        query["sortDefinition"] = {"sort": [{"field": cat_field, "direction": "Ascending"}], "isDefaultSort": True}
    data_points = [{"properties": {"fill": color(c)}, "selector": {"metadata": f"{E}.{m}"}} for m, c in zip(measures, colors)]
    objects = {
        "dataPoint": data_points,
        "labels": props(show=True, color=color(INK2), fontSize=8, fontFamily="Segoe UI",
                        labelDisplayUnits=label_units, labelPrecision=0),
        "legend": props(show=legend and len(measures) > 1, position=legend_pos, fontSize=8.5, labelColor=color(INK2),
                        showTitle=False, fontFamily="Segoe UI"),
        "categoryAxis": props(showAxisTitle=False, fontSize=9, labelColor=color(INK), fontFamily="Segoe UI",
                              maxMarginFactor=margin, gridlineShow=False),
        "valueAxis": props(show=False, showAxisTitle=False, gridlineShow=False),
    }
    vco = {"title": title(chart_title)}
    if sub:
        vco["subTitle"] = subtitle(sub)
    return {"visualType": vtype, "query": query, "objects": objects,
            "visualContainerObjects": (panel if boxed else flat)(vco), "drillFilterOtherVisuals": True}


def topn(name, entity, prop, measure, n):
    sub = {"Version": 2,
           "From": [{"Name": "c", "Entity": entity, "Type": 0}, {"Name": "m", "Entity": E, "Type": 0}],
           "Select": [{"Column": {"Expression": {"SourceRef": {"Source": "c"}}, "Property": prop}, "Name": "field"}],
           "OrderBy": [{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": measure}}}],
           "Top": n}
    return {"name": name, "field": col(entity, prop), "type": "TopN",
            "filter": {"Version": 2,
                       "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": sub}}, "Type": 2},
                                {"Name": "c", "Entity": entity, "Type": 0}],
                       "Where": [{"Condition": {"In": {
                           "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "c"}}, "Property": prop}}],
                           "Table": {"SourceRef": {"Source": "subquery"}}}}}]}}


def table_visual(fields, chart_title, names, sub=None):
    vco = {"title": title(chart_title)}
    if sub:
        vco["subTitle"] = subtitle(sub)
    return {"visualType": "tableEx",
            "query": {"queryState": {"Values": {"projections": [proj(f, n) for f, n in zip(fields, names)]}}},
            "objects": {"columnHeaders": props(fontColor=color(INK), fontSize=9, fontFamily="Segoe UI Semibold",
                                               backColor=color("#FFFFFF"), wordWrap=True),
                        "values": props(fontColor=color(INK), fontSize=9, fontFamily="Segoe UI",
                                        backColorPrimary=color("#FFFFFF"), backColorSecondary=color("#FFFFFF")),
                        "total": props(fontColor=color(INK), fontSize=9, fontFamily="Segoe UI Semibold",
                                       backColor=color("#FFFFFF")),
                        "grid": props(gridHorizontal=True, gridHorizontalColor=color(LINE), gridHorizontalWeight=1,
                                      gridVertical=False, outlineColor=color(LINE), rowPadding=4)},
            "visualContainerObjects": panel(vco), "drillFilterOtherVisuals": True}


def series_value(entity, prop, value):
    """Selector for one series value (used to colour the eligibility segments explicitly)."""
    return {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": col(entity, prop),
                                                 "Right": {"Literal": {"Value": "'" + value + "'"}}}}}]}


# ---- page scaffolding (1280 x 720): header 0-100, KPI strip 108-184, body 204-612, footer 624-716
X0, X1, BODY_Y, BODY_H = 24, 1256, 180, 434


def header(page_title, purpose):
    return [
        ("title", X0, 10, 664, 40, textbox([[(page_title, SERIF, 20, INK)]])),
        ("purpose", X0, 52, 664, 42, textbox([[(purpose, "Segoe UI", 10, INK2)]])),
        ("slicer_country", 704, 18, 170, 60, slicer(col("Countries", "country_name"), "Country", "country")),
        ("slicer_role", 886, 18, 266, 60, slicer(col("Postings", "role_family"), "Role family (from job title)", "role")),
        ("clear", 1168, 46, 88, 28, clear_button()),
    ]


def kpis(items):
    """One white KPI panel per value, 12 px apart."""
    gap = 12
    w = (X1 - X0 - gap * (len(items) - 1)) / len(items)
    out = []
    for i, (m, lbl) in enumerate(items):
        assert m in KPI_KIND, m
        out.append((f"kpi{i}", round(X0 + i * (w + gap)), 100, round(w), 70, kpi_card(m, lbl)))
    return out


def footer(takeaways, note_measure):
    paras = [[("Unfiltered insights · full snapshot", "Segoe UI Semibold", 9, CORE)]]
    paras += [[("–  " + t, "Segoe UI", 8.5, INK)] for t in takeaways]
    return [
        ("foot_bg1", X0, 626, 816, 88, panel_bg()),
        ("takeaways", X0 + 12, 632, 792, 78, textbox(paras)),
        ("foot_bg2", 852, 626, X1 - 852, 88, panel_bg()),
        ("note_head", 864, 632, X1 - 876, 18, textbox([[("Sample and limitations · follows the filters", "Segoe UI Semibold", 9, CORE)]])),
        ("note", 864, 650, X1 - 876, 62, note(note_measure)),
    ]


# ---- sidebar (fixed, 0-200 px) and the content area it leaves (216-1264 px)
SIDEBAR_W, CX0, CX1 = 200, 216, 1264
NAV = [("market", "Market Overview"), ("skills", "Skills Intelligence"), ("salary", "Salary Intelligence"),
       ("career", "Career Opportunities")]


def sidebar(active):
    out = [("nav_bg", 0, 0, SIDEBAR_W, 720, shape(SIDE)),
           ("nav_brand", 16, 14, 176, 70, textbox([[("GLOBAL AI JOB MARKET", "Segoe UI Semibold", 8, SIDE_INK)],
                                                    [("Skills Intelligence", SERIF, 16, PAPER)]])),
           ("nav_label", 16, 96, 176, 20, textbox([[("REPORT PAGES", "Segoe UI Semibold", 8, SIDE_INK)]]))]
    for i, (pid, label) in enumerate(NAV):
        y = 120 + i * 46
        out.append((f"nav_{i}", 8, y, 184, 38, nav_button(label, pid, pid == active)))
        if pid == active:
            out.append((f"nav_active_{i}", 8, y, 4, 38, shape(PAPER)))
    out.append(("nav_footer", 16, 576, 176, 136, textbox(
        [[("June 2026 snapshot · one point in time, not a trend", "Segoe UI", 8, SIDE_INK)],
         [("Counts exclude possible duplicates", "Segoe UI", 8, SIDE_INK)],
         [("Source: NextGig multi-ATS postings (CC BY 4.0), not a labour-market census", "Segoe UI", 8, SIDE_INK)],
         [("OWID data not used", "Segoe UI", 8, SIDE_INK)]])))
    return out


def to_content(x, w):
    """Pages are laid out on the original 24-1256 grid; squeeze that grid into the area right of the sidebar."""
    k = (CX1 - CX0) / (X1 - X0)
    return round(CX0 + (x - X0) * k), round(w * k)


SEG3 = ["Core AI", "Broad AI only", "Not AI"]
C3 = [CORE, BROAD, NOTAI]

PAGES = []

# ---- Page 1: Market Overview — full-width role comparison over two side-by-side rankings
PAGES.append(("market", "Market Overview", header(
    "Market Overview",
    "AI demand by role, country and employer. Core AI and broad-AI-only postings are counted as separate groups."
) + kpis([
    ("Distinct postings", "Distinct postings"),
    ("Core AI postings", "Core AI postings"),
    ("Core AI share", "Core AI share of postings"),
    ("Broad AI only postings", "Broad AI only postings"),
    ("Employers with core AI postings", "Employers with core AI postings"),
]) + [
    ("roles", X0, BODY_Y, X1 - X0, 156, bar("clusteredColumnChart", ("Postings", "role_family"),
                                            ["Core AI postings", "Broad AI only postings"], [CORE, BROAD],
                                            "AI postings by role family (assigned from the job title)", None,
                                            sort_measure="Core AI postings", names=SEG3[:2], legend_pos="Right")),
    ("countries", X0, BODY_Y + 168, 592, BODY_H - 168, bar("clusteredBarChart", ("Countries", "country_name"),
                                         ["Core AI postings (known country)"], [CORE],
                                         "Top 10 countries · core AI postings", sort_measure="Core AI postings (known country)")),
    ("employers", 664, BODY_Y + 168, 592, BODY_H - 168, bar("clusteredBarChart", ("Companies", "company_name"),
                                          ["Core AI postings"], [CORE],
                                          "Top 10 employers · core AI postings", sort_measure="Core AI postings")),
] + footer([
    "1.6% of distinct postings are core AI (1,663); another 1.5% are broad AI only (1,551).",
    "AI/ML engineering titles hold 35% of core AI; broad-AI-only roles sit mainly in sales, management and engineering.",
    "The US holds half of core AI postings with a known country; ten employers account for 19% of core AI postings.",
], "Market note"), {"countries": [topn("top10countries", "Countries", "country_name", "Core AI postings (known country)", 10)],
                    "employers": [topn("top10employers", "Companies", "company_name", "Core AI postings", 10)]}))

# ---- Page 2: Skills Intelligence — paired rankings, then a separate combination explorer
PAGES.append(("skills", "Skills Intelligence", header(
    "Skills Intelligence",
    "Requested skills and skill pairs. Shares use postings that list at least one skill as the denominator."
) + kpis([
    ("Core AI postings with skills", "Core AI postings that list skills"),
    ("Broad AI only postings with skills", "Broad AI only postings that list skills"),
    ("Core AI postings with anchor skill", "Core AI postings listing the selected skill"),
    ("Selected skill share", "Share of core AI postings that list skills"),
]) + [
    ("core_skills", X0, BODY_Y, 380, BODY_H, bar("clusteredBarChart", ("Skills", "skill_name"), ["Core AI skill %"], [CORE],
                                                 "Top 15 skills · core AI", meas("Core skills subtitle"),
                                                 sort_measure="Core AI skill %")),
    ("broad_skills", 420, BODY_Y, 380, BODY_H, bar("clusteredBarChart", ("Skills", "skill_name"), ["Broad AI only skill %"], [BROAD],
                                                   "Top 15 skills · broad AI only", meas("Broad skills subtitle"),
                                                   sort_measure="Broad AI only skill %")),
    ("explorer_bg", 840, BODY_Y, X1 - 840, BODY_H, panel_bg()),
    ("explorer_head", 854, BODY_Y + 8, X1 - 868, 22, textbox([[("Skill combination explorer", "Segoe UI Semibold", 10.5, INK)]])),
    ("anchor", 854, BODY_Y + 32, X1 - 868, 56, slicer(col("AnchorSkill", "anchor_skill"), "Pick a skill (default Python)",
                                                    "anchor", single=True, boxed=False)),
    ("combos", 854, BODY_Y + 96, X1 - 868, BODY_H - 104, bar("clusteredBarChart", ("Skills", "skill_name"), ["Co-listed %"], [CORE],
                                       meas("Combination title"), meas("Combination subtitle"), sort_measure="Co-listed %",
                                       boxed=False)),
] + footer([
    "Python is listed in 46% of core AI postings that list skills (15× the snapshot rate); Python + SQL is the top pair (13.6%).",
    "Deployment skills (AWS, CI/CD, Kubernetes, MLOps) appear about as often as modelling frameworks.",
    "Broad-AI-only postings pair AI tools (22%) and AI integration (11%) with stakeholder and project management.",
], "Skills note"), {"core_skills": [topn("top15core", "Skills", "skill_name", "Core AI skill postings", 15)],
                    "broad_skills": [topn("top15broad", "Skills", "skill_name", "Broad AI only skill postings", 15)],
                    "combos": [topn("top12combo", "Skills", "skill_name", "Co-listed core AI postings", 12)]}))

# ---- Page 3: Salary Intelligence — level chart beside a detailed role-family table
PAGES.append(("salary", "Salary Intelligence", header(
    "Salary Intelligence",
    "Median advertised annual salary (USD range midpoint). US-heavy coverage; advertised ranges, not actual pay."
) + kpis([
    ("Core AI median salary", "Core AI · median annual"),
    ("Broad AI only median salary", "Broad AI only · median annual"),
    ("Not AI median salary", "Not AI · median annual"),
    ("Core AI salary coverage", "Core AI with a usable salary"),
    ("US share of annual salaries", "Annual salaries from US postings"),
]) + [
    ("by_level", X0, BODY_Y, 376, BODY_H, bar("clusteredBarChart", ("Postings", "job_level"),
                                              [f"{s} median salary (n≥30)" for s in SEG3], C3,
                                              "Median annual salary by job level", "Groups with n ≥ 30 only; smaller groups are hidden",
                                              sort_category=True, names=SEG3, label_units=1000)),
    ("by_role", 412, BODY_Y, 844, BODY_H, table_visual(
        [col("Postings", "role_family")] + [meas(m) for s in SEG3 for m in (f"{s} median salary (flagged)", f"{s} salary n")],
        "Median annual salary by role family",
        ["Role family", "Core AI median", "n", "Broad AI only median", "n ", "Not AI median", "n  "],
        sub="n = postings with a usable annual salary · ⚠ = fewer than 30, indicative only")),
] + footer([
    "Median advertised annual pay: core AI $177K, broad AI only $164K, not AI $100K.",
    "The gap holds within level: mid $168K vs $98K; senior $185K vs $150K. These are associations, not causes.",
    "90% of annual salaries (88% for core AI) are US postings; employer mix and US pay-transparency laws shape the figures.",
], "Salary note"), {}))

# ---- Page 4: Career Opportunities — tall level mix, experience chart above the remote / eligibility pair
ELIG = [("Worldwide (WW)", CORE, "#FFFFFF"), ("One country or region", BROAD, "#FFFFFF"), ("Not stated", NOTAI, INK)]
PAGES.append(("career", "Career Opportunities", header(
    "Career Opportunities",
    "Entry-level openings, experience asked and remote work. Fully remote is not the same as eligible worldwide."
) + kpis([
    ("Core AI entry-level share", "Core AI · intern or entry-level"),
    ("Not AI entry-level share", "Not AI · intern or entry-level"),
    ("Core AI remote share", "Core AI · fully remote"),
    ("Broad AI only remote share", "Broad AI only · fully remote"),
    ("Not AI remote share", "Not AI · fully remote"),
]) + [
    ("levels", X0, BODY_Y, 316, BODY_H, bar("clusteredBarChart", ("Postings", "job_level"), [f"{s} % by level" for s in SEG3], C3,
                                            "Job level mix", "% of postings with a known job level", sort_category=True, names=SEG3)),
    ("years", 352, BODY_Y, 480, 211, bar("clusteredColumnChart", ("Postings", "years_band"), [f"{s} % by years" for s in SEG3], C3,
                                         "Years of experience asked", "% of postings that state a years requirement",
                                         sort_category=True, names=SEG3)),
    ("eligibility", 352, BODY_Y + 223, 480, 211, {
        "visualType": "hundredPercentStackedBarChart",
        "query": {"queryState": {
            "Category": {"projections": [dict(proj(col("Postings", "work_model")), active=True)]},
            "Series": {"projections": [proj(col("Postings", "eligibility_scope"))]},
            "Y": {"projections": [proj(meas("AI-related postings (known work model)"))]}},
            "sortDefinition": {"sort": [{"field": col("Postings", "work_model"), "direction": "Ascending"}], "isDefaultSort": True}},
        "objects": {"dataPoint": [{"properties": {"fill": color(c)}, "selector": series_value("Postings", "eligibility_scope", v)}
                                  for v, c, _ in ELIG],
                    "labels": props(show=True, fontSize=8, labelPrecision=0, color=color("#FFFFFF"))
                              + [{"properties": {"color": color(t)},
                                  "selector": series_value("Postings", "eligibility_scope", v)} for v, _, t in ELIG],
                    "legend": props(show=True, position="Top", fontSize=8.5, labelColor=color(INK2), showTitle=False),
                    "categoryAxis": props(showAxisTitle=False, fontSize=9, labelColor=color(INK)),
                    "valueAxis": props(show=False, showAxisTitle=False, gridlineShow=False)},
        "visualContainerObjects": panel({"title": title("Remote is not worldwide"),
                                        "subTitle": subtitle("Eligibility label by work model · AI-related postings")}),
        "drillFilterOtherVisuals": True}),
    ("remote_country", 844, BODY_Y, 412, BODY_H, bar("clusteredBarChart", ("Countries", "country_name"),
                                               ["AI-related remote % (n≥30)", "Not AI remote % (same countries)"], [CORE, NOTAI],
                                               "Fully remote share by country", "Countries with ≥ 30 AI-related postings of known work model",
                                               sort_measure="AI-related remote % (n≥30)", names=["AI-related", "Not AI"])),
] + footer([
    "7.7% of core AI postings with a known level are intern or entry-level, vs 28.4% of non-AI; 4% of those stating years ask 0–1.",
    "25% of core AI postings are fully remote vs 6% of non-AI (software & data engineering titles: AI-related 35% vs 15%).",
    "'Worldwide (WW)' is an eligibility label, not a remote flag: it appears on on-site jobs; 75% of remote postings state none.",
], "Career note"), {}))

# ---- write report files
if RP.exists():
    shutil.rmtree(RP)
wjson(DASH / f"{NAME}.pbip", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
    "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
wjson(RP / "definition.pbir", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
    "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
wjson(RP / "definition/version.json", {"$schema": f"{S}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})

BASE = "CY24SU10"
base_src = Path(r"C:\Program Files\WindowsApps\Microsoft.MicrosoftPowerBIDesktop_2.160.1233.0_x64__8wekyb3d8bbwe"
                r"\bin\WebView2Resources\minerva\sharedresources\BaseThemes") / f"{BASE}.json"
(RP / "StaticResources/SharedResources/BaseThemes").mkdir(parents=True, exist_ok=True)
shutil.copy(base_src, RP / f"StaticResources/SharedResources/BaseThemes/{BASE}.json")
THEME = "AIJobMarketSalmonPaper.json"
wjson(RP / f"StaticResources/RegisteredResources/{THEME}", {
    "name": "AI Job Market Salmon Paper",
    "dataColors": [CORE, BROAD, NOTAI, INK, "#5B8DBE", "#C26A85", INK2, "#E3D5C8"],
    "background": PANEL, "foreground": INK, "tableAccent": CORE,
    "textClasses": {
        "callout": {"fontSize": 20, "fontFace": "Segoe UI Semibold", "color": INK},
        "title": {"fontSize": 10.5, "fontFace": "Segoe UI Semibold", "color": INK},
        "header": {"fontSize": 10, "fontFace": "Segoe UI Semibold", "color": INK},
        "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": INK2},
    },
    "visualStyles": {
        "page": {"*": {"background": [{"color": {"solid": {"color": PAPER}}, "transparency": 0}],
                       "outspace": [{"color": {"solid": {"color": PAPER}}}]}},
        "*": {"*": {"border": [{"show": False}], "dropShadow": [{"show": False}],
                    "background": [{"show": False}]}}},
})
wjson(RP / "definition/report.json", {
    "$schema": f"{S}/report/3.4.0/schema.json",
    "themeCollection": {
        "baseTheme": {"name": BASE, "reportVersionAtImport": {"visual": "1.8.0", "report": "2.0.0", "page": "1.3.0"},
                      "type": "SharedResources"},
        "customTheme": {"name": THEME, "reportVersionAtImport": {"visual": "1.8.0", "report": "2.0.0", "page": "1.3.0"},
                        "type": "RegisteredResources"}},
    "resourcePackages": [
        {"name": "SharedResources", "type": "SharedResources",
         "items": [{"name": BASE, "path": f"BaseThemes/{BASE}.json", "type": "BaseTheme"}]},
        {"name": "RegisteredResources", "type": "RegisteredResources",
         "items": [{"name": THEME, "path": THEME, "type": "CustomTheme"}]}],
    "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True,
                 "allowChangeFilterTypes": True, "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True},
})
wjson(RP / "definition/pages/pages.json", {"$schema": f"{S}/pagesMetadata/1.1.0/schema.json",
                                           "pageOrder": [p[0] for p in PAGES], "activePageName": ARGS.active_page})
n_vis = 0
for pid, display, visuals, filters in PAGES:
    wjson(RP / f"definition/pages/{pid}/page.json", {
        "$schema": f"{S}/page/2.1.0/schema.json", "name": pid, "displayName": display,
        "displayOption": "FitToPage", "height": 720, "width": 1280,
        "objects": {"background": props(color=color(PAPER), transparency=0)}})
    placed = sidebar(pid)
    for vid, x, y, w, h, visual in visuals:
        cx, cw = to_content(x, w)
        placed.append((vid, cx, y, cw, h, visual))
    for z, (vid, x, y, w, h, visual) in enumerate(placed):
        name = f"{pid}_{vid}"
        wjson(RP / f"definition/pages/{pid}/visuals/{name}/visual.json",
              container(name, x, y, w, h, z, visual, filters.get(vid)))
        n_vis += 1
print(f"Wrote {SM.relative_to(ROOT)} ({len(TABLES)} tables, {len(MEASURES)} measures)")
print(f"Wrote {RP.relative_to(ROOT)} ({len(PAGES)} pages, {n_vis} visuals)")
