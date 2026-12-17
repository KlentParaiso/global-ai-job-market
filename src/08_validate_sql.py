"""
Phase 3 - Validate the SQLite databases against independent pandas results.

Every view is recomputed in pandas from the Phase 2 parquet files and compared row by row.
Writes reports/validation/sql_validation_results.csv; exits 1 if any check fails.
Run from the project root (after 07_build_database.py):
    python src/08_validate_sql.py
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data/processed"
results = []


def check(name, ok, detail=""):
    results.append({"check": name, "status": "PASS" if ok else "FAIL", "detail": str(detail)})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail != "" else ""))


def frames_equal(name, sql_df, py_df, keys, cols, tol=0.01):
    """Outer-join on keys and compare value columns (numeric tolerance)."""
    m = sql_df.merge(py_df, on=keys, how="outer", suffixes=("_sql", "_py"), indicator=True)
    missing = int((m["_merge"] != "both").sum())
    diffs = 0
    for c in cols:
        a, b = m[f"{c}_sql"].astype(float), m[f"{c}_py"].astype(float)
        diffs += int((~(np.isclose(a, b, atol=tol, equal_nan=True))).sum())
    check(name, missing == 0 and diffs == 0, f"{len(py_df):,} rows; unmatched {missing}; value diffs {diffs}")


con = sqlite3.connect(PROC / "nextgig.sqlite")
q = lambda sql: pd.read_sql_query(sql, con)  # noqa: E731

posts = pd.read_parquet(PROC / "nextgig/postings_clean.parquet")
skills = pd.read_parquet(PROC / "nextgig/posting_skills.parquet")
dist = posts[~posts.is_possible_duplicate]

# Segments, computed independently of the SQL view
seg = pd.concat([
    dist.assign(segment="All postings"),
    dist.assign(segment=dist.ai_category),
    dist[dist.is_ai_broad].assign(segment="Broad AI (incl. core)"),
])

# ---------------------------------------------------------------- structure
check("SQLite integrity_check", q("PRAGMA integrity_check").iloc[0, 0] == "ok")
check("No foreign key violations", q("PRAGMA foreign_key_check").empty)
counts = {
    "fact_posting": len(posts), "bridge_posting_skill": len(skills),
    "dim_skill": skills.skill_key.nunique(), "dim_company": posts.company_name.nunique(),
    "dim_country": posts.country_iso3.nunique(),
}
for t, n in counts.items():
    got = q(f"SELECT COUNT(*) n FROM {t}").n[0]
    check(f"Row count {t} = Python", got == n, f"{got:,} vs {n:,}")
check("Every posting's company and country links resolve",
      q("""SELECT COUNT(*) n FROM fact_posting p LEFT JOIN dim_company c USING(company_id)
           LEFT JOIN dim_country d USING(country_iso3)
           WHERE c.company_id IS NULL OR (p.country_iso3 IS NOT NULL AND d.country_iso3 IS NULL)""").n[0] == 0)

# ---------------------------------------------------------------- flags preserved
flags = ["is_possible_duplicate", "salary_period_corrected", "salary_bounds_swapped", "salary_wide_range",
         "is_ai_core", "is_ai_broad", "coordinates_suspect", "ai_text_mention"]
sql_sums = q("SELECT " + ", ".join(f"SUM({f}) {f}" for f in flags) + " FROM fact_posting").iloc[0]
bad = {f: (int(sql_sums[f]), int(posts[f].sum())) for f in flags if int(sql_sums[f]) != int(posts[f].sum())}
check("Flag totals identical (duplicates, salary corrections, AI, coordinates)", not bad, bad or "8 flags")
st = q("SELECT salary_status, COUNT(*) n FROM fact_posting GROUP BY 1").set_index("salary_status").n
check("salary_status distribution identical", st.sort_index().equals(posts.salary_status.value_counts().sort_index().rename("n")))
check("Row-level salary values identical",
      np.allclose(q("SELECT salary_mid FROM fact_posting ORDER BY posting_id").salary_mid.astype(float),
                  posts.salary_mid_clean.astype(float), equal_nan=True))

# Phase 2 reported totals
check("Phase 2 totals reproduced (core 1,862; broad 3,512; distinct 106,138)",
      q("SELECT SUM(is_ai_core) c, SUM(is_ai_broad) b FROM fact_posting").values.tolist()[0] == [1862, 3512]
      and q("SELECT COUNT(*) n FROM v_posting_distinct").n[0] == 106138)

# ---------------------------------------------------------------- double counting
check("Join posting x skill reproduces skills_count for every posting",
      q("""SELECT COUNT(*) n FROM fact_posting p
           LEFT JOIN (SELECT posting_id, COUNT(*) k FROM bridge_posting_skill GROUP BY posting_id) b USING(posting_id)
           WHERE COALESCE(b.k, 0) <> p.skills_count""").n[0] == 0)
check("No skill counted twice for one posting (bridge PK unique)",
      q("SELECT COUNT(*) n FROM (SELECT posting_id, skill_id FROM bridge_posting_skill GROUP BY 1,2 HAVING COUNT(*)>1)").n[0] == 0)
check("Skill counts never exceed segment size",
      q("""SELECT COUNT(*) n FROM v_skill_demand WHERE pct_of_segment > 100""").n[0] == 0)

# ---------------------------------------------------------------- views vs pandas
py = posts.groupby("ai_category").agg(postings_all_rows=("posting_id", "size"),
                                      postings=("is_possible_duplicate", lambda s: (~s).sum())).reset_index()
frames_equal("v_job_demand = Python", q("SELECT * FROM v_job_demand"), py, ["ai_category"],
             ["postings_all_rows", "postings"])

py = dist.assign(country_iso3=dist.country_iso3.fillna("NULL")).groupby("country_iso3").agg(
    postings=("posting_id", "size"), core_ai_postings=("is_ai_core", "sum"),
    broad_ai_postings=("is_ai_broad", "sum")).reset_index()
s = q("SELECT * FROM v_geography").assign(country_iso3=lambda d: d.country_iso3.fillna("NULL"))
frames_equal("v_geography = Python", s, py, ["country_iso3"], ["postings", "core_ai_postings", "broad_ai_postings"])

py = dist[dist.is_ai_broad].groupby("company_name").agg(
    postings=("posting_id", "size"), core_ai_postings=("is_ai_core", "sum"), broad_ai_postings=("is_ai_broad", "sum"))
py = dist[dist.company_name.isin(py.index)].groupby("company_name").agg(
    postings=("posting_id", "size"), core_ai_postings=("is_ai_core", "sum"),
    broad_ai_postings=("is_ai_broad", "sum")).reset_index()
frames_equal("v_company_ai_demand = Python", q("SELECT * FROM v_company_ai_demand"), py, ["company_name"],
             ["postings", "core_ai_postings", "broad_ai_postings"])

sk = seg[["posting_id", "segment", "skills_count"]].merge(skills[["posting_id", "skill_key"]], on="posting_id")
py = sk.groupby(["segment", "skill_key"]).size().rename("postings").reset_index()
size = seg[seg.skills_count > 0].groupby("segment").size().rename("seg_n")
py = py.join(size, on="segment")
py["pct_of_segment"] = (100 * py.postings / py.seg_n).round(2)
s = q("SELECT v.segment, d.skill_key, v.postings, v.pct_of_segment FROM v_skill_demand v JOIN dim_skill d USING(skill_id)")
frames_equal("v_skill_demand = Python (every segment x skill)", s, py, ["segment", "skill_key"],
             ["postings", "pct_of_segment"])

sal = seg[seg.salary_status.isin(["valid_usd_annual", "valid_usd_hourly"]) & seg.salary_mid_clean.notna()]
sal = sal.assign(job_level=sal.job_level_clean.fillna("Unknown"))
sal = pd.concat([sal, sal.assign(job_level="All levels")])
g = sal.groupby(["segment", "salary_period_clean", "job_level"]).salary_mid_clean
py = pd.DataFrame({
    "postings_with_range": g.size(), "mean_mid": g.mean().round(2),
    "median_mid": g.median().round(2),
}).reset_index().rename(columns={"salary_period_clean": "salary_period"})
nr = lambda x, p: np.quantile(x, p, method="inverted_cdf")  # noqa: E731  nearest rank = ceil(p*n)
py["p25_mid"] = g.apply(lambda x: nr(x, 0.25)).values
py["p75_mid"] = g.apply(lambda x: nr(x, 0.75)).values
frames_equal("v_salary_summary = Python (n, mean, p25, median, p75)", q("SELECT * FROM v_salary_summary"), py,
             ["segment", "salary_period", "job_level"],
             ["postings_with_range", "mean_mid", "p25_mid", "median_mid", "p75_mid"])
check("Annual and hourly salaries never in the same summary row",
      q("SELECT COUNT(DISTINCT salary_period) n FROM v_salary_summary").n[0] == 2
      and q("SELECT COUNT(*) n FROM v_salary_postings WHERE salary_period NOT IN ('year','hour')").n[0] == 0)

exp = pd.concat([
    seg.assign(dimension="Job level", value=seg.job_level_clean.fillna("Unknown")),
    seg.assign(dimension="Years of experience", value=seg.years_experience_band.fillna("Unknown")),
]).groupby(["segment", "dimension", "value"]).size().rename("postings").reset_index()
frames_equal("v_experience_mix = Python", q("SELECT * FROM v_experience_mix"), exp,
             ["segment", "dimension", "value"], ["postings"])

rw = seg.assign(work_model=seg.work_model_clean.fillna("Unknown")).groupby(["segment", "work_model"]).size()
rw = rw.rename("postings").reset_index()
known = rw[rw.work_model != "Unknown"].groupby("segment").postings.transform("sum")
rw["pct_of_known"] = np.where(rw.work_model == "Unknown", np.nan, (100 * rw.postings / known).round(2))
frames_equal("v_remote_work = Python (counts and % of known)", q("SELECT * FROM v_remote_work"), rw,
             ["segment", "work_model"], ["postings", "pct_of_known"])
con.close()

# ---------------------------------------------------------------- OWID (private DB)
oc = sqlite3.connect(PROC / "owid_private.sqlite")
ow_sql = pd.read_sql_query("SELECT * FROM owid_ai_job_share", oc)
ow_csv = pd.read_csv(PROC / "owid/ai_job_postings_share_clean.csv")
frames_equal("OWID table = cleaned CSV (published values unchanged)", ow_sql, ow_csv, ["country_iso3", "year"],
             ["ai_job_share_pct", "yoy_change_pp"], tol=1e-9)
trend = pd.concat([
    ow_csv[ow_csv.in_panel_2014].assign(panel="Panel 2014 (8 countries)"),
    ow_csv[ow_csv.in_panel_2018 & (ow_csv.year >= 2018)].assign(panel="Panel 2018 (18 countries)"),
    ow_csv[ow_csv.year >= 2020].assign(panel="Panel 2020 (22 countries)"),
]).groupby(["panel", "year"]).agg(countries=("country_iso3", "size"), avg_share_pct=("ai_job_share_pct", "mean"))
frames_equal("v_owid_panel_trend = Python", pd.read_sql_query("SELECT * FROM v_owid_panel_trend", oc),
             trend.reset_index().round(4), ["panel", "year"], ["countries", "avg_share_pct"], tol=1e-4)
check("Panel trend has a fixed country count per panel",
      trend.groupby("panel").countries.nunique().eq(1).all())
oc.close()
check("Databases are separate files (no OWID table in NextGig DB)",
      "owid_ai_job_share" not in pd.read_sql_query(
          "SELECT name FROM sqlite_master", sqlite3.connect(PROC / "nextgig.sqlite")).name.tolist())

out = pd.DataFrame(results)
out.to_csv(ROOT / "reports/validation/sql_validation_results.csv", index=False, encoding="utf-8")
n_fail = int((out.status == "FAIL").sum())
print(f"\n{len(out) - n_fail} passed, {n_fail} failed")
sys.exit(1 if n_fail else 0)
