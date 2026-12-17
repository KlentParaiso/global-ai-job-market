"""
Phase 5 - Validate the Power BI dashboard against the SQL results.

Needs dashboard/AIJobMarket.pbip open (and refreshed) in Power BI Desktop. Runs DAX queries against
the open model through src/dax_query.ps1 and compares them with the NextGig SQLite views.
Writes reports/validation/dashboard_validation_results.csv; exits 1 if any check fails.

    python src/12_validate_dashboard.py
"""

from __future__ import annotations

import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
results = []


def dax(query: str) -> pd.DataFrame:
    with tempfile.TemporaryDirectory() as tmp:
        qf, out = Path(tmp) / "q.dax", Path(tmp) / "out.csv"
        qf.write_text(query, encoding="utf-8")
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                            str(ROOT / "src/dax_query.ps1"), "-QueryFile", str(qf), "-OutCsv", str(out)],
                           capture_output=True, text=True)
        if r.returncode or not out.exists():
            raise RuntimeError(r.stdout + r.stderr)
        df = pd.read_csv(out, encoding="utf-8-sig", keep_default_na=False, na_values=[""])
    # 'Postings[role_family]' -> 'role_family', '[core]' -> 'core'
    return df.rename(columns=lambda c: re.sub(r"^.*\[(.*)\]$", r"\1", c))


def check(name, ok, detail=""):
    results.append({"check": name, "status": "PASS" if ok else "FAIL", "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}  ({detail})")


def compare(name, pbi, sql, keys, cols, tol=0.001):
    m = pbi.merge(sql, on=keys, how="outer", suffixes=("_pbi", "_sql"), indicator=True)
    unmatched = int((m["_merge"] != "both").sum())
    diffs = sum(int((~np.isclose(m[f"{c}_pbi"].astype(float), m[f"{c}_sql"].astype(float),
                                 atol=tol, equal_nan=True)).sum()) for c in cols)
    check(name, unmatched == 0 and diffs == 0, f"{len(sql)} rows; unmatched {unmatched}; value diffs {diffs}")


con = sqlite3.connect(f"file:{ROOT / 'data/processed/nextgig.sqlite'}?mode=ro", uri=True)
roles_sql = re.split(r"^-- name: (\w+)\s*$", (ROOT / "sql/eda_queries.sql").read_text(encoding="utf-8"), flags=re.M)
con.executescript(dict(zip(roles_sql[1::2], roles_sql[2::2]))["create_role_family"])
q = lambda s: pd.read_sql_query(s, con)  # noqa: E731
SEGS = ["Core AI", "Broad AI only", "Not AI"]

# ---- 1. headline KPIs
k = dax("""EVALUATE ROW ( "distinct", [Distinct postings], "all_rows", [All rows (incl. possible duplicates)],
    "core", [Core AI postings], "broad", [Broad AI only postings], "notai", [Not AI postings],
    "core_dup", [Core AI postings (incl. possible duplicates)], "employers", [Employers with core AI postings],
    "core_share", [Core AI share], "us_salary_share", [US share of annual salaries] )""").iloc[0]
s = q("""SELECT (SELECT COUNT(*) FROM v_posting_distinct) distinct_, (SELECT COUNT(*) FROM fact_posting) all_rows,
    (SELECT SUM(ai_category='Core AI') FROM v_posting_distinct) core, (SELECT SUM(ai_category='Broad AI only') FROM v_posting_distinct) broad,
    (SELECT SUM(ai_category='Not AI') FROM v_posting_distinct) notai, (SELECT SUM(is_ai_core) FROM fact_posting) core_dup,
    (SELECT COUNT(DISTINCT company_id) FROM v_posting_distinct WHERE is_ai_core=1) employers,
    (SELECT 1.0*SUM(country_iso3='USA')/COUNT(*) FROM v_salary_postings WHERE salary_period='year' AND salary_mid IS NOT NULL) us_share""").iloc[0]
s["core_share"] = s.core / s.distinct_
for key, sk in [("distinct", "distinct_"), ("all_rows", "all_rows"), ("core", "core"), ("broad", "broad"), ("notai", "notai"),
                ("core_dup", "core_dup"), ("employers", "employers"), ("core_share", "core_share"), ("us_salary_share", "us_share")]:
    check(f"KPI {key}", np.isclose(float(k[key]), float(s[sk]), atol=1e-6), f"Power BI {k[key]} vs SQL {s[sk]}")

# ---- 2. role families and countries
pbi = dax('EVALUATE SUMMARIZECOLUMNS ( Postings[role_family], "core", [Core AI postings], "broad", [Broad AI only postings] )')
sql = q("""SELECT r.role_family, SUM(p.ai_category='Core AI') core, SUM(p.ai_category='Broad AI only') broad
           FROM v_posting_distinct p JOIN v_role_family r USING (posting_id) GROUP BY 1""")
compare("Role family counts (core, broad-only)", pbi.fillna(0), sql, ["role_family"], ["core", "broad"])

pbi = dax('EVALUATE SUMMARIZECOLUMNS ( Countries[country_iso3], "core", [Core AI postings], "postings", [Distinct postings] )')
sql = q("""SELECT COALESCE(country_iso3,'UNK') country_iso3, core_ai_postings core, postings FROM v_geography""")
compare("Country counts (core AI, all postings)", pbi.fillna(0), sql, ["country_iso3"], ["core", "postings"])

pbi = dax('EVALUATE TOPN ( 10, SUMMARIZECOLUMNS ( Companies[company_name], "core", [Core AI postings] ), [core], DESC )')
sql = q("SELECT company_name, core_ai_postings core FROM v_company_ai_demand ORDER BY core DESC, company_name LIMIT 10")
check("Top 10 employers identical", sorted(zip(pbi.company_name, pbi.core)) == sorted(zip(sql.company_name, sql.core)),
      ", ".join(f"{a} {b}" for a, b in zip(sql.company_name[:3], sql.core[:3])) + " ...")

# ---- 3. skills (no double counting) and combinations
pbi = dax("""EVALUATE FILTER ( SUMMARIZECOLUMNS ( Skills[skill_name], "core", [Core AI skill postings], "core_pct", [Core AI skill %],
    "broad", [Broad AI only skill postings], "broad_pct", [Broad AI only skill %] ), [core] + [broad] > 0 )""").fillna(0)
sql = q("""SELECT d.skill_name, SUM(CASE WHEN v.segment='Core AI' THEN v.postings END) core,
                  SUM(CASE WHEN v.segment='Core AI' THEN v.pct_of_segment END)/100.0 core_pct,
                  SUM(CASE WHEN v.segment='Broad AI only' THEN v.postings END) broad,
                  SUM(CASE WHEN v.segment='Broad AI only' THEN v.pct_of_segment END)/100.0 broad_pct
           FROM v_skill_demand v JOIN dim_skill d USING (skill_id)
           WHERE v.segment IN ('Core AI','Broad AI only') GROUP BY d.skill_name""").fillna(0)
compare("Skill counts and % (every skill, core + broad-only)", pbi, sql, ["skill_name"], ["core", "core_pct", "broad", "broad_pct"], tol=0.0001)

pbi = dax("""EVALUATE FILTER ( SUMMARIZECOLUMNS ( Skills[skill_name], "co", [Co-listed core AI postings] ), NOT ISBLANK ( [co] ) )""")
sql = q("""WITH core AS (SELECT b.posting_id, b.skill_id FROM bridge_posting_skill b JOIN v_posting_distinct p USING (posting_id)
                         WHERE p.is_ai_core = 1),
                py AS (SELECT c.posting_id FROM core c JOIN dim_skill d USING (skill_id) WHERE d.skill_name = 'Python')
           SELECT d.skill_name, COUNT(*) co FROM core c JOIN py USING (posting_id) JOIN dim_skill d USING (skill_id)
           WHERE d.skill_name <> 'Python' GROUP BY d.skill_name""")
compare("Skill combinations with Python (default anchor)", pbi, sql, ["skill_name"], ["co"])
anchor_n = dax('EVALUATE ROW ( "n", [Core AI postings with anchor skill] )').n[0]
check("Core AI postings listing Python", anchor_n == 700, f"Power BI {anchor_n} vs SQL 700 (v_skill_demand)")

# ---- 4. salary medians by AI group and level
measures = ", ".join(f'"{s}|n", [{s} salary n], "{s}|median", [{s} median salary]' for s in SEGS)
pbi = dax(f"EVALUATE SUMMARIZECOLUMNS ( Postings[job_level], {measures} )")
pbi = pbi.melt(id_vars="job_level").dropna()
pbi[["segment", "stat"]] = pbi.variable.str.split("|", expand=True)
pbi = pbi.pivot_table(index=["segment", "job_level"], columns="stat", values="value").reset_index()
sql = q("""SELECT segment, job_level, postings_with_range n, median_mid median FROM v_salary_summary
           WHERE salary_period='year' AND segment IN ('Core AI','Broad AI only','Not AI') AND job_level <> 'All levels'""")
compare("Median annual salary and n by AI group x level", pbi, sql, ["segment", "job_level"], ["n", "median"], tol=0.01)
tot = dax(f'EVALUATE ROW ( {measures} )').iloc[0]
sql = q("""SELECT segment, postings_with_range n, median_mid median FROM v_salary_summary
           WHERE salary_period='year' AND job_level='All levels' AND segment IN ('Core AI','Broad AI only','Not AI')""")
ok = all(np.isclose(tot[f"{r.segment}|median"], r.median) and tot[f"{r.segment}|n"] == r.n for r in sql.itertuples())
check("Median annual salary KPIs (all levels)", ok, "; ".join(f"{r.segment} ${r.median:,.0f} (n={r.n})" for r in sql.itertuples()))

# ---- 5. career: entry-level and remote shares
measures = ", ".join(f'"{s}|entry", [{s} entry-level share], "{s}|remote", [{s} remote share]' for s in SEGS)
k = dax(f"EVALUATE ROW ( {measures} )").iloc[0]
lvl = q("""SELECT segment, SUM(CASE WHEN value IN ('Intern','Entry') THEN postings END)*1.0/SUM(CASE WHEN value<>'Unknown' THEN postings END) entry
           FROM v_experience_mix WHERE dimension='Job level' GROUP BY segment""").set_index("segment").entry
rem = q("""SELECT segment, pct_of_known/100.0 remote FROM v_remote_work WHERE work_model='Remote'""").set_index("segment").remote
for sgm in SEGS:
    check(f"{sgm} entry-level share", np.isclose(k[f"{sgm}|entry"], lvl[sgm], atol=1e-6), f"{k[f'{sgm}|entry']:.4f} vs {lvl[sgm]:.4f}")
    check(f"{sgm} remote share", np.isclose(k[f"{sgm}|remote"], rem[sgm], atol=1e-4), f"{k[f'{sgm}|remote']:.4f} vs {rem[sgm]:.4f}")
measures = ", ".join(f'"{s}", [{s} % by years]' for s in SEGS)
pbi = dax(f"EVALUATE SUMMARIZECOLUMNS ( Postings[years_band], {measures} )").dropna().melt(id_vars="years_band", var_name="segment", value_name="pct")
sql = q("""SELECT segment, value years_band, pct_of_known/100.0 pct FROM v_experience_mix
           WHERE dimension='Years of experience' AND value<>'Unknown' AND segment IN ('Core AI','Broad AI only','Not AI')""")
compare("Years-of-experience mix (% of known)", pbi, sql, ["segment", "years_band"], ["pct"], tol=1e-4)

# ---- 6. eligibility vs remote (AI-related postings)
pbi = dax("""EVALUATE SUMMARIZECOLUMNS ( Postings[work_model], Postings[eligibility_scope], "n", [AI-related postings] )""")
ex = pd.read_csv(ROOT / "data/processed/powerbi/postings.csv", usecols=["is_possible_duplicate", "is_ai_broad", "work_model", "eligibility_scope"])
ex = ex[(ex.is_possible_duplicate == 0) & (ex.is_ai_broad == 1)].groupby(["work_model", "eligibility_scope"]).size().rename("n").reset_index()
compare("Eligibility label x work model (AI-related)", pbi, ex, ["work_model", "eligibility_scope"], ["n"])

out = pd.DataFrame(results)
out.to_csv(ROOT / "reports/validation/dashboard_validation_results.csv", index=False, encoding="utf-8")
n_fail = int((out.status == "FAIL").sum())
print(f"\n{len(out) - n_fail} passed, {n_fail} failed")
sys.exit(1 if n_fail else 0)
