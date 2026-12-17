"""
Phase 2 - Step 4: Validation checks for the cleaned datasets.

Writes:
  reports/validation/validation_results.csv     one row per check (PASS / FAIL)
  reports/validation/ai_classification_metrics.csv
Exits with code 1 if any check fails.

Run from the project root (after 03, 04 and the manual labels):
    python src/06_validate.py
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")

import pandas as pd
import pycountry

import cleaning_rules as R

ROOT = Path(__file__).resolve().parents[1]
VAL = ROOT / "reports/validation"
VAL.mkdir(parents=True, exist_ok=True)
results: list[dict] = []


def check(name: str, ok: bool, detail="") -> None:
    results.append({"check": name, "status": "PASS" if ok else "FAIL", "detail": str(detail)})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail != "" else ""))


def same(a: pd.Series, b: pd.Series) -> bool:
    """Equal values, treating missing == missing."""
    a, b = a.reset_index(drop=True), b.reset_index(drop=True)
    both_na = a.isna() & b.isna()
    return bool(((a == b) | both_na).all())


# =============================================================================
# A. Raw files unchanged
# =============================================================================
manifest = json.loads((ROOT / "data/raw/download_manifest.json").read_text(encoding="utf-8"))
for m in manifest:
    h = hashlib.sha256((ROOT / m["file"]).read_bytes()).hexdigest()
    check(f"raw file unchanged: {m['file']}", h == m["sha256"], h[:12])

raw = pd.read_parquet(ROOT / "data/raw/nextgig/nextgig_jobs_2026-06.parquet")
post = pd.read_parquet(ROOT / "data/processed/nextgig/postings_clean.parquet")
skl = pd.read_parquet(ROOT / "data/processed/nextgig/posting_skills.parquet")
dic = pd.read_csv(ROOT / "data/processed/nextgig/skill_dictionary.csv", keep_default_na=False, na_values=[""])
csv_rows = sum(1 for _ in open(ROOT / "data/processed/nextgig/postings_clean.csv", encoding="utf-8")) - 1

# =============================================================================
# B. Row counts and keys
# =============================================================================
check("NextGig: clean rows == raw rows (nothing deleted)", len(post) == len(raw), f"{len(raw):,} -> {len(post):,}")
check("NextGig: posting_id unique and equals raw row position",
      post.posting_id.is_unique and (post.posting_id.values == range(len(raw))).all())
check("NextGig: CSV copy has same row count", csv_rows >= len(post), f"{csv_rows:,} lines")
check("Skills: every posting_id exists in postings", skl.posting_id.isin(post.posting_id).all())
check("Skills: no duplicate skill within a posting", not skl.duplicated(["posting_id", "skill_key"]).any())
check("Skills: dictionary covers every skill key", set(skl.skill_key) == set(dic.skill_key),
      f"{skl.skill_key.nunique():,} keys")
check("Skills: skills_count matches long table",
      (post.set_index("posting_id").skills_count == skl.groupby("posting_id").size().reindex(post.posting_id, fill_value=0)).all())

# =============================================================================
# C. Raw values kept unchanged next to cleaned values
# =============================================================================
pairs = {
    "country_raw": "country", "work_model_raw": "work_model", "employment_type_raw": "employment_type",
    "job_level_normalized_raw": "job_level_normalized", "experience_level_raw": "experience_level",
    "education_level_raw": "education_level", "date_posted_raw": "date_posted", "closing_date_raw": "closing_date",
    "salary_min_raw": "salary_min", "salary_max_raw": "salary_max", "salary_currency_raw": "salary_currency",
    "salary_rate_unit_raw": "salary_rate_unit", "salary_type_raw": "salary_type", "pay_frequency_raw": "pay_frequency",
    "relocation_assistance_raw": "relocation_assistance", "travel_required_raw": "travel_required",
    "visa_sponsorship_raw": "visa_sponsorship_available", "job_description_llm_summary": "job_description",
    "latitude": "latitude", "longitude": "longitude",
}
bad = [c for c, r in pairs.items() if not same(post[c], raw[r])]
check("Raw values copied exactly into *_raw columns", not bad, bad or f"{len(pairs)} columns")

# =============================================================================
# D. Allowed values (domains)
# =============================================================================
def in_set(col, allowed):
    vals = set(post[col].dropna().unique())
    extra = vals - set(allowed)
    check(f"Allowed values: {col}", not extra, sorted(extra)[:5] if extra else f"{len(vals)} values")


in_set("work_model_clean", ["On-site", "Hybrid", "Remote"])
in_set("employment_type_clean", ["Full-time", "Part-time", "Full-time or Part-time", "Contract/Freelance",
                                 "Internship", "Temporary/Seasonal", "Multiple types", "Other"])
in_set("job_level_clean", R.LEVEL_ORDER)
in_set("education_level_clean", R.EDU_ORDER + ["Other"])
in_set("years_experience_band", ["0-1 years", "2-4 years", "5-9 years", "10+ years"])
in_set("salary_period_clean", ["year", "hour", "month", "week", "day", "other"])
in_set("salary_status", ["no_salary", "valid_usd_annual", "valid_usd_hourly", "non_usd",
                         "missing_or_invalid_currency", "usd_other_period", "usd_missing_period", "usd_implausible"])
in_set("salary_type_clean", ["Hourly", "Salaried", "Commission-based", "Stipend", "Per unit of work"])
in_set("pay_frequency_clean", ["Weekly", "Biweekly", "Semi-monthly", "Monthly", "Daily"])
in_set("visa_sponsorship_clean", ["Yes", "No"])
in_set("ai_category", ["Core AI", "Broad AI only", "Not AI"])
valid_iso3 = {c.alpha_3 for c in pycountry.countries} | {"XKX"}
in_set("country_iso3", valid_iso3)
check("years_experience_min between 0 and 30", post.years_experience_min.dropna().between(0, 30).all())
check("No date_posted after snapshot 2026-06-06", (post.date_posted_clean.dropna() <= R.SNAPSHOT_DATE).all())
check("Every missing country has an 'unresolved' source",
      post.loc[post.country_iso3.isna(), "country_source"].str.startswith("unresolved").all())

# =============================================================================
# E. Salary: separate annual/hourly, nothing invented
# =============================================================================
ann = post[post.salary_status == "valid_usd_annual"]
hrs = post[post.salary_status == "valid_usd_hourly"]
check("Valid annual rows: period=year, USD, bounds in 15k-1M",
      (ann.salary_period_clean == "year").all() and (ann.salary_currency_clean == "USD").all()
      and ann[["salary_min_clean", "salary_max_clean"]].stack().dropna().between(*R.USD_ANNUAL_RANGE).all(), f"{len(ann):,} rows")
check("Valid hourly rows: period=hour, USD, bounds in 7.25-200",
      (hrs.salary_period_clean == "hour").all() and (hrs.salary_currency_clean == "USD").all()
      and hrs[["salary_min_clean", "salary_max_clean"]].stack().dropna().between(*R.USD_HOURLY_RANGE).all(), f"{len(hrs):,} rows")
check("Annual and hourly never mixed in one row", not (post.salary_status.isin(["valid_usd_annual"]) & (post.salary_period_clean == "hour")).any())
check("Cleaned min <= max", not (post.salary_min_clean > post.salary_max_clean).any())
check("salary_mid only when both bounds exist",
      (post.salary_mid_clean.notna() == (post.salary_min_clean.notna() & post.salary_max_clean.notna())).all())
raw_vals = list(zip(raw.salary_min, raw.salary_max))
invented = 0
for (lo, hi), a, b in zip(raw_vals, post.salary_min_clean, post.salary_max_clean):
    pool = {v for v in (lo, hi) if pd.notna(v)}
    for v in (a, b):
        if pd.notna(v) and v not in pool:
            invented += 1
check("No salary amount invented (every cleaned amount exists in the raw row)", invented == 0, f"{invented} invented")
check("No currency invented", not (post.salary_currency_clean.notna() & raw.salary_currency.isna()).any())
check("No pay period invented", not (post.salary_period_clean.notna() & raw.salary_rate_unit.isna()).any())
check("Pay period changed only when flagged",
      not ((post.salary_period_clean != raw.salary_rate_unit.map(R.clean_period)) & post.salary_period_clean.notna()
           & ~post.salary_period_corrected).any())

# =============================================================================
# F. AI flags and duplicate flags
# =============================================================================
check("Core AI is a subset of Broad AI", not (post.is_ai_core & ~post.is_ai_broad).any())
check("ai_category consistent with flags",
      ((post.ai_category == "Core AI") == post.is_ai_core).all()
      and ((post.ai_category == "Broad AI only") == (post.is_ai_broad & ~post.is_ai_core)).all())
check("Core AI rows have an AI title or AI-building skill", (post[post.is_ai_core].ai_title | post[post.is_ai_core].ai_build_skill).all())
grp_ok = post.groupby("dup_group_id").dup_rank.min().eq(1).all() if post.dup_group_id.notna().any() else True
check("Each duplicate group keeps exactly one unflagged (first) row", grp_ok
      and (post[post.dup_group_size > 1].groupby("dup_group_id").is_possible_duplicate.apply(lambda s: (~s).sum() == 1)).all())
check("Duplicates are flagged only (row count unchanged)", len(post) == len(raw),
      f"{post.is_possible_duplicate.sum():,} flagged")

# =============================================================================
# G. OWID
# =============================================================================
owr = pd.read_csv(ROOT / "data/raw/owid/share-artificial-intelligence-job-postings.csv")
owc = pd.read_csv(ROOT / "data/processed/owid/ai_job_postings_share_clean.csv")
check("OWID: clean rows == raw rows", len(owc) == len(owr), f"{len(owr)} -> {len(owc)}")
merged = owr.merge(owc, left_on=["Code", "Year"], right_on=["country_iso3", "year"], how="left")
check("OWID: every published value unchanged",
      (merged["Share of artificial intelligence jobs among all job postings"] == merged.ai_job_share_pct).all())
check("OWID: no duplicate country-year", not owc.duplicated(["country_iso3", "year"]).any())
check("OWID: 2020-2025 panel complete (22 countries x 6 years)",
      owc[owc.year >= 2020].groupby("year").country_iso3.nunique().eq(22).all())
check("Datasets kept separate (no NextGig columns in OWID file and vice versa)",
      "posting_id" not in owc.columns and "ai_job_share_pct" not in post.columns)

# =============================================================================
# H. AI classification accuracy from the manual review
# =============================================================================
def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)


sample = pd.read_csv(VAL / "ai_review_sample.csv")
labels = pd.read_csv(VAL / "ai_review_labels.csv")
check("Every sampled posting has a manual label", set(sample.posting_id) == set(labels.posting_id),
      f"{len(labels)} labels")
lab = sample[["posting_id", "stratum"]].merge(labels, on="posting_id").merge(
    post[["posting_id", "ai_category", "ai_text_mention"]], on="posting_id")
pop = post.ai_category.value_counts()
not_ai = post[post.ai_category == "Not AI"]
pop_mention = int(not_ai.ai_text_mention.sum())
pop_nomention = int((~not_ai.ai_text_mention).sum())

rows = []


def add(metric, k, n, population=None, note=""):
    lo, hi = wilson(k, n)
    rows.append({"metric": metric, "agree": k, "reviewed": n, "rate": round(k / n, 3) if n else None,
                 "ci95_low": round(lo, 3), "ci95_high": round(hi, 3), "population": population, "note": note})


core_rows = lab[lab.ai_category == "Core AI"]
add("Core AI precision (labelled core / classified core)", int(core_rows.label_core.sum()), len(core_rows), int(pop["Core AI"]))
broad_rows = lab[lab.ai_category != "Not AI"]
add("Broad AI precision (labelled broad / classified broad)", int(broad_rows.label_broad.sum()), len(broad_rows),
    int(pop["Core AI"] + pop["Broad AI only"]))
bo = lab[(lab.ai_category == "Broad AI only") & lab.stratum.isin(["broad_only_matched", "core_matched"])]
add("Broad-only rows that are really core (core misses)", int(bo.label_core.sum()), len(bo), int(pop["Broad AI only"]))
tm = lab[(lab.stratum == "not_ai_text_mention") & (lab.ai_category == "Not AI")]
add("Not-AI rows mentioning AI in summary: really core", int(tm.label_core.sum()), len(tm), pop_mention)
add("Not-AI rows mentioning AI in summary: really broad", int(tm.label_broad.sum()), len(tm), pop_mention)
nm = lab[lab.stratum.isin(["not_ai_random", "not_ai_tech_titles"]) & (lab.ai_category == "Not AI") & ~lab.ai_text_mention]
add("Not-AI rows with no AI mention anywhere: really broad", int(nm.label_broad.sum()), len(nm), pop_nomention,
    "random + tech-title rows; 0 found means misses are rare but the upper bound is shown")
metrics = pd.DataFrame(rows)
metrics["estimated_rows"] = (metrics.rate * metrics.population).round(0)

# Estimated recall (how many true AI postings the rules capture)
m = metrics.set_index("metric")
tp_core = m.loc["Core AI precision (labelled core / classified core)", "estimated_rows"]
miss_core = (m.loc["Broad-only rows that are really core (core misses)", "estimated_rows"]
             + m.loc["Not-AI rows mentioning AI in summary: really core", "estimated_rows"])
tp_broad = m.loc["Broad AI precision (labelled broad / classified broad)", "estimated_rows"]
miss_broad = m.loc["Not-AI rows mentioning AI in summary: really broad", "estimated_rows"]
metrics = pd.concat([metrics, pd.DataFrame([
    {"metric": "Estimated recall - core", "rate": round(tp_core / (tp_core + miss_core), 3),
     "note": f"~{tp_core:.0f} true core captured, ~{miss_core:.0f} missed (excl. rows with no AI mention)"},
    {"metric": "Estimated recall - broad", "rate": round(tp_broad / (tp_broad + miss_broad), 3),
     "note": f"~{tp_broad:.0f} true broad captured, ~{miss_broad:.0f} missed (excl. rows with no AI mention)"},
])], ignore_index=True)
metrics.to_csv(VAL / "ai_classification_metrics.csv", index=False, encoding="utf-8")
print("\nAI classification metrics")
print(metrics[["metric", "agree", "reviewed", "rate", "ci95_low", "ci95_high", "estimated_rows"]].to_string(index=False))

out = pd.DataFrame(results)
out.to_csv(VAL / "validation_results.csv", index=False, encoding="utf-8")
n_fail = (out.status == "FAIL").sum()
print(f"\n{len(out) - n_fail} passed, {n_fail} failed")
sys.exit(1 if n_fail else 0)
