"""
Phase 1 - Step 2: Profile the two raw datasets (read-only).

This script never edits the raw files. It writes summary tables to reports/profiling/
so every number in reports/phase1_profiling_report.md can be reproduced.

Run from the project root:
    python src/02_profile_data.py

The two datasets are profiled separately and never joined:
  * NextGig = individual job postings, one June 2026 snapshot
  * OWID    = country-year statistics (share of postings needing an AI skill), 2014-2025
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pycountry

sys.stdout.reconfigure(encoding="utf-8")  # Windows console cannot print some characters

ROOT = Path(__file__).resolve().parents[1]
NEXTGIG_FILE = ROOT / "data/raw/nextgig/nextgig_jobs_2026-06.parquet"
OWID_FILE = ROOT / "data/raw/owid/share-artificial-intelligence-job-postings.csv"
OUT = ROOT / "reports/profiling"
OUT.mkdir(parents=True, exist_ok=True)

SNAPSHOT_DATE = pd.Timestamp("2026-06-06")  # Hugging Face repo last modified 2026-06-06

metrics: dict = {}


# =============================================================================
# Helpers
# =============================================================================
def parse_list(value) -> list[str] | None:
    """List columns are stored as JSON strings like '["Python", "SQL"]'.
    Returns a list, or None when the value is missing or not valid JSON."""
    if not isinstance(value, str):
        return None
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return None
    return [str(x).strip() for x in parsed] if isinstance(parsed, list) else None


def column_profile(df: pd.DataFrame) -> pd.DataFrame:
    """One row per column: type, how many values are filled, how many are distinct."""
    rows = []
    for col in df.columns:
        s = df[col]
        non_null = int(s.notna().sum())
        example = s.dropna().iloc[0] if non_null else None
        rows.append(
            {
                "column": col,
                "dtype": str(s.dtype),
                "non_null": non_null,
                "null": int(s.isna().sum()),
                "null_pct": round(100 * s.isna().mean(), 1),
                "distinct": int(s.nunique(dropna=True)),
                "example": str(example)[:120] if example is not None else "",
            }
        )
    return pd.DataFrame(rows)


# Country names in NextGig come in many spellings ("USA", "US", "United States" ...).
# For profiling we map them to ISO-3 codes with pycountry plus a few manual aliases.
MANUAL_COUNTRY = {
    "usa": "USA", "us": "USA", "united states": "USA", "united states of america": "USA",
    "uk": "GBR", "gb": "GBR", "united kingdom": "GBR", "england": "GBR", "scotland": "GBR",
    "wales": "GBR", "northern ireland": "GBR", "great britain": "GBR",
    "uae": "ARE", "south korea": "KOR", "korea": "KOR", "russia": "RUS", "vietnam": "VNM",
    "turkey": "TUR", "turkiye": "TUR", "czech republic": "CZE", "hong kong": "HKG",
    "taiwan": "TWN", "deutschland": "DEU", "méxico": "MEX", "españa": "ESP",
    "brasil": "BRA", "the netherlands": "NLD", "holland": "NLD",
}


# US state codes sometimes appear in the country field. Most are not real ISO country
# codes in practice, but VA/PA/GA ... would wrongly map to Vatican/Panama/Gabon.
# CA, IN, DE and CO are excluded because in this file they are mostly Canada, India,
# Germany and Colombia (checked against location_resolved). Approximate - Phase 2 should
# resolve location properly from location_resolved.
US_STATES = set(
    "AL AK AZ AR CT FL GA HI ID IL IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC "
    "ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()
)
MANUAL_COUNTRY.update({
    "unitedstates": "USA", "continental united states": "USA", "florida": "USA",
    "nederland": "NLD", "republic of korea": "KOR",
})


def to_iso3(name) -> str | None:
    if not isinstance(name, str) or not name.strip():
        return None
    name = re.sub(r"\s+", " ", name).strip()  # also turns non-breaking spaces into spaces
    key = name.lower()
    if key in MANUAL_COUNTRY:
        return MANUAL_COUNTRY[key]
    if name.upper() in US_STATES and len(name) == 2:
        return "USA"
    try:
        if len(key) == 2:
            c = pycountry.countries.get(alpha_2=key.upper())
        elif len(key) == 3:
            c = pycountry.countries.get(alpha_3=key.upper())
        else:
            c = pycountry.countries.lookup(name.strip())
        return c.alpha_3 if c else None
    except LookupError:
        return None


# -----------------------------------------------------------------------------
# AI-related posting rules (transparent keyword rules, NOT a trained model)
# -----------------------------------------------------------------------------
# 1) Skills for building AI systems (technical AI/ML skills)
AI_BUILD = re.compile(
    r"machine[ -]?learning|deep[ -]?learning|\bml\b|ml ?ops|\bai/ml\b|artificial intelligence"
    r"|generative ai|\bgen ?ai\b|\bllms?\b|large language model|\bnlp\b|natural language processing"
    r"|computer vision|neural net|pytorch|tensorflow|keras|scikit|hugging ?face|langchain|llamaindex"
    r"|\brag\b|retrieval[- ]augmented|prompt engineering|reinforcement learning|vector database"
    r"|\bembeddings?\b|ai agents?|agentic|openai|vertex ai|sagemaker|azure ai|speech recognition"
    r"|core ml|model training|fine[- ]tuning",
    re.I,
)
# 2) Skills for *using* AI tools at work (not building AI)
AI_USE = re.compile(
    r"\bai\b.*(tools?|tooling|assisted|fluency|literacy|scribe|adoption|enablement|utili[sz]ation)"
    r"|chatgpt|copilot|\bai\b[- ]assisted",
    re.I,
)
# 3) Any other skill that names AI (strategy, governance, security, integration ...)
AI_ANY = re.compile(r"\bai\b|artificial intelligence|\bgenai\b", re.I)

# Job titles that describe an AI/ML role
AI_TITLE = re.compile(
    r"\bai\b|artificial intelligence|machine learning|\bml\b|deep learning|\bllm|\bgenerative\b"
    r"|\bgen ?ai\b|\bnlp\b|natural language|computer vision|ml ?ops|prompt engineer|\bai/ml\b",
    re.I,
)
# AI-adjacent titles (data science) are counted separately, not as AI roles
DS_TITLE = re.compile(r"data scien(?:ce|tist)|applied scientist", re.I)
# Free-text mention anywhere (upper bound; company blurbs like "AI-powered" inflate this)
AI_TEXT = re.compile(
    r"\bai\b|artificial intelligence|machine learning|\bllms?\b|\bgenerative ai\b|\bgenai\b", re.I
)


def classify_skill(skill: str) -> str | None:
    if AI_BUILD.search(skill):
        return "build"
    if AI_USE.search(skill):
        return "use"
    if AI_ANY.search(skill):
        return "other_ai"
    return None


# =============================================================================
# NEXTGIG job postings
# =============================================================================
jobs = pd.read_parquet(NEXTGIG_FILE)
n = len(jobs)
metrics["nextgig"] = {"rows": n, "columns": jobs.shape[1]}
column_profile(jobs).to_csv(OUT / "nextgig_column_profile.csv", index=False)

# --- Duplicates (there is no posting ID column) -------------------------------
dup_keys = ["title", "company_name", "location_resolved"]
metrics["nextgig"]["duplicates"] = {
    "exact_duplicate_rows": int(jobs.duplicated().sum()),
    "same_title_company_location_extra_rows": int(jobs.duplicated(dup_keys).sum()),
    "rows_in_title_company_location_groups": int(jobs.duplicated(dup_keys, keep=False).sum()),
    "duplicate_job_description": int(jobs.duplicated("job_description").sum()),
}
metrics["nextgig"]["companies"] = int(jobs.company_name.nunique())
metrics["nextgig"]["ats_platforms"] = int(jobs.ats_name.nunique())
metrics["nextgig"]["ats_missing"] = int(jobs.ats_name.isna().sum())
jobs.ats_name.value_counts(dropna=False).rename_axis("ats_name").reset_index().to_csv(
    OUT / "nextgig_ats_counts.csv", index=False
)
jobs.company_name.value_counts().head(25).rename_axis("company_name").reset_index().to_csv(
    OUT / "nextgig_top_companies.csv", index=False
)

# --- Geography -----------------------------------------------------------------
jobs["country_iso3"] = jobs.country.map(to_iso3)
geo = {
    "country_raw_distinct": int(jobs.country.nunique()),
    "country_missing": int(jobs.country.isna().sum()),
    "country_unmapped_nonmissing": int((jobs.country.notna() & jobs.country_iso3.isna()).sum()),
    "country_iso3_distinct": int(jobs.country_iso3.nunique()),
    "lat_lon_present": int(jobs.latitude.notna().sum()),
}
iso_counts = jobs.country_iso3.value_counts(dropna=False)
geo["usa_share_pct"] = round(100 * iso_counts.get("USA", 0) / n, 1)
geo["top10_iso3"] = {str(k): int(v) for k, v in iso_counts.head(10).items()}
geo["countries_with_100plus"] = int((iso_counts.drop(labels=[None], errors="ignore") >= 100).sum())
metrics["nextgig"]["geography"] = geo
iso_counts.rename_axis("country_iso3").reset_index(name="postings").to_csv(
    OUT / "nextgig_country_counts.csv", index=False
)
jobs.loc[jobs.country.notna() & jobs.country_iso3.isna(), "country"].value_counts().head(40).to_csv(
    OUT / "nextgig_country_unmapped_top.csv"
)

# --- Dates -----------------------------------------------------------------------
# Two formats are used: MM/DD/YYYY (most rows) and YYYY-MM-DD. Anything else is unparsed.
posted = pd.to_datetime(jobs.date_posted, format="%m/%d/%Y", errors="coerce").fillna(
    pd.to_datetime(jobs.date_posted, format="%Y-%m-%d", errors="coerce")
)
metrics["nextgig"]["dates"] = {
    "date_posted_present": int(jobs.date_posted.notna().sum()),
    "date_posted_parsed": int(posted.notna().sum()),
    "date_posted_placeholder_text_MM/DD/YYYY": int((jobs.date_posted == "MM/DD/YYYY").sum()),
    "date_posted_unparseable_other": int(
        (jobs.date_posted.notna() & posted.isna() & (jobs.date_posted != "MM/DD/YYYY")).sum()
    ),
    "date_posted_min": str(posted.min().date()) if posted.notna().any() else None,
    "date_posted_max": str(posted.max().date()) if posted.notna().any() else None,
    "posted_after_snapshot": int((posted > SNAPSHOT_DATE).sum()),
    "posted_before_2025": int((posted < "2025-01-01").sum()),
    "posted_2026_05_15_to_snapshot": int(posted.between("2026-05-15", SNAPSHOT_DATE).sum()),
    "closing_date_present": int(jobs.closing_date.notna().sum()),
}
posted.dt.to_period("M").value_counts().sort_index().rename_axis("month").reset_index(
    name="postings"
).to_csv(OUT / "nextgig_date_posted_by_month.csv", index=False)

# --- Work model, experience, employment type --------------------------------------
wm = jobs.work_model.str.replace("‑", "-").str.lower().str.replace("_", "-")
wm = wm.replace({"onsite": "on-site"})
wm = wm.where(wm.isin(["on-site", "hybrid", "remote"]))
metrics["nextgig"]["work_model"] = {k: int(v) for k, v in wm.value_counts().items()}
metrics["nextgig"]["work_model"]["missing_or_invalid"] = int(wm.isna().sum())
metrics["nextgig"]["remote_eligibility_regions_filled_for_onsite"] = int(
    (jobs.remote_eligibility_regions.notna() & (wm == "on-site")).sum()
)
metrics["nextgig"]["experience"] = {
    "experience_level_present": int(jobs.experience_level.notna().sum()),
    "experience_level_distinct": int(jobs.experience_level.nunique()),
    "job_level_normalized_present": int(jobs.job_level_normalized.notna().sum()),
    "job_level_normalized_counts": {
        k: int(v) for k, v in jobs.job_level_normalized.value_counts().items()
    },
    "years_experience_numeric_present": int(jobs.years_experience_numeric.notna().sum()),
    "min_quals_mention_years": int(
        jobs.minimum_qualifications.fillna("").str.contains(r"\d+\s*\+?\s*(?:years|yrs)", case=False).sum()
    ),
    "education_level_present": int(jobs.education_level.notna().sum()),
    "education_level_distinct": int(jobs.education_level.nunique()),
}
metrics["nextgig"]["employment_type_distinct"] = int(jobs.employment_type.nunique())

# --- Salary ---------------------------------------------------------------------
unit_raw = jobs.salary_rate_unit.str.lower().str.strip()
UNIT_MAP = {
    "hour": "hour", "hourly": "hour", "hr": "hour", "year": "year", "yearly": "year",
    "annual": "year", "annually": "year", "per annum": "year", "annum": "year", "yr": "year",
    "p.a.": "year", "month": "month", "monthly": "month", "week": "week", "weekly": "week",
    "day": "day", "daily": "day",
}
unit = unit_raw.map(UNIT_MAP)
unit = unit.where(unit.notna() | unit_raw.isna(), "other")
has_sal = jobs.salary_min.notna() | jobs.salary_max.notna()
usd_year = (unit == "year") & (jobs.salary_currency == "USD")
usd_hour = (unit == "hour") & (jobs.salary_currency == "USD")
sal = {
    "salary_min_present": int(jobs.salary_min.notna().sum()),
    "salary_max_present": int(jobs.salary_max.notna().sum()),
    "salary_any_present": int(has_sal.sum()),
    "salary_both_present": int((jobs.salary_min.notna() & jobs.salary_max.notna()).sum()),
    "salary_present_no_currency": int((has_sal & jobs.salary_currency.isna()).sum()),
    "salary_present_no_unit": int((has_sal & unit_raw.isna()).sum()),
    "salary_min_gt_max": int((jobs.salary_min > jobs.salary_max).sum()),
    "salary_zero_or_negative": int(((jobs.salary_min <= 0) | (jobs.salary_max <= 0)).sum()),
    "salary_min_eq_max": int((jobs.salary_min == jobs.salary_max).sum()),
    "currency_distinct": int(jobs.salary_currency.nunique()),
    "currency_counts_top": {k: int(v) for k, v in jobs.salary_currency.value_counts().head(8).items()},
    "rate_unit_raw_distinct": int(jobs.salary_rate_unit.nunique()),
    "rate_unit_grouped": {str(k): int(v) for k, v in unit.value_counts(dropna=False).items()},
    "usd_year_rows": int(usd_year.sum()),
    "usd_year_max_below_15000": int((usd_year & (jobs.salary_max < 15_000)).sum()),
    "usd_year_max_above_1m": int((usd_year & (jobs.salary_max > 1_000_000)).sum()),
    "usd_hour_rows": int(usd_hour.sum()),
    "usd_hour_max_above_500": int((usd_hour & (jobs.salary_max > 500)).sum()),
    "usd_hour_min_below_7_25": int((usd_hour & (jobs.salary_min < 7.25)).sum()),
    "salary_type_distinct": int(jobs.salary_type.nunique()),
    "pay_frequency_distinct": int(jobs.pay_frequency.nunique()),
}
for label, mask in [("usd_year", usd_year), ("usd_hour", usd_hour)]:
    mid = jobs.loc[mask, ["salary_min", "salary_max"]].mean(axis=1)
    sal[f"{label}_midpoint_quantiles"] = {
        str(q): round(float(mid.quantile(q)), 2) for q in [0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99]
    }
metrics["nextgig"]["salary"] = sal
(
    pd.DataFrame({"currency": jobs.salary_currency, "unit": unit, "has_salary": has_sal})
    .query("has_salary")
    .groupby(["currency", "unit"], dropna=False)
    .size()
    .sort_values(ascending=False)
    .rename("postings")
    .reset_index()
    .to_csv(OUT / "nextgig_salary_currency_unit.csv", index=False)
)

# --- Skills ---------------------------------------------------------------------
skills_lists = jobs.skills_required.map(parse_list)
raw_counter: Counter = Counter()
for lst in skills_lists.dropna():
    raw_counter.update(lst)
lower_counter: Counter = Counter()
for k, v in raw_counter.items():
    lower_counter[k.lower()] += v
metrics["nextgig"]["skills"] = {
    "skills_required_present": int(jobs.skills_required.notna().sum()),
    "skills_json_parse_failures": int((jobs.skills_required.notna() & skills_lists.isna()).sum()),
    "postings_with_skills": int(skills_lists.dropna().map(len).gt(0).sum()),
    "skills_per_posting_median": float(skills_lists.dropna().map(len).median()),
    "distinct_skill_strings_raw": len(raw_counter),
    "distinct_skill_strings_lowercase": len(lower_counter),
}
pd.DataFrame(lower_counter.most_common(100), columns=["skill_lowercase", "mentions"]).to_csv(
    OUT / "nextgig_top_skills.csv", index=False
)

# --- AI-related postings ----------------------------------------------------------
def skill_flags(lst):
    if not lst:
        return pd.Series({"ai_build_skill": False, "ai_use_skill": False, "ai_other_skill": False})
    kinds = {classify_skill(s) for s in lst}
    return pd.Series(
        {"ai_build_skill": "build" in kinds, "ai_use_skill": "use" in kinds, "ai_other_skill": "other_ai" in kinds}
    )


flags = skills_lists.map(lambda x: x or []).apply(skill_flags)
jobs = pd.concat([jobs, flags], axis=1)
jobs["ai_title"] = jobs.title.str.contains(AI_TITLE, na=False)
jobs["ds_title"] = jobs.title.str.contains(DS_TITLE, na=False) & ~jobs.ai_title
jobs["ai_any_skill"] = jobs.ai_build_skill | jobs.ai_use_skill | jobs.ai_other_skill
jobs["ai_text_mention"] = (
    jobs.title.fillna("") + " " + jobs.skills_required.fillna("") + " " + jobs.job_description.fillna("")
).str.contains(AI_TEXT)

tiers = {
    "A_ai_title": jobs.ai_title,
    "B_ai_build_skill": jobs.ai_build_skill,
    "C_ai_title_or_build_skill": jobs.ai_title | jobs.ai_build_skill,
    "D_any_ai_skill_incl_tool_use": jobs.ai_any_skill,
    "E_any_ai_skill_or_title": jobs.ai_any_skill | jobs.ai_title,
    "F_ai_mention_anywhere_upper_bound": jobs.ai_text_mention,
    "adjacent_data_science_title": jobs.ds_title,
    "ai_tool_use_skill_only": jobs.ai_use_skill & ~jobs.ai_build_skill & ~jobs.ai_other_skill,
}
with_skills = skills_lists.dropna().map(len).gt(0).reindex(jobs.index, fill_value=False)
ai_rows = []
for name, mask in tiers.items():
    ai_rows.append(
        {
            "definition": name,
            "postings": int(mask.sum()),
            "pct_of_all_postings": round(100 * mask.mean(), 2),
            "pct_of_postings_with_skills": round(100 * (mask & with_skills).sum() / with_skills.sum(), 2),
        }
    )
ai_summary = pd.DataFrame(ai_rows)
ai_summary.to_csv(OUT / "ai_classification_summary.csv", index=False)
metrics["nextgig"]["ai"] = ai_summary.set_index("definition").to_dict(orient="index")

# Coverage *inside* the core AI set (tier C) - tells us which questions have enough rows
core = jobs[tiers["C_ai_title_or_build_skill"]]
core_unit = unit[core.index]
metrics["nextgig"]["ai_core_coverage"] = {
    "rows": int(len(core)),
    "with_any_salary": int((core.salary_min.notna() | core.salary_max.notna()).sum()),
    "with_usd_yearly_salary": int(((core_unit == "year") & (core.salary_currency == "USD")).sum()),
    "with_work_model": int(wm[core.index].notna().sum()),
    "remote": int((wm[core.index] == "remote").sum()),
    "with_job_level": int(core.job_level_normalized.notna().sum()),
    "with_country": int(core.country_iso3.notna().sum()),
    "countries_with_30plus": int((core.country_iso3.value_counts() >= 30).sum()),
    "top_countries": {k: int(v) for k, v in core.country_iso3.value_counts().head(10).items()},
    "same_title_company_location_extra_rows": int(core.duplicated(dup_keys).sum()),
}
core.country_iso3.value_counts(dropna=False).rename_axis("country_iso3").reset_index(
    name="ai_core_postings"
).to_csv(OUT / "ai_core_by_country.csv", index=False)

ai_skill_counter: Counter = Counter()
for lst in skills_lists.dropna():
    for s in lst:
        k = classify_skill(s)
        if k:
            ai_skill_counter[(s.lower(), k)] += 1
pd.DataFrame(
    [(s, k, v) for (s, k), v in ai_skill_counter.most_common(150)],
    columns=["skill_lowercase", "ai_skill_type", "mentions"],
).to_csv(OUT / "ai_skills_top.csv", index=False)

# Sample of matched titles for manual review of false positives
jobs.loc[jobs.ai_title, ["title", "company_name", "country_iso3"]].sample(
    min(60, int(jobs.ai_title.sum())), random_state=42
).to_csv(OUT / "ai_title_sample_for_review.csv", index=False)

# =============================================================================
# OWID country-year statistics
# =============================================================================
owid = pd.read_csv(OWID_FILE)
value_col = "Share of artificial intelligence jobs among all job postings"
column_profile(owid).to_csv(OUT / "owid_column_profile.csv", index=False)
cov = (
    owid.groupby(["Entity", "Code"])
    .agg(first_year=("Year", "min"), last_year=("Year", "max"), years=("Year", "nunique"),
         share_first=(value_col, "first"), share_last=(value_col, "last"))
    .reset_index()
)
cov["years_expected"] = cov.last_year - cov.first_year + 1
cov["gaps"] = cov.years_expected - cov.years
# year-on-year change, to flag unusually large jumps (possible method changes)
owid = owid.sort_values(["Entity", "Year"])
owid["yoy_ratio"] = owid.groupby("Entity")[value_col].pct_change() + 1
jumps = owid[owid.yoy_ratio >= 2].copy()
cov.to_csv(OUT / "owid_country_coverage.csv", index=False)
jumps.to_csv(OUT / "owid_large_jumps.csv", index=False)
metrics["owid"] = {
    "rows": int(len(owid)),
    "columns": 4,
    "countries": int(owid.Entity.nunique()),
    "year_min": int(owid.Year.min()),
    "year_max": int(owid.Year.max()),
    "missing_values": int(owid[["Entity", "Code", "Year", value_col]].isna().sum().sum()),
    "duplicate_entity_year": int(owid.duplicated(["Entity", "Year"]).sum()),
    "countries_from_2014": int((cov.first_year == 2014).sum()),
    "countries_from_2018": int((cov.first_year == 2018).sum()),
    "countries_from_2020": int((cov.first_year == 2020).sum()),
    "countries_with_gaps": int((cov.gaps > 0).sum()),
    "value_min": float(owid[value_col].min()),
    "value_max": float(owid[value_col].max()),
    "rows_per_year": {int(k): int(v) for k, v in owid.Year.value_counts().sort_index().items()},
    "yoy_doubling_or_more": [
        f"{r.Entity} {int(r.Year)}: x{r.yoy_ratio:.2f}" for r in jumps.itertuples()
    ],
}

# Side-by-side coverage note only (NOT a join): how many NextGig postings exist for
# each OWID country. Used to judge whether any comparison would be meaningful.
side = cov[["Entity", "Code"]].copy()
side["nextgig_postings_all"] = side.Code.map(iso_counts).fillna(0).astype(int)
side["nextgig_ai_core_postings"] = side.Code.map(core.country_iso3.value_counts()).fillna(0).astype(int)
side.to_csv(OUT / "owid_countries_nextgig_coverage.csv", index=False)
metrics["owid"]["owid_countries_in_nextgig_with_30plus_ai_core"] = int(
    (side.nextgig_ai_core_postings >= 30).sum()
)

(OUT / "profile_metrics.json").write_text(json.dumps(metrics, indent=2, default=str), encoding="utf-8")
print(json.dumps(metrics, indent=2, default=str))
print(f"\nTables written to {OUT.relative_to(ROOT)}")
