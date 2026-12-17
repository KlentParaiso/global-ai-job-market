"""
Phase 3 - Build the SQLite databases from the Phase 2 cleaned files.

Outputs (git-ignored, rebuilt from scratch on every run):
  data/processed/nextgig.sqlite        NextGig star schema + analytical views
  data/processed/owid_private.sqlite   OWID country-year table (private: CC BY-ND origin)

The two databases are deliberately separate files and are never joined.
Run from the project root:
    python src/07_build_database.py
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data/processed"
SQL = ROOT / "sql"
NEXTGIG_DB = PROC / "nextgig.sqlite"
OWID_DB = PROC / "owid_private.sqlite"

# Phase 2 column -> database column (everything else keeps its name)
RENAME = {
    "work_model_clean": "work_model", "employment_type_clean": "employment_type",
    "job_level_clean": "job_level", "education_level_clean": "education_level",
    "date_posted_clean": "date_posted", "closing_date_clean": "closing_date",
    "salary_min_clean": "salary_min", "salary_max_clean": "salary_max", "salary_mid_clean": "salary_mid",
    "salary_currency_clean": "salary_currency", "salary_period_clean": "salary_period",
}


def fresh_db(path: Path, schema_files: list[str]) -> sqlite3.Connection:
    path.unlink(missing_ok=True)
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    for f in schema_files:
        con.executescript((SQL / f).read_text(encoding="utf-8"))
    return con


def table_columns(con: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in con.execute(f"PRAGMA table_info({table})")]


def load(con: sqlite3.Connection, table: str, df: pd.DataFrame) -> None:
    cols = table_columns(con, table)
    df[cols].to_sql(table, con, if_exists="append", index=False, chunksize=20_000)
    print(f"  {table}: {con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:,} rows")


def finish(con: sqlite3.Connection) -> None:
    bad = con.execute("PRAGMA foreign_key_check").fetchall()
    if bad:
        raise SystemExit(f"Foreign key violations: {bad[:5]}")
    con.commit()
    con.execute("ANALYZE")
    con.execute("VACUUM")
    con.close()


# =============================================================================
# NextGig
# =============================================================================
print("Building nextgig.sqlite")
posts = pd.read_parquet(PROC / "nextgig/postings_clean.parquet").rename(columns=RENAME)
skills = pd.read_parquet(PROC / "nextgig/posting_skills.parquet")
con = fresh_db(NEXTGIG_DB, ["nextgig_schema.sql"])

company = pd.DataFrame({"company_name": sorted(posts.company_name.unique())})
company["company_id"] = range(1, len(company) + 1)
load(con, "dim_company", company)

country = posts[["country_iso3", "country_name"]].dropna().drop_duplicates().sort_values("country_iso3")
load(con, "dim_country", country)

skill_dim = (
    skills.groupby("skill_key")
    .agg(skill_name=("skill_name", "first"), skill_ai_type=("skill_ai_type", "first"),
         raw_spellings=("skill_raw", "nunique"), n=("posting_id", "size"))
    .reset_index()
    .sort_values(["n", "skill_key"], ascending=[False, True])
)
skill_dim["skill_id"] = range(1, len(skill_dim) + 1)
load(con, "dim_skill", skill_dim)

fact = posts.merge(company, on="company_name", how="left")
for c in ["date_posted", "closing_date"]:
    fact[c] = fact[c].dt.strftime("%Y-%m-%d")
fact["dup_group_id"] = fact["dup_group_id"].astype("Int64")
bool_cols = fact.select_dtypes(include=["bool", "boolean"]).columns
fact[bool_cols] = fact[bool_cols].astype("Int64")
load(con, "fact_posting", fact)

bridge = skills.merge(skill_dim[["skill_key", "skill_id"]], on="skill_key", how="left")
load(con, "bridge_posting_skill", bridge)

con.executescript((SQL / "nextgig_views.sql").read_text(encoding="utf-8"))
views = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='view' ORDER BY name")]
print(f"  views: {', '.join(views)}")
finish(con)

# =============================================================================
# OWID (private)
# =============================================================================
print("Building owid_private.sqlite")
owid = pd.read_csv(PROC / "owid/ai_job_postings_share_clean.csv")
for c in ["in_panel_2014", "in_panel_2018", "in_panel_2020", "jump_flag"]:
    owid[c] = owid[c].astype(int)
con = fresh_db(OWID_DB, ["owid_schema.sql"])
load(con, "owid_ai_job_share", owid)
finish(con)

for p in (NEXTGIG_DB, OWID_DB):
    print(f"{p.relative_to(ROOT)}: {p.stat().st_size / 1e6:.1f} MB")
