"""
Phase 5 - Export the Power BI model tables from the NextGig SQLite database.

Reuses the star schema (07_build_database.py) and the role-family rule (sql/eda_queries.sql).
Adds one field from the raw file: remote_eligibility_regions, grouped into an eligibility label,
so the dashboard can show that "worldwide eligibility" is not the same as remote work.
OWID is not exported.

Output: data/processed/powerbi/*.csv (git-ignored; loaded by dashboard/AIJobMarket.SemanticModel)
    python src/10_export_powerbi.py
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/processed/powerbi"
OUT.mkdir(parents=True, exist_ok=True)

sql = (ROOT / "sql/eda_queries.sql").read_text(encoding="utf-8")
blocks = re.split(r"^-- name: (\w+)\s*$", sql, flags=re.M)[1:]
role_sql = dict(zip(blocks[::2], blocks[1::2]))["create_role_family"]

con = sqlite3.connect(f"file:{ROOT / 'data/processed/nextgig.sqlite'}?mode=ro", uri=True)
con.executescript(role_sql)
q = lambda s: pd.read_sql_query(s, con)  # noqa: E731

LEVELS = ["Intern", "Entry", "Mid", "Senior", "Lead/Staff/Principal", "Manager/Director", "Executive", "Unknown"]
BANDS = ["0-1 years", "2-4 years", "5-9 years", "10+ years", "Unknown"]
WORK = ["On-site", "Hybrid", "Remote", "Unknown"]
AI = ["Core AI", "Broad AI only", "Not AI"]
ELIG = ["Worldwide (WW)", "One country or region", "Not stated"]

posts = q("""
    SELECT p.posting_id, p.company_id, COALESCE(p.country_iso3, 'UNK') AS country_iso3, r.role_family,
           p.ai_category, p.is_ai_core, p.is_ai_broad, p.is_possible_duplicate,
           COALESCE(p.work_model, 'Unknown') AS work_model,
           COALESCE(p.job_level, 'Unknown') AS job_level,
           COALESCE(p.years_experience_band, 'Unknown') AS years_band,
           p.salary_status, p.salary_mid, p.salary_period_corrected, p.skills_count
    FROM fact_posting p JOIN v_role_family r USING (posting_id)
    ORDER BY p.posting_id
""")
assert (posts.posting_id.values == range(len(posts))).all()

# Raw eligibility field (posting_id = raw row position). Any code other than WW names one place.
raw = pd.read_parquet(ROOT / "data/raw/nextgig/nextgig_jobs_2026-06.parquet", columns=["remote_eligibility_regions"])
elig = raw.remote_eligibility_regions.str.strip().replace("", None)
posts["eligibility_scope"] = elig.map(lambda v: "Not stated" if v is None or pd.isna(v)
                                      else ("Worldwide (WW)" if v.upper() == "WW" else "One country or region"))

for col, order in [("job_level", LEVELS), ("years_band", BANDS), ("work_model", WORK),
                   ("ai_category", AI), ("eligibility_scope", ELIG)]:
    assert set(posts[col]) <= set(order), (col, set(posts[col]) - set(order))
    posts[f"{col}_sort"] = posts[col].map({v: i for i, v in enumerate(order)})
posts.to_csv(OUT / "postings.csv", index=False, encoding="utf-8")

q("SELECT company_id, company_name FROM dim_company").to_csv(OUT / "companies.csv", index=False, encoding="utf-8")
countries = pd.concat([q("SELECT country_iso3, country_name FROM dim_country"),
                       pd.DataFrame({"country_iso3": ["UNK"], "country_name": ["Unknown country"]})])
countries.to_csv(OUT / "countries.csv", index=False, encoding="utf-8")

skills = q("""
    SELECT s.skill_id, s.skill_name, COALESCE(s.skill_ai_type, 'Not an AI skill') AS skill_ai_type,
           SUM(p.is_ai_core) AS core_ai_postings
    FROM dim_skill s
    JOIN bridge_posting_skill b USING (skill_id)
    JOIN v_posting_distinct p USING (posting_id)
    GROUP BY s.skill_id
""")
skills.to_csv(OUT / "skills.csv", index=False, encoding="utf-8")
# Skills offered in the "skill combinations" picker: listed in >= 15 distinct core AI postings
anchor = skills[skills.core_ai_postings >= 15][["skill_id", "skill_name"]].rename(
    columns={"skill_id": "anchor_skill_id", "skill_name": "anchor_skill"})
anchor.to_csv(OUT / "anchor_skills.csv", index=False, encoding="utf-8")
q("SELECT posting_id, skill_id FROM bridge_posting_skill").to_csv(OUT / "posting_skill.csv", index=False, encoding="utf-8")
con.close()

# Skills table must cover every bridge row (skills only listed by flagged duplicates would be missing)
bridge_ids = set(pd.read_csv(OUT / "posting_skill.csv").skill_id)
missing = bridge_ids - set(skills.skill_id)
if missing:
    extra = pd.read_sql_query("SELECT skill_id, skill_name, COALESCE(skill_ai_type,'Not an AI skill') skill_ai_type, "
                              "0 AS core_ai_postings FROM dim_skill", sqlite3.connect(ROOT / "data/processed/nextgig.sqlite"))
    skills = pd.concat([skills, extra[extra.skill_id.isin(missing)]])
    skills.to_csv(OUT / "skills.csv", index=False, encoding="utf-8")

for f in sorted(OUT.glob("*.csv")):
    print(f"{f.name}: {len(pd.read_csv(f, keep_default_na=False)):,} rows")
