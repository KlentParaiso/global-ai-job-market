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
             f'VAR n = [{p}salary n]\nRETURN IF ( n > 0, FORMAT ( [{p}median salary], "$#,0" ) & IF ( n < 30, "*", "" ) )',
             None, "3 Salary"),
            (f"{p}salary coverage", f"DIVIDE ( [{p}salary n] + 0, [{seg} postings] )", "0%", "3 Salary"),
            # career: shares among postings where the field is known
            (f"{p}entry-level share",
             f'DIVIDE ( CALCULATE ( [{seg} postings], Postings[job_level] IN {{ "Intern", "Entry" }} ) + 0, '
             f'CALCULATE ( [{seg} postings], Postings[job_level] <> "Unknown" ) )', "0.0%", "4 Career"),
            (f"{p}remote share",
             f'DIVIDE ( CALCULATE ( [{seg} postings], Postings[work_model] = "Remote" ) + 0, '
             f'CALCULATE ( [{seg} postings], Postings[work_model] <> "Unknown" ) )', "0.0%", "4 Career"),
        ]
        m.append((f"{p}0-1 years share",
                  f'DIVIDE ( CALCULATE ( [{seg} postings], Postings[years_band] = "0-1 years" ) + 0, '
                  f'CALCULATE ( [{seg} postings], Postings[years_band] <> "Unknown" ) )', "0.0%", "4 Career"))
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
    ("Selected skill share", "DIVIDE ( [Core AI postings with anchor skill] + 0, [Core AI postings with skills] )", "0%", "2 Skills"),
    # ---- salary
    ("Annual salary postings",
     f'CALCULATE ( [Distinct postings], Postings[salary_status] = "valid_usd_annual", NOT ISBLANK ( Postings[salary_mid] ) )',
     "#,0", "3 Salary"),
    ("Median annual salary",
     f'CALCULATE ( MEDIAN ( Postings[salary_mid] ), {DUP}, Postings[salary_status] = "valid_usd_annual" )', "\\$#,0", "3 Salary"),
    ("US share of annual salaries",
     'DIVIDE ( CALCULATE ( [Annual salary postings], KEEPFILTERS ( Countries[country_iso3] = "USA" ) ) + 0, [Annual salary postings] )',
     "0%", "3 Salary"),
    # ---- career
    ("AI-related postings (known work model)",
     'IF ( SELECTEDVALUE ( Postings[work_model] ) <> "Unknown", [AI-related postings] )', "#,0", "4 Career"),
    ("AI-related remote % (n≥30)",
     'VAR known = CALCULATE ( [AI-related postings], Postings[work_model] <> "Unknown" )\n'
     'RETURN IF ( known >= 30 && SELECTEDVALUE ( Countries[country_iso3] ) <> "UNK",\n'
     '    DIVIDE ( CALCULATE ( [AI-related postings], Postings[work_model] = "Remote" ) + 0, known ) )', "0%", "4 Career"),
    ("Not AI remote % (same countries)",
     'IF ( NOT ISBLANK ( [AI-related remote % (n≥30)] ), [Not AI remote share] )', "0%", "4 Career"),
    ("Core AI postings (top 10 countries)",
     "VAR t = TOPN ( 10, FILTER ( ALLSELECTED ( Countries[country_name] ), NOT ISBLANK ( [Core AI postings (known country)] ) ),\n"
     "    [Core AI postings (known country)], DESC, Countries[country_name], ASC )\n"
     "RETURN IF ( SELECTEDVALUE ( Countries[country_name] ) IN t, [Core AI postings (known country)] )", "#,0", "1 Demand"),
    ("Remote AI open worldwide",
     'VAR remote = CALCULATE ( [AI-related postings], Postings[work_model] = "Remote" )\n'
     'RETURN DIVIDE ( CALCULATE ( [AI-related postings], Postings[work_model] = "Remote", Postings[eligibility_scope] = "Worldwide (WW)" ) + 0, remote )',
     "0.0%", "4 Career"),
] + seg_measures()

# Display-only measures: KPI values as text ("No data" instead of "(Blank)"), the line under each KPI, and chart titles
# that state the result for the current filters. They reuse the measures above; the only new sums are counts and shares.
KPI_KIND = {
    "Distinct postings": "n", "Core AI postings": "n", "Broad AI only postings": "n",
    "Core AI postings with skills": "n", "Broad AI only postings with skills": "n",
    "Core AI postings with anchor skill": "n", "Selected skill share": "p0",
    "Core AI median salary": "usd", "Broad AI only median salary": "usd", "Not AI median salary": "usd",
    "Core AI salary coverage": "p0", "US share of annual salaries": "p0",
    "Core AI entry-level share": "p1", "Core AI 0-1 years share": "p1",
    "Core AI remote share": "p1", "Broad AI only remote share": "p1", "Remote AI open worldwide": "p1",
}
KPI_FMT = {"n": 'FORMAT ( v + 0, "#,0" )', "p0": 'FORMAT ( v, "0%" )', "p1": 'FORMAT ( v, "0.0%" )', "usd": 'FORMAT ( v, "$#,0" )'}
MEASURES += [(f"KPI · {m}", f"VAR v = [{m}]\nRETURN " + (KPI_FMT[k] if k == "n" else f'IF ( ISBLANK ( v ), "No data", {KPI_FMT[k]} )'),
              None, "9 Display") for m, k in KPI_KIND.items()]


def sample_line(measure: str, what: str) -> str:
    return (f'VAR n = [{measure}] + 0\nRETURN "Job postings collected in June 2026 from employers\' hiring systems"\n'
            f'    & IF ( n < 30, ". {what}: " & n & ", too few to compare", "" )')


def pay_context(seg: str) -> str:
    return f'VAR n = [{seg} salary n] + 0\nRETURN IF ( n < 30, "n = " & n & ", too few to compare", FORMAT ( n, "#,0" ) & " postings with usable pay" )'


def top_skill(seg: str, text: str) -> str:  # ALL also removes the chart's Top N filter
    return (f'VAR t = TOPN ( 1, ADDCOLUMNS ( ALL ( Skills[skill_name] ), "@p", [{seg} skill %] ), [@p], DESC, Skills[skill_name], ASC )\n'
            f'RETURN IF ( [{seg} postings with skills] > 0,\n'
            f'    "Top skill in {text}: " & MAXX ( t, Skills[skill_name] ) & ", " & FORMAT ( MAXX ( t, [@p] ), "0%" ), "No {text} postings with skills in this selection" )')


def other(measure: str, before: str = "") -> str:
    return f'"{before}Not AI: " & IF ( ISBLANK ( [{measure}] ), "no data", FORMAT ( [{measure}], "0.0%" ) )'


DISPLAY = {
    # ---- market
    "Sample market": sample_line("Core AI postings", "Core AI postings"),
    "Context distinct": '"June 2026, possible duplicates left out"',
    "Context core": 'FORMAT ( [Core AI share] + 0, "0.0%" ) & " of distinct postings"',
    "Context broad": 'FORMAT ( [Broad AI only share] + 0, "0.0%" ) & " of distinct postings"',
    "Context pay": 'VAR n = [Core AI salary n] + 0\nRETURN IF ( n < 30, "n = " & n & ", too few to compare", "Not AI: " & FORMAT ( [Not AI median salary], "$#,0" ) )',
    "Context entry": other("Not AI entry-level share", "With interns. "),
    "Title roles":
        'VAR t = TOPN ( 1, ADDCOLUMNS ( VALUES ( Postings[role_family] ), "@n", [Core AI postings] ), [@n], DESC, Postings[role_family], ASC )\n'
        'RETURN IF ( [Core AI postings] > 0,\n'
        '    MAXX ( t, Postings[role_family] ) & ": " & FORMAT ( DIVIDE ( MAXX ( t, [@n] ), [Core AI postings] ), "0%" ) & " of core AI postings",\n'
        '    "No core AI postings in this selection" )',
    "Title countries":
        'VAR known = CALCULATE ( [Core AI postings], KEEPFILTERS ( Countries[country_iso3] <> "UNK" ) )\n'
        'VAR t = TOPN ( 1, ADDCOLUMNS ( VALUES ( Countries[country_name] ), "@n", [Core AI postings (known country)] ), [@n], DESC, Countries[country_name], ASC )\n'
        'RETURN IF ( known > 0, MAXX ( t, Countries[country_name] ) & ": " & FORMAT ( DIVIDE ( MAXX ( t, [@n] ), known ), "0%" ) & " of core AI postings",\n'
        '    "No core AI postings with a known country" )',
    "Subtitle countries":
        'VAR u = [Core AI country unknown %]\nRETURN "Top 10 countries" & IF ( u > 0, ". " & FORMAT ( u, "0%" ) & " of postings state none", "" )',
    # the Top N filter of the chart also reaches its title, so these two remove it first
    "Title employers":
        'VAR total = CALCULATE ( [Core AI postings], REMOVEFILTERS ( Companies ) )\n'
        'VAR t = TOPN ( 10, CALCULATETABLE ( ADDCOLUMNS ( VALUES ( Companies[company_name] ), "@n", [Core AI postings] ), REMOVEFILTERS ( Companies ) ), [@n], DESC, Companies[company_name], ASC )\n'
        'RETURN IF ( total > 0, "Top 10 employers: " & FORMAT ( DIVIDE ( SUMX ( t, [@n] ), total ), "0%" ) & " of core AI postings", "No employers with core AI postings" )',
    "Subtitle employers":
        '"Core AI postings. " & FORMAT ( CALCULATE ( [Employers with core AI postings], REMOVEFILTERS ( Companies ) ) + 0, "#,0" ) & " employers have at least one"',
    # ---- skills
    "Sample skills":
        'VAR n = [Core AI postings with skills] + 0\nVAR c = [Core AI postings with anchor skill] + 0\n'
        'RETURN "Job postings collected in June 2026 from employers\' hiring systems"\n'
        '    & SWITCH ( TRUE (), n < 30, ". Core AI postings with skills: " & n & ", too few to compare",\n'
        '        c < 30, ". Postings that list " & [Selected anchor skill] & ": " & c & ", too few to compare", "" )',
    "Context core skills": 'FORMAT ( DIVIDE ( [Core AI postings with skills] + 0, [Core AI postings], 0 ), "0%" ) & " of core AI postings"',
    "Context broad skills": 'FORMAT ( DIVIDE ( [Broad AI only postings with skills] + 0, [Broad AI only postings], 0 ), "0%" ) & " of broad AI only postings"',
    "Context chosen skill": '"Chosen skill: " & [Selected anchor skill]',
    "Context chosen share": '"of core AI postings that list skills"',
    "Title core skills": top_skill("Core AI", "core AI"),
    "Title broad skills": top_skill("Broad AI only", "broad AI only"),
    "Subtitle core skills": '"Top 15 skills, % of the " & FORMAT ( [Core AI postings with skills] + 0, "#,0" ) & " core AI postings that list skills"',
    "Subtitle broad skills": '"Top 15 skills, % of the " & FORMAT ( [Broad AI only postings with skills] + 0, "#,0" ) & " broad AI only postings that list skills"',
    "Title combinations":
        'VAR t = TOPN ( 1, FILTER ( ADDCOLUMNS ( ALL ( Skills[skill_name] ), "@p", CALCULATE ( [Co-listed %] ) ), [@p] > 0 ), [@p], DESC, Skills[skill_name], ASC )\n'
        'RETURN IF ( COUNTROWS ( t ) > 0,\n'
        '    FORMAT ( MAXX ( t, [@p] ), "0%" ) & " of postings that list " & [Selected anchor skill] & " also list " & MAXX ( t, Skills[skill_name] ),\n'
        '    "No core AI postings list " & [Selected anchor skill] & " with another skill" )',
    "Subtitle combinations": '"Top 12 skills, % of the " & FORMAT ( [Core AI postings with anchor skill] + 0, "#,0" ) & " core AI postings that list " & [Selected anchor skill]',
    # ---- salary
    "Sample salary": sample_line("Core AI salary n", "Core AI postings with usable pay"),
    "Context core pay": pay_context("Core AI"),
    "Context broad pay": pay_context("Broad AI only"),
    "Context other pay": pay_context("Not AI"),
    "Context coverage": 'FORMAT ( [Core AI salary n] + 0, "#,0" ) & " of " & FORMAT ( [Core AI postings] + 0, "#,0" ) & " postings"',
    "Context US share": '"of " & FORMAT ( [Annual salary postings] + 0, "#,0" ) & " postings with usable pay"',
    "Title pay by level":
        'VAR c = CALCULATE ( [Core AI median salary (n≥30)], Postings[job_level] = "Mid" )\n'
        'VAR o = CALCULATE ( [Not AI median salary (n≥30)], Postings[job_level] = "Mid" )\n'
        'RETURN IF ( c > 0 && o > 0, "Mid level: core AI " & FORMAT ( c, "$#,0" ) & ", other jobs " & FORMAT ( o, "$#,0" ),\n'
        '    "Too few mid-level postings with usable pay to compare" )',
    "Title pay by role":
        'VAR r = FILTER ( ADDCOLUMNS ( VALUES ( Postings[role_family] ), "@c", IF ( [Core AI salary n] >= 30, [Core AI median salary] ),\n'
        '    "@o", IF ( [Not AI salary n] >= 30, [Not AI median salary] ) ), [@c] > 0 && [@o] > 0 )\n'
        'VAR n = COUNTROWS ( r )\nVAR k = COUNTROWS ( FILTER ( r, [@c] > [@o] ) ) + 0\n'
        'RETURN IF ( n > 0, "Core AI jobs advertise more in " & IF ( k = n, "all ", k & " of the " ) & n & " role families with enough postings",\n'
        '    "No role family has enough postings to compare" )',
    # ---- careers
    "Sample career": sample_line("Core AI postings", "Core AI postings"),
    "Context years": other("Not AI 0-1 years share"),
    "Context remote": other("Not AI remote share"),
    "Context broad remote":
        '"of " & FORMAT ( CALCULATE ( [Broad AI only postings], Postings[work_model] <> "Unknown" ) + 0, "#,0" ) & " with a known work model"',
    "Context worldwide": '"of " & FORMAT ( CALCULATE ( [AI-related postings], Postings[work_model] = "Remote" ) + 0, "#,0" ) & " fully remote AI postings"',
    "Title levels":
        'VAR t = TOPN ( 1, ADDCOLUMNS ( VALUES ( Postings[job_level] ), "@p", CALCULATE ( [Core AI % by level] ) ), [@p], DESC, Postings[job_level], ASC )\n'
        'RETURN IF ( MAXX ( t, [@p] ) > 0, "Most common level in core AI: " & MAXX ( t, Postings[job_level] ) & ", " & FORMAT ( MAXX ( t, [@p] ), "0%" ),\n'
        '    "No core AI postings with a known job level" )',
    "Title years":
        'VAR c = CALCULATE ( [Core AI % by years], Postings[years_band] = "5-9 years" ) + CALCULATE ( [Core AI % by years], Postings[years_band] = "10+ years" )\n'
        'VAR o = CALCULATE ( [Not AI % by years], Postings[years_band] = "5-9 years" ) + CALCULATE ( [Not AI % by years], Postings[years_band] = "10+ years" )\n'
        'RETURN IF ( ISBLANK ( c ), "No core AI postings ask for 5 or more years",\n'
        '    "5 or more years: " & FORMAT ( c, "0%" ) & " of core AI jobs, " & FORMAT ( o + 0, "0%" ) & " of others" )',
    "Title worldwide":
        'VAR n = CALCULATE ( [AI-related postings], Postings[work_model] = "Remote" )\n'
        'VAR x = CALCULATE ( [AI-related postings], Postings[work_model] = "Remote", Postings[eligibility_scope] = "Not stated" )\n'
        'RETURN IF ( n > 0, FORMAT ( DIVIDE ( x + 0, n ), "0%" ) & " of remote AI postings do not say who can apply", "No fully remote AI postings in this selection" )',
    "Title remote countries":
        'VAR k = FILTER ( ADDCOLUMNS ( VALUES ( Countries[country_name] ), "@p", [AI-related remote % (n≥30)] ), NOT ISBLANK ( [@p] ) )\n'
        'VAR t = TOPN ( 1, k, [@p], DESC, Countries[country_name], ASC )\n'
        'RETURN SWITCH ( COUNTROWS ( k ) + 0, 0, "No country has 30 or more AI postings here",\n'
        '    1, MAXX ( t, Countries[country_name] ) & ": " & FORMAT ( MAXX ( t, [@p] ), "0%" ) & " of AI postings are fully remote",\n'
        '    MAXX ( t, Countries[country_name] ) & " has the highest remote share in AI: " & FORMAT ( MAXX ( t, [@p] ), "0%" ) )',
}
MEASURES += [(name, dax, None, "9 Display") for name, dax in DISPLAY.items()]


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
E = "Postings"  # all measures live on the Postings table

# ---- house style: white page, navy accent, hairline rules, chart titles that state the result
INK, INK2, LINE, GRID, FILL = "#1B2430", "#59636F", "#D9DEE4", "#E8ECF0", "#F3F5F7"  # text, second text, rules, grid, filters
ACCENT, MID, GREY, ALERT = "#12436D", "#4F93C0", "#C9CED4", "#B3261E"                # main, second group, context, weak results
SEMI, REG = "Segoe UI Semibold", "Segoe UI"
L, R, W = 32, 1248, 1216  # page margins and content width on the 1280 x 720 page
D = {"id": "default"}


def raw(value):
    return {"expr": {"Literal": {"Value": value}}}


def lit(v):
    if isinstance(v, dict):
        return v
    if isinstance(v, bool):
        return raw("true" if v else "false")
    if isinstance(v, (int, float)):
        return raw(f"{v}D")
    return raw("'" + str(v).replace("'", "''") + "'")


def color(c):
    return {"solid": {"color": lit(c)}}


def col(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def meas(prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": E}}, "Property": prop}}


def proj(field, display=None):
    inner = field.get("Column") or field["Measure"]
    ent, prop = inner["Expression"]["SourceRef"]["Entity"], inner["Property"]
    return {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": prop, **({"displayName": display} if display else {})}


def props(selector=None, **kw):
    return [{"properties": {k: lit(v) for k, v in kw.items()}, **({"selector": selector} if selector else {})}]


def text(v):
    """Fixed text, or a measure that writes the text."""
    return {"expr": v} if isinstance(v, dict) else lit(v)


def flat(title=None, sub=None, alt=None, **extra):
    """Visual container without box, shadow or padding; optional title, subtitle and alt text."""
    out = {k: props(show=False) for k in ("background", "border", "dropShadow", "title")}
    out["padding"] = props(top=0, bottom=0, left=0, right=0)
    if title:
        out["title"] = props(show=True, text=text(title), fontColor=color(INK), fontSize=11, fontFamily=SEMI, alignment="left", titleWrap=True)
    if sub:
        out["subTitle"] = props(show=True, text=text(sub), fontColor=color(INK2), fontSize=9, fontFamily=REG, alignment="left", titleWrap=True)
    if alt:
        out["general"] = props(altText=alt)
    return {**out, **extra}


def textbox(paras):
    return {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": [
        {"textRuns": [{"value": t, "textStyle": {"fontFamily": f, "fontSize": f"{s}pt", "color": c}}]} for t, f, s, c in paras]}}]},
        "visualContainerObjects": flat()}


def rule(c=LINE):
    return {"visualType": "shape", "objects": {
        "shape": props(tileShape="rectangle"), "outline": props(show=False),
        "fill": props(show=True) + props(D, fillColor=color(c), transparency=0)}, "visualContainerObjects": flat()}


def button(label, link, c=INK2, font=REG, align="center"):
    """Plain text link (Ctrl+click in Desktop, plain click in the service)."""
    return {"visualType": "actionButton", "objects": {
        "icon": props(show=False) + props(D, show=False), "fill": props(show=False), "outline": props(show=False),
        "text": props(show=True) + props(D, text=label, fontColor=color(c), fontSize=9.5, fontFamily=font, horizontalAlignment=align,
                                         verticalAlignment="middle", leftMargin=0, rightMargin=0)},
        "visualContainerObjects": flat(alt=label if link["type"] == "ClearAllSlicers" else f"Go to page: {label}", visualLink=props(show=True, **link)), "drillFilterOtherVisuals": True}


def cards(items, size, c, font, label=False):
    """One row of figures or short texts: [(measure, label)]."""
    return {"visualType": "cardVisual",
            "query": {"queryState": {"Data": {"projections": [proj(meas(m), n) for m, n in items]}}},
            "objects": {
                "layout": props(columnCount=raw(f"{len(items)}L"), cellPadding=raw("0L")) + props(D, paddingUniform=raw("0L")),
                "value": props(D, labelDisplayUnits=1, fontSize=size, fontFamily=font, fontColor=color(c), horizontalAlignment="left"),
                "label": props(D, show=label, fontSize=9, fontFamily=REG, fontColor=color(INK2), position="aboveValue", horizontalAlignment="left"),
                "fillCustom": props(D, show=False), "outline": props(show=False) + props(D, show=False)},
            "visualContainerObjects": flat(alt="Key figures of this page" if label else "Notes on the key figures"),
            "drillFilterOtherVisuals": True}


def slicer(field, header, group, single=False):
    return {"visualType": "slicer", "query": {"queryState": {"Values": {"projections": [{**proj(field, header), "active": True}]}}},
            "objects": {"data": props(mode="Dropdown"),
                        "selection": props(singleSelect=single, selectAllCheckboxEnabled=not single),
                        "header": props(show=True, text=header, fontColor=color(INK2), textSize=8, fontFamily=REG),
                        "items": props(fontColor=color(INK), background=color(FILL), textSize=9, fontFamily=REG)},
            "visualContainerObjects": flat(alt=f"{header} filter"),
            "syncGroup": {"groupName": group, "fieldChanges": True, "filterChanges": True}, "drillFilterOtherVisuals": True}


def by_rule(measure, cases, default=None):
    """Colour by value: cases = [(kind, limit, colour)], kind 2 = at or above, 3 = below."""
    return {"Conditional": {"Cases": [{"Condition": {"Comparison": {"ComparisonKind": k, "Left": meas(measure), "Right": {"Literal": {"Value": f"{lim}D"}}}},
                                       "Value": {"Literal": {"Value": f"'{c}'"}}} for k, lim, c in cases]}}


EACH = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}


def bars(cat, measures, title, sub, alt, colors=(ACCENT,), names=None, sort=None, vtype="clusteredBarChart", units=0, prec=0,
         axis=False, labels=True, fill=None, tips=(), margin=45, gap=35, cat_size=9, label_size=9):
    """Bar or column chart. sort = measure (descending); without it the category order is used. fill = colour expression."""
    names = names or [None] * len(measures)
    state = {"Category": {"projections": [{**proj(cat), "active": True}]},
             "Y": {"projections": [proj(meas(m), n) for m, n in zip(measures, names)]}}
    if tips:
        state["Tooltips"] = {"projections": [proj(meas(t)) for t in tips]}
    if fill:
        points = [{"properties": {"fill": {"solid": {"color": {"expr": fill}}}}, "selector": EACH}]
    elif len(measures) == 1:  # Power BI ignores the per-measure selector when there is only one series
        points = props(defaultColor=color(colors[0]), fill=color(colors[0]))
    else:
        points = [p for m, c in zip(measures, colors) for p in props({"metadata": f"{E}.{m}"}, fill=color(c))]
    return {"visualType": vtype,
            "query": {"queryState": state, "sortDefinition": {"isDefaultSort": True, "sort": [
                {"field": meas(sort) if sort else cat, "direction": "Descending" if sort else "Ascending"}]}},
            "objects": {
                "dataPoint": points,
                "labels": props(show=labels, color=color(INK), fontSize=label_size, fontFamily=REG, labelPosition="OutsideEnd",
                                labelDisplayUnits=units, labelPrecision=raw(f"{prec}L")),
                "legend": props(show=len(measures) > 1, position="Top", fontSize=9, labelColor=color(INK2), showTitle=False, fontFamily=REG),
                "categoryAxis": props(showAxisTitle=False, fontSize=cat_size, labelColor=color(INK2 if axis else INK), fontFamily=REG,
                                      gridlineShow=False, maxMarginFactor=raw(f"{margin}L"), innerPadding=gap, preferredCategoryWidth=20),
                "valueAxis": props(show=axis, showAxisTitle=False, gridlineShow=axis, gridlineColor=color(GRID), gridlineStyle="solid",
                                   fontSize=8, labelColor=color(INK2), start=0, labelDisplayUnits=units, labelPrecision=raw("1L"))},
            "visualContainerObjects": flat(title, sub, alt), "drillFilterOtherVisuals": True}


def table(fields, title, sub, alt, sort, total=None, red=(), widths=(), row_pad=2):
    """fields = [(field, header)]; red = [(measure, kind, limit)] as in by_rule; numbers are right-aligned."""
    refs = [proj(f, n) for f, n in fields]
    white = color("#FFFFFF")
    values = props(fontColorPrimary=color(INK), fontColorSecondary=color(INK), fontSize=9, fontFamily=REG,
                   backColorPrimary=white, backColorSecondary=white)
    for m, kind, limit in red:
        values.append({"properties": {"fontColor": {"solid": {"color": {"expr": by_rule(m, [(kind, limit, ALERT)])}}}},
                       "selector": {**EACH, "metadata": f"{E}.{m}"}})
    return {"visualType": "tableEx",
            "query": {"queryState": {"Values": {"projections": refs}},
                      "sortDefinition": {"sort": [{"field": sort, "direction": "Descending"}], "isDefaultSort": False}},
            "objects": {
                "columnHeaders": props(fontColor=color(INK2), fontSize=9, fontFamily=REG, backColor=white, wordWrap=True),
                "values": values,
                "total": props(totals=bool(total), fontColor=color(INK), fontSize=9, fontFamily=SEMI, backColor=white, label=total or ""),
                "grid": props(gridHorizontal=True, gridHorizontalColor=color(GRID), gridHorizontalWeight=1, gridVertical=False,
                              outlineColor=color(INK2), outlineWeight=1, rowPadding=row_pad),
                "columnFormatting": [p for r in refs if "Measure" in r["field"] for p in props(
                    {"metadata": r["queryRef"]}, alignment="Right", styleHeader=True, styleValues=True, styleTotal=True)],
                "columnWidth": [p for r, w in zip(refs, widths) for p in props({"metadata": r["queryRef"]}, value=w)]},
            "visualContainerObjects": flat(title, sub, alt), "drillFilterOtherVisuals": True}


def topn(field, by, n):
    """Top N filter. It also filters the title measure of the visual, so that measure must remove it (REMOVEFILTERS)."""
    c = field["Column"]
    ent, prop = c["Expression"]["SourceRef"]["Entity"], c["Property"]
    source = {"Column": {"Expression": {"SourceRef": {"Source": "c"}}, "Property": prop}}
    query = {"Version": 2, "From": [{"Name": "c", "Entity": ent, "Type": 0}, {"Name": "m", "Entity": E, "Type": 0}],
             "Select": [{**source, "Name": "field"}],
             "OrderBy": [{"Direction": 2, "Expression": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": by}}}], "Top": n}
    return {"name": f"top_{prop}", "field": field, "type": "TopN", "filter": {
        "Version": 2, "From": [{"Name": "s", "Expression": {"Subquery": {"Query": query}}, "Type": 2}, {"Name": "c", "Entity": ent, "Type": 0}],
        "Where": [{"Condition": {"In": {"Expressions": [source], "Table": {"SourceRef": {"Source": "s"}}}}}]}}


def frame(report, pages, active, question, sample, filters, kpis, notes):
    """Everything that sits in the same place on every page.
    pages = [(id, tab label, tab width)], filters = [(field, header, sync group, width)], kpis = [(measure, label, context measure)]."""
    out = [("report_name", L, 11, 420, 20, textbox([(report, SEMI, 9.5, INK)]))]
    x = R - sum(w for _, _, w in pages)
    for pid, label, w in pages:
        on = pid == active
        out.append((f"tab_{pid}", x, 6, w, 28, button(label, {"type": "PageNavigation", "navigationSection": pid},
                                                      ACCENT if on else INK2, SEMI if on else REG)))
        if on:
            out.append(("tab_active", x + 8, 35, w - 16, 3, rule(ACCENT)))
        x += w
    out += [("rule_top", L, 38, W, 1, rule()),
            ("question", L, 50, 660, 32, textbox([(question, SEMI, 15, INK)])),
            ("sample", L - 12, 78, 660, 26, cards([(sample, None)], 9, INK2, REG))]  # cards keep a fixed 12 px inner offset
    x = R - 84 - sum(w + 12 for *_, w in filters)
    for field, header, group, w in filters:
        out.append((f"slicer_{group}", x, 50, w, 50, slicer(field, header, group)))
        x += w + 12
    return out + [
        ("clear", R - 76, 74, 76, 24, button("Clear filters", {"type": "ClearAllSlicers"}, ACCENT, SEMI, "right")),
        ("rule_kpis", L, 112, W, 1, rule(INK)),
        ("kpis", L - 12, 113, W + 24, 62, cards([(m, n) for m, n, _ in kpis], 20, INK, SEMI, True)),
        ("kpi_context", L - 12, 168, W + 24, 26, cards([(c, None) for *_, c in kpis], 9, INK2, REG)),
        ("rule_body", L, 196, W, 1, rule()), ("rule_foot", L, 680, W, 1, rule()),
        ("notes", L, 685, W, 32, textbox([(n, REG, 8, INK2) for n in notes]))]


def write_page(folder, pid, display, visuals, filters):
    wjson(folder / "page.json", {"$schema": f"{S}/page/2.0.0/schema.json", "name": pid, "displayName": display,
                                 "displayOption": "FitToPage", "height": 720, "width": 1280,
                                 "objects": {"background": props(color=color("#FFFFFF"), transparency=0)}})
    for z, (name, x, y, w, h, visual) in enumerate(visuals):
        obj = {"$schema": f"{S}/visualContainer/2.0.0/schema.json", "name": f"{pid}_{name}",
               "position": {"x": x, "y": y, "z": z * 1000, "width": w, "height": h, "tabOrder": z * 1000}, "visual": visual}
        if name in filters:
            obj["filterConfig"] = {"filters": filters[name]}
        wjson(folder / f"visuals/{pid}_{name}/visual.json", obj)


def theme(name):
    return {"name": name, "dataColors": [ACCENT, MID, GREY, ALERT, INK2, "#8FB3CF", INK, LINE],
            "background": "#FFFFFF", "foreground": INK, "tableAccent": LINE, "good": ACCENT, "neutral": GREY, "bad": ALERT,
            "maximum": ACCENT, "center": MID, "minimum": "#DCE7EF",
            "textClasses": {"callout": {"fontSize": 20, "fontFace": SEMI, "color": INK}, "title": {"fontSize": 11, "fontFace": SEMI, "color": INK},
                            "header": {"fontSize": 9, "fontFace": SEMI, "color": INK}, "label": {"fontSize": 9, "fontFace": REG, "color": INK2}},
            "visualStyles": {
                "page": {"*": {"background": [{"color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
                               "outspace": [{"color": {"solid": {"color": FILL}}, "transparency": 0}]}},
                "*": {"*": {"border": [{"show": False}], "dropShadow": [{"show": False}], "background": [{"show": False}]}}}}


# ---- pages
TABS = [("market", "Market", 78), ("skills", "Skills", 70), ("salary", "Salary", 70), ("career", "Careers", 78)]
SOURCE = "Source: NextGig, Multi-ATS Job Postings Snapshot, June 2026 (CC BY 4.0). One snapshot: not a trend, and not a census of the labour market."
GROUPS = ("Core AI: the title names AI, or the posting asks for AI-building skills. Broad AI only: the posting asks only for AI use or adjacent skills. "
          "No posting is in both groups.")
SEG3, C3 = ["Core AI", "Broad AI only", "Not AI"], [ACCENT, MID, GREY]
COUNTRY, ROLE, SKILL, EMPLOYER = (col("Countries", "country_name"), col("Postings", "role_family"), col("Skills", "skill_name"),
                                  col("Companies", "company_name"))
LEVEL, YEARS = col("Postings", "job_level"), col("Postings", "years_band")
PAGES = []


def page(pid, question, kpis, visuals, notes, filters=None):
    label = next(t for p, t, _ in TABS if p == pid)
    PAGES.append((pid, label, frame(
        "Global AI job market report", TABS, pid, question, f"Sample {pid}",
        [(COUNTRY, "Country", "country", 170), (ROLE, "Role family (from job title)", "role", 240)],
        [(f"KPI · {m}", n, c) for m, n, c in kpis], notes) + visuals, filters or {}))


page("market", "How much of the job market is AI work, and who is hiring?", [
    ("Distinct postings", "Distinct job postings", "Context distinct"),
    ("Core AI postings", "Core AI postings", "Context core"),
    ("Broad AI only postings", "Broad AI only postings", "Context broad"),
    ("Core AI median salary", "Median core AI pay (US$ a year)", "Context pay"),
    ("Core AI entry-level share", "Entry-level share of core AI", "Context entry"),
], [
    ("roles", L, 206, 500, 468, bars(
        ROLE, ["Core AI postings", "Broad AI only postings"], meas("Title roles"), "Number of postings by role family, assigned from the job title",
        "Bar chart of core AI and broad AI only postings for each role family", (ACCENT, MID), SEG3[:2], "Core AI postings", gap=30)),
    ("rule_1", 548, 206, 1, 464, rule()),
    ("countries", 564, 206, 322, 468, bars(
        COUNTRY, ["Core AI postings (top 10 countries)"], meas("Title countries"), meas("Subtitle countries"),
        "Bar chart of the ten countries with the most core AI postings", names=["Core AI postings"], sort="Core AI postings (top 10 countries)", gap=45)),
    ("rule_2", 902, 206, 1, 464, rule()),
    ("employers", 918, 206, 330, 468, bars(
        EMPLOYER, ["Core AI postings"], meas("Title employers"), meas("Subtitle employers"),
        "Bar chart of the ten employers with the most core AI postings", sort="Core AI postings", gap=45, margin=50)),
], [GROUPS + " Pay is the midpoint of the advertised range.", SOURCE],
    {"employers": [topn(EMPLOYER, "Core AI postings", 10)]})

page("skills", "Which skills do AI postings ask for?", [
    ("Core AI postings with skills", "Core AI postings that list skills", "Context core skills"),
    ("Broad AI only postings with skills", "Broad AI only postings that list skills", "Context broad skills"),
    ("Core AI postings with anchor skill", "Core AI postings with the chosen skill", "Context chosen skill"),
    ("Selected skill share", "Share with the chosen skill", "Context chosen share"),
], [
    ("core_skills", L, 206, 372, 468, bars(
        SKILL, ["Core AI skill %"], meas("Title core skills"), meas("Subtitle core skills"),
        "Bar chart of the 15 skills listed most often in core AI postings", sort="Core AI skill %", gap=40, margin=50)),
    ("rule_1", 420, 206, 1, 464, rule()),
    ("broad_skills", 436, 206, 380, 468, bars(
        SKILL, ["Broad AI only skill %"], meas("Title broad skills"), meas("Subtitle broad skills"),
        "Bar chart of the 15 skills listed most often in broad AI only postings", (MID,), sort="Broad AI only skill %", gap=40, margin=55)),
    ("rule_2", 832, 206, 1, 464, rule()),
    ("anchor", 843, 206, 411, 50, slicer(col("AnchorSkill", "anchor_skill"), "Choose a skill to see what is listed with it (Python if none)", "anchor", True)),
    ("combos", 848, 270, 400, 404, bars(
        SKILL, ["Co-listed %"], meas("Title combinations"), meas("Subtitle combinations"),
        "Bar chart of the 12 skills listed most often together with the chosen skill", sort="Co-listed %", gap=40)),
], [GROUPS + " Each skill is counted once per posting.", SOURCE], {
    "core_skills": [topn(SKILL, "Core AI skill postings", 15)], "broad_skills": [topn(SKILL, "Broad AI only skill postings", 15)],
    "combos": [topn(SKILL, "Co-listed core AI postings", 12)]})

page("salary", "What pay do AI postings advertise?", [
    ("Core AI median salary", "Core AI, median (US$ a year)", "Context core pay"),
    ("Broad AI only median salary", "Broad AI only, median (US$ a year)", "Context broad pay"),
    ("Not AI median salary", "Not AI, median (US$ a year)", "Context other pay"),
    ("Core AI salary coverage", "Core AI postings with usable pay", "Context coverage"),
    ("US share of annual salaries", "Salaries from US postings", "Context US share"),
], [
    ("by_level", L, 206, 420, 468, bars(
        LEVEL, [f"{s} median salary (n≥30)" for s in SEG3], meas("Title pay by level"),
        "Median pay, US$ thousand a year. Groups under 30 postings are hidden.",
        "Bar chart of median advertised pay by job level for core AI, broad AI only and other postings", C3, SEG3, units=1000, gap=25)),
    ("rule_1", 468, 206, 1, 464, rule()),
    ("by_role", 484, 206, 764, 468, table(
        [(ROLE, "Role family")] + [(meas(m), n) for s, a, b in zip(SEG3, ("Core AI", "Broad AI only", "Not AI"), ("n", "n ", "n  "))
                                   for m, n in ((f"{s} median salary (flagged)", a), (f"{s} salary n", b))],
        meas("Title pay by role"), "Median advertised pay by role family, US$ a year. n = postings. * = fewer than 30 postings, too few to compare.",
        "Table of median advertised pay and number of postings by role family", meas("Core AI salary n"), total="All roles",
        widths=[230, 100, 70, 110, 70, 100, 70], row_pad=8)),
], [GROUPS + " Pay is the midpoint of the advertised yearly range, not actual pay.", SOURCE])

ELIGIBILITY = col("Postings", "eligibility_scope")
page("career", "How open are AI jobs to newcomers and to remote work?", [
    ("Core AI entry-level share", "Entry-level share of core AI", "Context entry"),
    ("Core AI 0-1 years share", "Core AI asking for 0-1 years", "Context years"),
    ("Core AI remote share", "Core AI, fully remote", "Context remote"),
    ("Broad AI only remote share", "Broad AI only, fully remote", "Context broad remote"),
    ("Remote AI open worldwide", "Remote AI jobs open worldwide", "Context worldwide"),
], [
    ("levels", L, 206, 380, 468, bars(
        LEVEL, ["Core AI % by level", "Not AI % by level"], meas("Title levels"), "% of postings with a known job level",
        "Bar chart of job levels for core AI and other postings", (ACCENT, GREY), ["Core AI", "Not AI"], tips=("Broad AI only % by level",), gap=25)),
    ("rule_1", 428, 206, 1, 464, rule()),
    ("years", 444, 206, 392, 226, bars(
        YEARS, ["Core AI % by years", "Not AI % by years"], meas("Title years"), "% of postings that state the years of experience",
        "Column chart of years of experience asked for core AI and other postings", (ACCENT, GREY), ["Core AI", "Not AI"],
        vtype="clusteredColumnChart", tips=("Broad AI only % by years",), gap=30)),
    ("rule_row", 444, 444, 392, 1, rule()),
    ("eligibility", 444, 454, 392, 220, {
        "visualType": "hundredPercentStackedBarChart",
        "query": {"queryState": {
            "Category": {"projections": [{**proj(col("Postings", "work_model")), "active": True}]},
            "Series": {"projections": [proj(ELIGIBILITY)]},
            "Y": {"projections": [proj(meas("AI-related postings (known work model)"), "AI postings")]}},
            "sortDefinition": {"sort": [{"field": col("Postings", "work_model"), "direction": "Ascending"}], "isDefaultSort": True}},
        "objects": {  # "Not stated" is darker than the "Not AI" grey: white labels stay readable and the two meanings stay apart
            "dataPoint": [{"properties": {"fill": color(c)}, "selector": {"data": [{"scopeId": {"Comparison": {
                "ComparisonKind": 0, "Left": ELIGIBILITY, "Right": {"Literal": {"Value": f"'{v}'"}}}}}]}}
                for v, c in (("Worldwide (WW)", ACCENT), ("One country or region", MID), ("Not stated", "#6B7785"))],
            "labels": props(show=True, fontSize=9, labelPrecision=raw("0L"), color=color("#FFFFFF"), fontFamily=REG),
            "legend": props(show=True, position="Top", fontSize=9, labelColor=color(INK2), showTitle=False, fontFamily=REG),
            "categoryAxis": props(showAxisTitle=False, fontSize=9, labelColor=color(INK), fontFamily=REG, innerPadding=30),
            "valueAxis": props(show=False, showAxisTitle=False, gridlineShow=False)},
        "visualContainerObjects": flat(meas("Title worldwide"), "Where AI postings accept applicants from, by work model",
                                       "Stacked bar chart of where AI postings accept applicants from, by work model"),
        "drillFilterOtherVisuals": True}),
    ("rule_2", 852, 206, 1, 464, rule()),
    ("remote_country", 868, 206, 380, 468, bars(
        COUNTRY, ["AI-related remote % (n≥30)", "Not AI remote % (same countries)"], meas("Title remote countries"),
        "% fully remote. Countries with 30 or more AI postings.",
        "Bar chart of the fully remote share by country for AI and other postings", (ACCENT, GREY), ["AI (core and broad)", "Not AI"],
        "AI-related remote % (n≥30)", gap=25)),
], ["Core AI: the title names AI, or the posting asks for AI-building skills. Broad AI only: the posting asks only for AI use or adjacent skills. "
    "Entry level includes interns. Unknown values are left out of every share.",
    SOURCE + " The worldwide label comes from the source and also appears on on-site jobs."])

# ---- write report files
BASE, THEME = "CY24SU10", "AIJobMarketReport.json"
BASE_FILE = RP / f"StaticResources/SharedResources/BaseThemes/{BASE}.json"
base_theme = BASE_FILE.read_bytes()  # keep the committed copy: Power BI's install path changes with every update
shutil.rmtree(RP)
BASE_FILE.parent.mkdir(parents=True)
BASE_FILE.write_bytes(base_theme)
wjson(DASH / f"{NAME}.pbip", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
    "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})
wjson(RP / "definition.pbir", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
    "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
wjson(RP / "definition/version.json", {"$schema": f"{S}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
wjson(RP / f"StaticResources/RegisteredResources/{THEME}", theme("AI Job Market Report"))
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
for pid, display, visuals, filters in PAGES:
    write_page(RP / f"definition/pages/{pid}", pid, display, visuals, filters)
print(f"Wrote {SM.relative_to(ROOT)} ({len(TABLES)} tables, {len(MEASURES)} measures)")
print(f"Wrote {RP.relative_to(ROOT)} ({len(PAGES)} pages, {sum(len(p[2]) for p in PAGES)} visuals)")
