# Data Dictionary — Phase 2 cleaned datasets

**Project:** Global AI Job Market & Skills Intelligence · **Author:** Klent Paraiso · **Updated:** 17 December 2026

Two separate data sources, never joined:

| Dataset | Files (in `data/processed/`) | Grain | Rows |
|---|---|---|---|
| NextGig job postings | `nextgig/postings_clean.parquet` (+ `.csv` without the summary text) | one job posting | 112,816 |
| NextGig posting skills | `nextgig/posting_skills.parquet` (+ `.csv`) | one posting × one skill | 566,186 |
| NextGig skill dictionary | `nextgig/skill_dictionary.csv` | one standardised skill | 53,319 |
| OWID AI job-postings share | `owid/ai_job_postings_share_clean.csv` | one country × one year | 200 |

Conventions
- `*_raw` = the original value, copied unchanged from the raw file (checked by `src/06_validate.py`).
- `*_clean` = the standardised value. Missing means "not stated or not usable"; it is never a guess.
- "Fill %" = share of the 112,816 postings with a value.
- All rules are in `src/cleaning_rules.py`; row counts for every rule are in `reports/cleaning/nextgig_cleaning_log.csv`.

---

## 1. `postings_clean` — one row per job posting

### Identity and employer
| Column | Type | Fill % | Meaning |
|---|---|---|---|
| `posting_id` | integer | 100 | Row position (0–112,815) in the pinned raw file. Primary key. |
| `title` | text | 100 | Job title (Unicode and spacing normalised only). |
| `normalized_title` | text | 100 | NextGig's normalised title (Unicode and spacing normalised only). |
| `company_name` | text | 100 | Employer name as extracted. Some LLM entity errors remain (e.g. "Victoria's Secret Fashion Show"). |
| `ats_name` | text | 92.4 | Applicant tracking system the posting came from (23 values). |

### Location
| Column | Type | Fill % | Meaning |
|---|---|---|---|
| `city` | text | 94.5 | City as extracted (approximate). |
| `location_resolved` | text | 94.5 | NextGig's location string, e.g. "Bengaluru,IN". |
| `latitude`, `longitude` | decimal | 94.5 | Geocoded coordinates (raw). **Check `coordinates_suspect` before mapping.** |
| `country_raw` | text | 91.7 | Original country field (540 spellings). |
| `country_from_coordinates` | ISO-3 | 94.5 | Country of the nearest place to the coordinates (offline GeoNames lookup). Evidence only. |
| `country_iso3` | ISO-3 | 94.3 | **Cleaned country** (169 countries/territories). |
| `country_name` | text | 94.3 | Country name for `country_iso3`. |
| `country_source` | text | 100 | How the country was decided: `country_field`, `country_field_us_state` (FL, TX, "NC 27614" → USA), `country_field_code_disambiguated_by_coordinates` (CA/IN/DE/VA …), `country_field_code_disambiguated_by_location_text`, `location_resolved`, `coordinates`, `unresolved`, `unresolved_remote_or_region_only` ("Remote", "North America"), `unresolved_ambiguous_code`. |
| `country_coordinates_conflict` | yes/no | 100 | Chosen country ≠ coordinates country (the text is kept). |
| `coordinates_suspect` | yes/no | 100 | Coordinates sit at one of 44 bad default points (e.g. 182 US postings placed in Haiti) or conflict with the country. Exclude from maps. |

### Work model, contract and level
| Column | Type | Fill % | Meaning |
|---|---|---|---|
| `work_model_raw` | text | 77.2 | Original value. |
| `work_model_clean` | text | 77.5 | `On-site`, `Hybrid`, `Remote`. |
| `work_model_source` | text | 77.5 | `work_model_field`, or `title_or_location_label` (field empty and the title/location says "(Remote)", "Remote - OH", "Hybrid" …). |
| `work_model_text_conflict` | yes/no | 100 | Field and title/location label disagree (field kept). |
| `employment_type_raw` / `_clean` | text | 98.7 | `Full-time`, `Part-time`, `Full-time or Part-time`, `Contract/Freelance`, `Internship`, `Temporary/Seasonal`, `Multiple types`, `Other`. Contract/internship/temporary take priority over hours ("Full-time Contract" → Contract/Freelance). |
| `job_level_normalized_raw`, `experience_level_raw` | text | 50.9 / 57.7 | Original level fields. |
| `job_level_clean` | text | 62.7 | `Intern`, `Entry` (incl. Junior), `Mid`, `Senior`, `Lead/Staff/Principal`, `Manager/Director`, `Executive` (VP, C-level). |
| `job_level_source` | text | 62.7 | `job_level_normalized` → else `experience_level` → else `title_keyword` (Senior, Sr., Junior, Intern, Director, Head of, VP, Chief, Principal, Lead). |
| `job_level_conflict` | yes/no | 100 | The two level fields disagree (normalised field kept). |
| `years_experience_min` | number | 43.6 | Minimum years of experience asked for: the highest "N years" found in `minimum_qualifications`, ignoring age ("18 years of age"), time windows ("in the last 5 years") and education lines; values 0–30 only. |
| `years_experience_source` | text | 43.6 | `minimum_qualifications_text`, `years_experience_numeric`, or `experience_level_range`. |
| `years_experience_band` | text | 43.6 | `0-1 years`, `2-4 years`, `5-9 years`, `10+ years`. |
| `education_level_raw` / `_clean` | text | 8.9 | Lowest level mentioned: `No formal requirement`, `High school`, `Vocational/Certificate`, `Associate`, `Bachelor`, `Master`, `Doctorate`, `Other`. Too sparse for main analysis. |

### Dates
| Column | Type | Fill % | Meaning |
|---|---|---|---|
| `date_posted_raw` | text | 19.3 | Original value. |
| `date_posted_clean` | date | 18.4 | Parsed date (MM/DD/YYYY, YYYY-MM-DD, MM/DD/YY). Dates after the snapshot (2026-06-06) are set to missing. |
| `date_posted_status` | text | 19.3 | `ok`, `placeholder` (literal "MM/DD/YYYY"), `unparseable`, `after_snapshot_date`. |
| `closing_date_raw` / `_clean` / `_status` | — | 14.8 / 13.6 | Same rules (future closing dates are normal and kept). |
| `closing_before_posted` | yes/no | 100 | Closing date earlier than posting date (3 rows). |
| `date_posted_older_than_1y` | yes/no | 100 | Posted more than a year before the snapshot (kept, flagged). |

### Salary (advertised ranges, not actual pay)
| Column | Type | Fill % | Meaning |
|---|---|---|---|
| `salary_min_raw`, `salary_max_raw`, `salary_currency_raw`, `salary_rate_unit_raw` | — | 41–48 | Original values. |
| `salary_min_clean`, `salary_max_clean` | number | 45.5 / 41.4 | Raw amounts with zero/negative values removed and reversed bounds swapped. **Never filled when missing.** In the original currency. |
| `salary_mid_clean` | number | 41.1 | (min + max) / 2, **only when both bounds exist**. |
| `salary_currency_clean` | ISO-4217 | 47.8 | Validated currency code. |
| `salary_period_clean` | text | 46.4 | `year`, `hour`, `month`, `week`, `day`, `other` (per visit, stipend …). |
| `salary_period_corrected` | yes/no | 100 | USD period label contradicted the amount and was corrected (149 year→hour, 14 hour→year). |
| `salary_bounds_swapped` | yes/no | 100 | min > max, swapped. |
| `salary_wide_range` | yes/no | 100 | max / min > 4 (often commission roles). Kept, flagged. |
| `salary_status` | text | 100 | **Use this to filter.** `valid_usd_annual` (USD, per year, 15k–1M), `valid_usd_hourly` (USD, per hour, 7.25–200), `non_usd`, `missing_or_invalid_currency`, `usd_missing_period`, `usd_other_period`, `usd_implausible`, `no_salary`. |
| `salary_issue` | text | 0.7 | Reason codes, e.g. `hourly_below_us_federal_minimum`, `bounds_mix_hourly_and_annual_amounts`. |
| `salary_type_raw` / `_clean` | text | 3.0 / 0.0 | Only real pay types kept (`Hourly`, `Salaried`, `Commission-based` …); 98% of raw values were other fields' text. |
| `pay_frequency_raw` / `_clean` | text | 0.7 / 0.0 | Same approach; almost nothing usable. |

### Other yes/no fields
| Column | Type | Fill % | Meaning |
|---|---|---|---|
| `relocation_assistance_raw` / `_clean` | yes/no | 96.1 | True/False where the text is clear. |
| `travel_required_raw` / `_clean` | yes/no | 95.4 | True if travel is stated (incl. "10%", "Occasional"). |
| `visa_sponsorship_raw` / `_clean` | text | 2.3 | `Yes` / `No` only where clear; region codes ("US", "WW") removed. Too sparse for analysis. |

### Skills and AI classification
| Column | Type | Fill % | Meaning |
|---|---|---|---|
| `skills_parse_status` | text | 100 | `json`, `repaired_comma_split` (161 rows), `invalid` (1), `missing`. |
| `skills_count` | integer | 100 | Distinct standardised skills for the posting (0 if none). |
| `ai_build_skill` | yes/no | 100 | Has a skill for **building** AI (machine learning, PyTorch, LLMs, RAG, MLOps, NLP …). |
| `ai_use_skill` | yes/no | 100 | Has a skill for **using** AI tools ("AI tools", Copilot, ChatGPT, "LLM-assisted development"). |
| `ai_other_skill` | yes/no | 100 | Has another AI skill (bare "AI", AI strategy, governance, security, literacy …). |
| `ai_title` | yes/no | 100 | Title contains an AI/ML term (incl. French/Spanish/German forms). |
| `data_science_title` | yes/no | 100 | Data-science title without an AI term (AI-adjacent; not counted as AI). |
| `ai_text_mention` | yes/no | 100 | AI mentioned anywhere incl. the summary (upper bound; inflated by company taglines). |
| `is_ai_core` | yes/no | 100 | **Core AI** = `ai_title` OR `ai_build_skill`. |
| `is_ai_broad` | yes/no | 100 | **Broad AI** = core OR any AI skill. Core is a subset of broad. |
| `ai_category` | text | 100 | Mutually exclusive: `Core AI` (1,862), `Broad AI only` (1,650), `Not AI` (109,304). |
| `ai_match_basis` | text | 3.1 | Which evidence matched: `title`, `build_skill`, `tool_use_skill`, `other_ai_skill` (joined with "+"). |

### Possible duplicates (flag only — nothing deleted)
| Column | Type | Fill % | Meaning |
|---|---|---|---|
| `dup_group_id` | integer | 9.0 | Group of postings with the same title + company + location (case-insensitive). Missing if unique. |
| `dup_group_size` | integer | 100 | Rows in the group (1 = unique). |
| `dup_rank` | integer | 100 | Order within the group by raw file position (1 = first). |
| `is_possible_duplicate` | yes/no | 100 | `dup_rank > 1`. Exclude these for "distinct postings" counts. |
| `dup_strength` | text | 5.9 | `strong` = same salary, pay period, skills, work model and date as the first row; `weak` = something differs (may be a separate opening). |

### Reference text
| Column | Type | Fill % | Meaning |
|---|---|---|---|
| `job_description_llm_summary` | text | 100 | NextGig's LLM-written 2–4 sentence summary (not the original ad). Parquet only. |

Raw columns not carried into the clean table (too sparse or free text): industry, function, occupational_category, schedule, shift, benefits, bonus, equity, on_target_earnings, responsibilities, minimum/preferred_qualifications, certifications, languages_required, remote_eligibility_regions (not a remote flag), work_authorization_requirements, security_clearance, travel_percentage, locations. They remain in the raw file and can be joined by `posting_id` (= raw row position).

---

## 2. `posting_skills` — one row per posting × skill
| Column | Type | Meaning |
|---|---|---|
| `posting_id` | integer | Links to `postings_clean`. |
| `skill_position` | integer | Position in the posting's original list (0 = first). |
| `skill_raw` | text | Skill as written (Unicode/spacing normalised). |
| `skill_key` | text | Standardised key: lowercase, trimmed, synonyms merged (e.g. "MS Excel" → `excel`, "Large Language Models" → `llms`). Unique per posting. |
| `skill_name` | text | Display name: the most common original spelling of that key. |
| `skill_ai_type` | text | `build`, `use`, `other_ai`, or missing (not an AI skill). |

## 3. `skill_dictionary` — one row per standardised skill
| Column | Meaning |
|---|---|
| `skill_key`, `skill_name`, `skill_ai_type` | As above. |
| `postings` | Number of postings listing the skill. |
| `raw_spellings` | Number of original spellings merged into this key. |
| `example_spellings` | Up to four spellings, most common first. |

---

## 4. `ai_job_postings_share_clean` — OWID, one row per country × year
**Origin licence CC BY-ND 4.0 — private analysis only; do not publish or share this file.**

| Column | Type | Meaning |
|---|---|---|
| `country_name` | text | Country or territory (Hong Kong is a territory). |
| `country_iso3` | ISO-3 | Country code. |
| `year` | integer | 2014–2025. |
| `ai_job_share_pct` | decimal | Share of online job postings needing at least one AI skill (Lightcast taxonomy), **in percent**: 2.5554 = 2.56%. Unchanged from the source. |
| `first_year_in_data` | integer | 2014, 2018 or 2020. |
| `panel_group` | text | "From 2014 (8 countries)", "From 2018 (10 countries)", "From 2020 (4 countries)". |
| `in_panel_2014`, `in_panel_2018`, `in_panel_2020` | yes/no | Fixed country sets for fair trends over time (2014–2025: 8 countries; 2018–2025: 18; 2020–2025: all 22). |
| `yoy_change_pp` | decimal | Change from the previous year, in percentage points. |
| `yoy_ratio` | decimal | Value ÷ previous year's value. |
| `jump_flag` | yes/no | Doubled or more in one year (6 rows). May reflect Lightcast's yearly taxonomy update, not verified. |
| `is_latest_year` | yes/no | Year = 2025. |
| `source_note`, `licence_note` | text | Citation and licence reminder. |
