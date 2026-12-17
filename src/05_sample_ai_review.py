"""
Phase 2 - Step 3: Draw samples to check the AI classification by hand.

Writes reports/validation/ai_review_sample.csv. Each row is then labelled manually in
reports/validation/ai_review_labels.csv (columns: posting_id, label_core, label_broad, note),
and 06_validate.py turns the labels into precision / miss-rate estimates.

Strata (fixed random seed, so the same rows are drawn every time):
  core_matched          - rows classified Core AI            -> checks precision of 'core'
  broad_only_matched    - rows classified Broad AI only      -> checks precision of 'broad'
  not_ai_random         - random rows classified Not AI      -> checks misses in general
  not_ai_tech_titles    - Not AI rows with tech/data titles  -> where misses are most likely
  not_ai_text_mention   - Not AI rows whose summary mentions AI -> AI only in the description

Labelling definitions
  label_core  = 1 if the job's main focus is AI/ML (building, applying, researching, leading or
                selling AI) or it needs hands-on AI/ML technical skills.
  label_broad = 1 if label_core = 1, or the job asks for any AI skill/knowledge, including
                using AI tools (Copilot, ChatGPT, "AI tools") or AI governance/strategy.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports/validation"
OUT.mkdir(parents=True, exist_ok=True)
SEED = 2026

posts = pd.read_parquet(ROOT / "data/processed/nextgig/postings_clean.parquet")
skills = pd.read_parquet(ROOT / "data/processed/nextgig/posting_skills.parquet")

all_skills = skills.groupby("posting_id")["skill_name"].agg(lambda s: "; ".join(s))
ai_skills = (
    skills.dropna(subset=["skill_ai_type"])
    .assign(t=lambda x: x.skill_name + " [" + x.skill_ai_type + "]")
    .groupby("posting_id")["t"].agg("; ".join)
)

TECH = r"engineer|developer|data|scientist|software|analyst|research|python|architect|product manager|automation|analytics"
not_ai = posts[posts.ai_category == "Not AI"]
strata = {
    "core_matched": (posts[posts.ai_category == "Core AI"], 60),
    "broad_only_matched": (posts[posts.ai_category == "Broad AI only"], 50),
    "not_ai_random": (not_ai, 80),
    "not_ai_tech_titles": (not_ai[not_ai.title.str.contains(TECH, case=False, na=False)], 60),
    "not_ai_text_mention": (not_ai[not_ai.ai_text_mention], 40),
}
frames = []
for name, (pool, n) in strata.items():
    s = pool.sample(min(n, len(pool)), random_state=SEED).copy()
    s["stratum"] = name
    s["stratum_population"] = len(pool)
    frames.append(s)
sample = pd.concat(frames)
target = OUT / "ai_review_sample.csv"
if target.exists() and "--force" not in sys.argv:
    # The saved sample was labelled by hand (ai_review_labels.csv). Redrawing would break
    # the link between labels and rows, so it is only overwritten on purpose.
    print("ai_review_sample.csv already exists and has been labelled - not overwritten. Use --force to redraw.")
    sys.exit(0)
sample["ai_skills_found"] = sample.posting_id.map(ai_skills)
sample["all_skills"] = sample.posting_id.map(all_skills).str.slice(0, 300)
sample["summary"] = sample.job_description_llm_summary.str.slice(0, 400)
cols = ["stratum", "stratum_population", "posting_id", "title", "company_name", "ai_category",
        "ai_match_basis", "ai_skills_found", "all_skills", "summary"]
sample[cols].to_csv(OUT / "ai_review_sample.csv", index=False, encoding="utf-8")
print(sample.groupby("stratum").size().to_string())
print(f"Saved {len(sample)} rows to reports/validation/ai_review_sample.csv")
