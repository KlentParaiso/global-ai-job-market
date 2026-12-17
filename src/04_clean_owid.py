"""
Phase 2 - Step 2: Standardise the OWID country-year table (kept fully separate from NextGig).

Input  (read-only): data/raw/owid/share-artificial-intelligence-job-postings.csv
Output: data/processed/owid/ai_job_postings_share_clean.csv
        reports/cleaning/owid_cleaning_log.csv

The published values are NOT changed. This script only renames columns, checks types and
keys, and adds helper columns (panel membership, year-on-year change, jump flags).

Licence note: the origin licence is CC BY-ND 4.0 (per OWID metadata). This processed file is an
adaptation for private analysis only. It is git-ignored and must not be published or shared.
Run from the project root:
    python src/04_clean_owid.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pycountry

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
RAW_FILE = ROOT / "data/raw/owid/share-artificial-intelligence-job-postings.csv"
OUT_DIR = ROOT / "data/processed/owid"
LOG_DIR = ROOT / "reports/cleaning"
OUT_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)
VALUE_COL = "Share of artificial intelligence jobs among all job postings"

log = []


def record(rule, rows, note=""):
    log.append({"dataset": "owid", "area": "owid", "rule": rule, "rows_affected": int(rows), "note": note})
    print(f"  {rule}: {int(rows):,}")


raw = pd.read_csv(RAW_FILE)
record("raw rows read", len(raw))
assert list(raw.columns) == ["Entity", "Code", "Year", VALUE_COL], "unexpected columns"

df = raw.rename(columns={"Entity": "country_name", "Code": "country_iso3", "Year": "year",
                         VALUE_COL: "ai_job_share_pct"})
df["year"] = df["year"].astype(int)
df["ai_job_share_pct"] = df["ai_job_share_pct"].astype(float)

# Key and value checks (stop if anything is wrong - nothing is silently fixed)
assert df[["country_name", "country_iso3", "year", "ai_job_share_pct"]].notna().all().all(), "missing values"
assert not df.duplicated(["country_iso3", "year"]).any(), "duplicate country-year"
assert df.ai_job_share_pct.between(0, 100).all(), "share outside 0-100%"
bad_codes = [c for c in df.country_iso3.unique() if pycountry.countries.get(alpha_3=c) is None]
assert not bad_codes, f"invalid ISO-3 codes: {bad_codes}"
record("missing values / duplicate country-years / invalid codes", 0, "all checks passed")
# 'Hong Kong' is a territory, not a sovereign country - noted for labels
record("entities that are territories, not countries (Hong Kong)", (df.country_iso3 == "HKG").sum(),
       "label as 'country or territory'")

df = df.sort_values(["country_iso3", "year"]).reset_index(drop=True)
first = df.groupby("country_iso3")["year"].transform("min")
df["first_year_in_data"] = first
df["panel_group"] = first.map({2014: "From 2014 (8 countries)", 2018: "From 2018 (10 countries)",
                               2020: "From 2020 (4 countries)"})
# Fixed country sets, so averages over time are not distorted by countries joining later
df["in_panel_2014"] = first == 2014
df["in_panel_2018"] = first <= 2018
df["in_panel_2020"] = True  # every country has data for every year 2020-2025
prev = df.groupby("country_iso3")["ai_job_share_pct"].shift(1)
df["yoy_change_pp"] = (df.ai_job_share_pct - prev).round(6)        # percentage points
df["yoy_ratio"] = (df.ai_job_share_pct / prev).round(6)
df["jump_flag"] = df.yoy_ratio >= 2  # doubled or more in one year - may reflect taxonomy updates
df["is_latest_year"] = df.year == df.year.max()
df["source_note"] = "Lightcast via AI Index Report (2026) – with minor processing by Our World in Data"
df["licence_note"] = "Origin licence CC BY-ND 4.0 - private analysis only, do not share this file"
record("year-on-year jumps of 2x or more (flagged, not changed)", df.jump_flag.sum())
record("clean rows written", len(df))

assert len(df) == len(raw)
df.to_csv(OUT_DIR / "ai_job_postings_share_clean.csv", index=False, encoding="utf-8")
pd.DataFrame(log).to_csv(LOG_DIR / "owid_cleaning_log.csv", index=False, encoding="utf-8")
print(f"Saved {len(df)} rows to {(OUT_DIR / 'ai_job_postings_share_clean.csv').relative_to(ROOT)}")
