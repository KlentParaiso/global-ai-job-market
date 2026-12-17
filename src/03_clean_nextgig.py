"""
Phase 2 - Step 1: Clean and standardise the NextGig job postings.

Input  (read-only): data/raw/nextgig/nextgig_jobs_2026-06.parquet
Outputs:
  data/processed/nextgig/postings_clean.parquet   one row per raw posting (no rows removed)
  data/processed/nextgig/postings_clean.csv       same rows, without the long text columns
  data/processed/nextgig/posting_skills.parquet   one row per posting x skill
  data/processed/nextgig/posting_skills.csv
  data/processed/nextgig/skill_dictionary.csv     one row per standardised skill
  reports/cleaning/nextgig_cleaning_log.csv       every rule and how many rows it changed

Rules live in src/cleaning_rules.py. Run from the project root:
    python src/03_clean_nextgig.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # import cleaning_rules (works with python -I)
sys.stdout.reconfigure(encoding="utf-8")

import numpy as np
import pandas as pd
import reverse_geocode

import cleaning_rules as R

ROOT = Path(__file__).resolve().parents[1]
RAW_FILE = ROOT / "data/raw/nextgig/nextgig_jobs_2026-06.parquet"
OUT_DIR = ROOT / "data/processed/nextgig"
LOG_DIR = ROOT / "reports/cleaning"
OUT_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

log: list[dict] = []


def record(area: str, rule: str, rows: int, note: str = "") -> None:
    log.append({"dataset": "nextgig", "area": area, "rule": rule, "rows_affected": int(rows), "note": note})
    print(f"  [{area}] {rule}: {int(rows):,}")


raw = pd.read_parquet(RAW_FILE)
n_raw = len(raw)
print(f"Raw rows: {n_raw:,}")
record("rows", "raw rows read", n_raw)

# posting_id = row position in the raw file. Stable because the raw file is pinned to a
# specific Hugging Face revision and never modified. Lets anyone look up the raw row.
df = pd.DataFrame({"posting_id": np.arange(n_raw)})

# -----------------------------------------------------------------------------
# 1. Text fields: Unicode / whitespace normalisation only (no rewording)
# -----------------------------------------------------------------------------
for col in ["title", "normalized_title", "company_name", "ats_name", "city", "location_resolved"]:
    cleaned = raw[col].map(R.norm_text)
    changed = (cleaned.fillna("\0") != raw[col].fillna("\0")).sum()
    df[col] = cleaned
    record("text", f"{col}: Unicode/whitespace normalised", changed)
df["latitude"] = raw["latitude"]
df["longitude"] = raw["longitude"]

# -----------------------------------------------------------------------------
# 2. Country
# -----------------------------------------------------------------------------
has_xy = raw.latitude.notna() & raw.longitude.notna()
coords = list(zip(raw.loc[has_xy, "latitude"], raw.loc[has_xy, "longitude"]))
geo = reverse_geocode.search(coords)  # offline nearest-city lookup (GeoNames)
geo_iso3 = pd.Series(None, index=raw.index, dtype=object)
geo_iso3.loc[has_xy] = [R.iso2_to_iso3(g.get("country_code")) for g in geo]
geo_iso3 = geo_iso3.where(geo_iso3.notna(), None)
df["country_raw"] = raw["country"]
df["country_from_coordinates"] = geo_iso3

# Find bad default geocode points: the same coordinates shared by 5+ postings where at least
# half disagree with the country written in the text (e.g. 182 US postings placed at one point
# in Haiti). Coordinates at these points are not used and are flagged.
text_only = pd.Series(
    [R.resolve_country(c, l, None)[0] for c, l in zip(raw["country"], raw["location_resolved"])],
    index=raw.index,
)
xy_key = raw.latitude.round(5).astype(str) + "," + raw.longitude.round(5).astype(str)
disagree = text_only.notna() & geo_iso3.notna() & (text_only != geo_iso3)
pt = pd.DataFrame({"xy": xy_key, "disagree": disagree, "known": text_only.notna() & geo_iso3.notna()})[has_xy]
pt_stats = pt.groupby("xy").agg(n=("known", "size"), known=("known", "sum"), bad=("disagree", "sum"))
bad_points = set(pt_stats[(pt_stats.n >= 5) & (pt_stats.bad >= 0.5 * pt_stats.known) & (pt_stats.bad > 0)].index)
at_bad_point = has_xy & xy_key.isin(bad_points)
record("country", f"bad default coordinate points found ({len(bad_points)} points)", at_bad_point.sum(),
       "coordinates at these points ignored for country and flagged")
geo_usable = geo_iso3.where(~at_bad_point, None)

resolved = [
    R.resolve_country(c, l, g) for c, l, g in zip(raw["country"], raw["location_resolved"], geo_usable)
]
df["country_iso3"] = [r[0] for r in resolved]
df["country_source"] = [r[1] for r in resolved]
df["country_name"] = df.country_iso3.map(R.iso3_to_name)
# Disagreement between the chosen country and the coordinates (kept, flagged for review)
df["country_coordinates_conflict"] = (
    df.country_iso3.notna() & df.country_from_coordinates.notna()
    & (df.country_iso3 != df.country_from_coordinates)
)
# Coordinates that should not be used on a map: at a bad default point, or in another country
df["coordinates_suspect"] = at_bad_point | df.country_coordinates_conflict
for src, cnt in df.country_source.value_counts().items():
    record("country", f"country source = {src}", cnt)
record("country", "country unresolved (left missing)", df.country_iso3.isna().sum())
record("country", "chosen country differs from coordinates (flagged, not changed)",
       df.country_coordinates_conflict.sum())
record("country", "coordinates flagged as suspect (bad point or other country)", df.coordinates_suspect.sum())
amb = df.country_source == "country_field_code_disambiguated_by_coordinates"
amb_changed = amb & (df.country_iso3 != raw["country"].map(lambda v: R.text_to_iso3(v)[0]))
record("country", "ambiguous 2-letter code re-assigned by coordinates (e.g. 'VA' -> USA, not Vatican)",
       amb_changed.sum())

# -----------------------------------------------------------------------------
# 3. Work model
# -----------------------------------------------------------------------------
df["work_model_raw"] = raw["work_model"]
wm_field = raw["work_model"].map(R.clean_work_model)
wm_text = [
    R.work_model_from_text(t, l, lc) for t, l, lc in zip(raw.title, raw.location_resolved, raw.locations)
]
wm_text = pd.Series(wm_text, index=raw.index, dtype=object)
df["work_model_clean"] = wm_field.where(wm_field.notna(), wm_text)
df["work_model_source"] = np.select(
    [wm_field.notna(), wm_text.notna()], ["work_model_field", "title_or_location_label"], default=None
)
df["work_model_text_conflict"] = wm_field.notna() & wm_text.notna() & (wm_field != wm_text)
record("work_model", "spelling variants standardised (Onsite, ON_SITE, On-Site ...)",
       (raw.work_model.notna() & wm_field.notna() & (raw.work_model != wm_field)).sum())
record("work_model", "invalid value set to missing ('??')", (raw.work_model.notna() & wm_field.isna()).sum())
record("work_model", "missing value filled from explicit '(Remote)'/'Hybrid' label in title or location",
       (wm_field.isna() & wm_text.notna()).sum())
record("work_model", "field disagrees with title/location label (field kept, flagged)",
       df.work_model_text_conflict.sum())

# -----------------------------------------------------------------------------
# 4. Employment type
# -----------------------------------------------------------------------------
df["employment_type_raw"] = raw["employment_type"]
df["employment_type_clean"] = raw["employment_type"].map(R.clean_employment_type)
record("employment_type", "52 raw values grouped into 8 categories",
       (raw.employment_type.notna() & (raw.employment_type != df.employment_type_clean)).sum())

# -----------------------------------------------------------------------------
# 5. Job level and years of experience
# -----------------------------------------------------------------------------
df["job_level_normalized_raw"] = raw["job_level_normalized"]
df["experience_level_raw"] = raw["experience_level"]
lvl_norm = raw["job_level_normalized"].map(R.clean_level)
lvl_exp = raw["experience_level"].map(R.clean_level)
lvl_title = raw["title"].map(R.level_from_title)
df["job_level_clean"] = lvl_norm.fillna(lvl_exp).fillna(lvl_title)
df["job_level_source"] = np.select(
    [lvl_norm.notna(), lvl_exp.notna(), lvl_title.notna()],
    ["job_level_normalized", "experience_level", "title_keyword"],
    default=None,
)
df["job_level_conflict"] = lvl_norm.notna() & lvl_exp.notna() & (lvl_norm != lvl_exp)
record("job_level", "from job_level_normalized", lvl_norm.notna().sum())
record("job_level", "filled from experience_level (job_level_normalized missing)",
       (lvl_norm.isna() & lvl_exp.notna()).sum())
record("job_level", "filled from seniority word in title (Senior, Junior, Intern, Director, VP ...)",
       (lvl_norm.isna() & lvl_exp.isna() & lvl_title.notna()).sum())
record("job_level", "job_level_normalized and experience_level disagree (normalized kept, flagged)",
       df.job_level_conflict.sum())
record("job_level", "still missing", df.job_level_clean.isna().sum())

quals = raw["minimum_qualifications"].map(lambda v: R.parse_json_list(v)[0])
yrs_text = quals.map(R.years_from_qualifications)
# experience_level sometimes holds a years range such as '1-3' or '10+'
yrs_exp = raw["experience_level"].str.extract(r"^\s*(\d{1,2})\s*(?:\+|-\s*\d{1,2})\s*$")[0].astype(float)
yrs_num = raw["years_experience_numeric"].where(raw["years_experience_numeric"] > 0)
df["years_experience_min"] = yrs_text.astype(float).fillna(yrs_num).fillna(yrs_exp)
df["years_experience_source"] = np.select(
    [yrs_text.notna(), yrs_num.notna(), yrs_exp.notna()],
    ["minimum_qualifications_text", "years_experience_numeric", "experience_level_range"],
    default=None,
)
df["years_experience_band"] = df.years_experience_min.map(R.years_band)
record("experience_years", "years extracted from minimum_qualifications text", yrs_text.notna().sum())
record("experience_years", "years from years_experience_numeric (>0) when text had none",
       (yrs_text.isna() & yrs_num.notna()).sum())
record("experience_years", "years from experience_level range ('1-3') when others missing",
       (yrs_text.isna() & yrs_num.isna() & yrs_exp.notna()).sum())

df["education_level_raw"] = raw["education_level"]
df["education_level_clean"] = raw["education_level"].map(R.clean_education)
record("education", "3,561 raw spellings grouped into 8 categories (lowest level mentioned)",
       raw.education_level.notna().sum())
record("education", "education text not recognised -> 'Other'", (df.education_level_clean == "Other").sum())

# -----------------------------------------------------------------------------
# 6. Dates
# -----------------------------------------------------------------------------
for col in ["date_posted", "closing_date"]:
    parsed = raw[col].map(R.parse_date)
    d = pd.to_datetime(pd.Series([p[0] for p in parsed], index=raw.index))
    status = pd.Series([p[1] for p in parsed], index=raw.index)
    if col == "date_posted":
        after = d > R.SNAPSHOT_DATE
        status = status.where(~after, "after_snapshot_date")
        d = d.where(~after)
        record("dates", "date_posted after snapshot publication 2026-06-06 -> set missing", after.sum())
    df[f"{col}_raw"] = raw[col]
    df[f"{col}_clean"] = d
    df[f"{col}_status"] = status.where(status != "missing")
    record("dates", f"{col}: placeholder text 'MM/DD/YYYY' -> missing", (status == "placeholder").sum())
    record("dates", f"{col}: unparseable text (e.g. job titles, 'Posted Yesterday') -> missing",
           (status == "unparseable").sum())
    record("dates", f"{col}: valid dates kept", d.notna().sum())
closing_before = df.closing_date_clean < df.date_posted_clean
df["closing_before_posted"] = closing_before.fillna(False)
record("dates", "closing_date earlier than date_posted (flagged)", closing_before.sum())
df["date_posted_older_than_1y"] = (df.date_posted_clean < R.SNAPSHOT_DATE - pd.Timedelta(days=365)).fillna(False)
record("dates", "date_posted more than 1 year before snapshot (kept, flagged)", df.date_posted_older_than_1y.sum())

# -----------------------------------------------------------------------------
# 7. Salary
# -----------------------------------------------------------------------------
for c in ["salary_min", "salary_max", "salary_currency", "salary_rate_unit"]:
    df[f"{c}_raw"] = raw[c]
sal = pd.DataFrame(
    [
        R.clean_salary_row(a, b, c, u)
        for a, b, c, u in zip(raw.salary_min, raw.salary_max, raw.salary_currency, raw.salary_rate_unit)
    ],
    index=raw.index,
)
df = pd.concat([df, sal], axis=1)
has_raw_salary = raw.salary_min.notna() | raw.salary_max.notna()
record("salary", "rows with any raw salary amount", has_raw_salary.sum())
record("salary", "currency text invalid/unknown -> missing",
       (raw.salary_currency.notna() & df.salary_currency_clean.isna()).sum())
record("salary", "zero/negative bound -> missing",
       df.salary_issue.fillna("").str.contains("zero_or_negative").sum())
record("salary", "min > max -> bounds swapped", df.salary_bounds_swapped.sum())
record("salary", "USD 'year' label with hourly amounts -> period corrected to hour",
       df.salary_issue.fillna("").str.contains("year_corrected_to_hour").sum())
record("salary", "USD 'hour' label with annual amounts -> period corrected to year",
       df.salary_issue.fillna("").str.contains("hour_corrected_to_year").sum())
for st, cnt in df.salary_status.value_counts().items():
    record("salary", f"salary_status = {st}", cnt)
record("salary", "range max/min > 4 (kept, flagged as wide)", df.salary_wide_range.sum())

df["salary_type_raw"] = raw["salary_type"]
df["salary_type_clean"] = raw["salary_type"].map(R.clean_salary_type)
record("salary", "salary_type: values from other fields ('Full-time', 'Engineering' ...) -> missing",
       (raw.salary_type.notna() & df.salary_type_clean.isna()).sum())
df["pay_frequency_raw"] = raw["pay_frequency"]
df["pay_frequency_clean"] = raw["pay_frequency"].map(R.clean_pay_frequency)
record("salary", "pay_frequency: values that are not a pay frequency -> missing",
       (raw.pay_frequency.notna() & df.pay_frequency_clean.isna()).sum())

# -----------------------------------------------------------------------------
# 8. Yes/No fields
# -----------------------------------------------------------------------------
for col, tp, fp in [
    ("relocation_assistance", R.RELOCATION_TRUE, R.RELOCATION_FALSE),
    ("travel_required", R.TRAVEL_TRUE, R.TRAVEL_FALSE),
]:
    df[f"{col}_raw"] = raw[col]
    df[f"{col}_clean"] = raw[col].map(lambda v, tp=tp, fp=fp: R.clean_bool(v, tp, fp)).astype("boolean")
    record("yes_no", f"{col}: unclear values -> missing",
           (raw[col].notna() & df[f"{col}_clean"].isna()).sum())
df["visa_sponsorship_raw"] = raw["visa_sponsorship_available"]
df["visa_sponsorship_clean"] = raw["visa_sponsorship_available"].map(R.clean_visa)
record("yes_no", "visa_sponsorship: region codes / ambiguous text -> missing",
       (raw.visa_sponsorship_available.notna() & df.visa_sponsorship_clean.isna()).sum())

# -----------------------------------------------------------------------------
# 9. Skills (long table) and AI classification
# -----------------------------------------------------------------------------
parsed_skills = raw["skills_required"].map(R.parse_json_list)
df["skills_parse_status"] = [p[1] for p in parsed_skills]
record("skills", "skills stored as comma text, not JSON -> split on commas",
       (df.skills_parse_status == "repaired_comma_split").sum())
record("skills", "skills text invalid and not repairable -> no skills",
       (df.skills_parse_status == "invalid").sum())

rows = []
for pid, (lst, _) in zip(df.posting_id, parsed_skills):
    if not lst:
        continue
    seen = set()
    for pos, s in enumerate(lst):
        key = R.skill_key(s)
        if not key:
            continue
        if key in seen:
            continue
        seen.add(key)
        rows.append((pid, pos, R.norm_text(s), key))
skills = pd.DataFrame(rows, columns=["posting_id", "skill_position", "skill_raw", "skill_key"])
n_raw_skill_items = int(sum(len(l) for l, _ in parsed_skills if l))
record("skills", "raw skill items", n_raw_skill_items)
record("skills", "blank or repeated skills within one posting removed", n_raw_skill_items - len(skills))
record("skills", "posting-skill rows kept", len(skills))

# Display name = the most common original spelling for each key
display = (
    skills.groupby(["skill_key", "skill_raw"]).size().rename("n").reset_index()
    .sort_values(["skill_key", "n"], ascending=[True, False])
    .drop_duplicates("skill_key").set_index("skill_key")["skill_raw"]
)
skills["skill_name"] = skills.skill_key.map(display)
skills["skill_ai_type"] = skills.skill_key.map(R.classify_skill)
record("skills", "distinct raw spellings", skills.skill_raw.nunique())
record("skills", "distinct standardised skills", skills.skill_key.nunique())

dictionary = (
    skills.groupby("skill_key")
    .agg(skill_name=("skill_name", "first"), skill_ai_type=("skill_ai_type", "first"),
         postings=("posting_id", "nunique"), raw_spellings=("skill_raw", "nunique"),
         example_spellings=("skill_raw", lambda s: " | ".join(s.value_counts().index[:4])))
    .reset_index()
    .sort_values("postings", ascending=False)
)

df["skills_count"] = df.posting_id.map(skills.groupby("posting_id").size()).fillna(0).astype(int)
ai_types = skills.dropna(subset=["skill_ai_type"]).groupby("posting_id")["skill_ai_type"].agg(set)
df["ai_build_skill"] = df.posting_id.map(ai_types).map(lambda s: isinstance(s, set) and "build" in s)
df["ai_use_skill"] = df.posting_id.map(ai_types).map(lambda s: isinstance(s, set) and "use" in s)
df["ai_other_skill"] = df.posting_id.map(ai_types).map(lambda s: isinstance(s, set) and "other_ai" in s)
df["ai_title"] = df.title.map(R.is_ai_title)
df["data_science_title"] = df.title.fillna("").str.contains(R.DS_TITLE) & ~df.ai_title
df["ai_text_mention"] = (
    df.title.fillna("") + " " + raw.skills_required.fillna("") + " " + raw.job_description.fillna("")
).str.contains(R.AI_TEXT)

# Two distinct definitions (approved in Phase 1):
#   core  = AI term in the title OR at least one AI-building skill
#   broad = core OR any AI skill (incl. AI-tool use, AI strategy/governance)
df["is_ai_core"] = df.ai_title | df.ai_build_skill
df["is_ai_broad"] = df.is_ai_core | df.ai_use_skill | df.ai_other_skill
df["ai_category"] = np.select(
    [df.is_ai_core, df.is_ai_broad], ["Core AI", "Broad AI only"], default="Not AI"
)
basis = []
for t, b, u, o in zip(df.ai_title, df.ai_build_skill, df.ai_use_skill, df.ai_other_skill):
    parts = [n for n, f in [("title", t), ("build_skill", b), ("tool_use_skill", u), ("other_ai_skill", o)] if f]
    basis.append("+".join(parts) or None)
df["ai_match_basis"] = basis
for cat, cnt in df.ai_category.value_counts().items():
    record("ai", f"ai_category = {cat}", cnt)
record("ai", "is_ai_core", df.is_ai_core.sum())
record("ai", "is_ai_broad (includes core)", df.is_ai_broad.sum())

# -----------------------------------------------------------------------------
# 10. Possible duplicates (flag only - nothing deleted)
# -----------------------------------------------------------------------------
loc_key = df.location_resolved.fillna(raw.locations.map(R.norm_text)).fillna("(no location)").str.lower()
key = df.title.fillna("").str.lower() + "||" + df.company_name.fillna("").str.lower() + "||" + loc_key
grp = key.groupby(key)
df["dup_group_size"] = grp.transform("size").astype(int)
df["dup_rank"] = df.groupby(key).cumcount() + 1  # raw file order
df["dup_group_id"] = pd.Series(pd.factorize(key)[0], index=df.index).where(df.dup_group_size > 1)
df["is_possible_duplicate"] = df.dup_rank > 1
# 'strong' = nothing distinguishes the row from the first row of its group
# (same salary bounds, pay period, skills, work model and posting date)
skill_sig = df.posting_id.map(skills.groupby("posting_id")["skill_key"].agg(lambda s: "|".join(sorted(s)))).fillna("")
sig = (
    df.salary_min_raw.astype(str) + "|" + df.salary_max_raw.astype(str) + "|" + df.salary_period_clean.astype(str)
    + "|" + skill_sig + "|" + df.work_model_clean.astype(str) + "|" + df.date_posted_clean.astype(str)
)
first_sig = sig.groupby(key).transform("first")
df["dup_strength"] = np.select(
    [~df.is_possible_duplicate, sig == first_sig], [None, "strong"], default="weak"
)
record("duplicates", "rows in a title+company+location group of 2+", (df.dup_group_size > 1).sum())
record("duplicates", "possible duplicates flagged (rank > 1)", df.is_possible_duplicate.sum())
record("duplicates", "  of which 'strong' (no distinguishing field)", (df.dup_strength == "strong").sum())
record("duplicates", "  of which 'weak' (salary/skills/date/work model differ)", (df.dup_strength == "weak").sum())
record("duplicates", "rows deleted", 0, "flag only, per decision 2")

# Long text kept for reference (parquet only)
df["job_description_llm_summary"] = raw["job_description"]

# -----------------------------------------------------------------------------
# Save
# -----------------------------------------------------------------------------
assert len(df) == n_raw, "row count changed"
record("rows", "clean rows written", len(df))
df.to_parquet(OUT_DIR / "postings_clean.parquet", index=False)
text_cols = ["job_description_llm_summary"]
df.drop(columns=text_cols).to_csv(OUT_DIR / "postings_clean.csv", index=False, encoding="utf-8")
skills.to_parquet(OUT_DIR / "posting_skills.parquet", index=False)
skills.to_csv(OUT_DIR / "posting_skills.csv", index=False, encoding="utf-8")
dictionary.to_csv(OUT_DIR / "skill_dictionary.csv", index=False, encoding="utf-8")
pd.DataFrame(log).to_csv(LOG_DIR / "nextgig_cleaning_log.csv", index=False, encoding="utf-8")
print(f"\nSaved {len(df):,} postings, {len(skills):,} posting-skill rows, {len(dictionary):,} skills.")
