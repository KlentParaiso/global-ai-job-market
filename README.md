# Global AI Job Market & Skills Intelligence

How much of the job market is AI work, what skills it asks for, what it pays, and how open it is to newcomers. The analysis covers **106,138 estimated distinct job postings** from a June 2026 multi-ATS snapshot.

**Tools:** Python (pandas) · SQL (SQLite) · Power BI (DAX, PBIP) · Git

![Market Overview](dashboard/screenshots/1_market_overview.png)

## Headline KPIs
| Metric | Value |
|---|---|
| Distinct postings (estimated, possible duplicates excluded) | 106,138 |
| Core AI postings | 1,663 (1.6%) |
| Broad AI only postings | 1,551 (1.5%) |
| Median advertised annual salary: core AI / broad AI only / not AI | $177K / $164K / $100K |
| Core AI postings that are intern or entry-level (known level) | 7.7% (not AI: 28.4%) |
| Core AI postings that are fully remote (known work model) | 25% (not AI: 6%) |

**Core AI** postings build AI: the title names AI, or the posting asks for AI-building skills. **Broad AI only** postings ask only for AI use or adjacent AI skills. The two groups never overlap.

## Key findings
1. **AI is a specialist niche in this snapshot.** 1.6% of postings are core AI. AI/ML engineering titles make up 35% of them.
2. **AI-tool skills appear in business roles.** Broad-AI-only postings sit mainly in sales, leadership and engineering, and ask for AI tools next to stakeholder and project management.
3. **Python plus production skills.** Python is listed in 46% of core AI postings that list skills. Python + SQL is the top pair (13.6%), and AWS, CI/CD, Kubernetes and MLOps each appear in 8–10%.
4. **Higher advertised pay, even at the same level.** At mid level, core AI postings advertise $168,000 vs $97,500 for non-AI postings. 90% of usable annual salaries come from US postings (88% for core AI).
5. **Few entry-level openings, more remote work.** Only 4% of core AI postings that state years of experience ask for 0–1 years. AI postings are about four times as likely as non-AI ones to be fully remote.

The full write-up, with recommendations, is in the **[case study](reports/case_study.md)**. Detailed results with sample sizes are in **[EDA findings](reports/eda_findings.md)**.

## Dashboard
Four Power BI pages, saved in PBIP format in [`dashboard/`](dashboard/): Market Overview, Skills Intelligence, Salary Intelligence and Career Opportunities. Each page has synced Country and Role family filters. Groups with fewer than 30 postings are hidden or marked ⚠. All 25 dashboard validation checks against SQL pass ([validation](reports/validation/dashboard_validation_results.csv)).

| Skills Intelligence | Salary Intelligence | Career Opportunities |
|---|---|---|
| ![Skills](dashboard/screenshots/2_skills_intelligence.png) | ![Salary](dashboard/screenshots/3_salary_intelligence.png) | ![Career](dashboard/screenshots/4_career_opportunities.png) |

## Method
1. **Download and profile.** The data is pinned to a Hugging Face revision, and SHA-256 hashes are kept in [`data/raw/download_manifest.json`](data/raw/download_manifest.json).
2. **Clean.** Country, work model, job level, experience, salary and skills are standardised; the original values stay next to the clean ones. Salaries are never imputed, and annual and hourly pay are kept apart.
3. **Classify and deduplicate.** AI postings are classified with keyword rules. Possible duplicates (same employer, title and location) are flagged rather than deleted, and results were compared both with and without them.
4. **Model in SQLite.** A posting fact table, dimension tables, and a posting–skill bridge so each skill counts once per posting.
5. **Analyse in SQL and Python, then build Power BI.** The dashboard reuses the same tables and rules.

**Validation:** 48 data validation checks, 27 SQL-vs-Python checks and 25 dashboard-vs-SQL checks, all passing ([`reports/validation/`](reports/validation/)). Column definitions are in the [data dictionary](reports/data_dictionary.md).

## Limitations
- **One snapshot.** Nothing here shows growth or decline over time.
- **Not a census.** The data covers employers whose applicant tracking systems NextGig collects (69% US), so results describe this collection, not national labour markets.
- **Estimated counts.** Distinct-posting counts are estimates after excluding possible duplicates.
- **Language-model fields.** NextGig extracted its fields with a language model. Role families come from title keywords and are approximate.
- **Salaries.** Advertised USD ranges (midpoints), not actual pay. Salary is missing for most postings, and the figures are US-centred.
- **Associations only.** Findings show associations, not causes.

## Reproduce
Requires Python 3.12 and Power BI Desktop (Windows) for the dashboard.
```powershell
pip install -r requirements.txt
python src/01_download_data.py      # downloads raw data into data/raw/ (not stored in this repo)
python src/02_profile_data.py
python src/03_clean_nextgig.py
python src/04_clean_owid.py         # OWID stays local (gitignored); later validation steps expect it
python src/05_sample_ai_review.py
python src/06_validate.py
python src/07_build_database.py     # builds data/processed/nextgig.sqlite
python src/08_validate_sql.py
python src/09_eda.py
python src/10_export_powerbi.py     # writes data/processed/powerbi/*.csv
python src/11_build_pbip.py         # sets DataFolder to this clone's data\processed\powerbi\ folder
```
The published PBIP has a placeholder `DataFolder` path (`C:\path\to\global-ai-job-market\data\processed\powerbi\`). Step 11 replaces it with your local path; to use a different folder, edit the parameter in Power BI (Transform data → Edit parameters). Then open `dashboard/AIJobMarket.pbip` in Power BI Desktop and select **Refresh**. To check the dashboard against SQL, run `python src/12_validate_dashboard.py` while the report is open.

## Data and licensing
- **Source:** "Multi-ATS Job Postings Snapshot (June 2026)" by **NextGig** (https://www.nextgig.rocks), via [Hugging Face](https://huggingface.co/datasets/NextGig-Rocks/global-job-postings-multi-ats), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Changes:** cleaned and standardised, AI classification and role families added, and possible duplicates flagged.
- **What this repo publishes:** code, charts and aggregated results, plus two small row-level samples of the NextGig data used to check the AI classification: 290 postings with their review labels (`reports/validation/`) and 60 job titles (`reports/profiling/`). CC BY 4.0 permits sharing these with the attribution and change note above. The full raw data, cleaned files and databases are not redistributed; run the scripts to rebuild them.
- **OWID data:** a second source (Our World in Data / AI Index, origin licence CC BY-ND 4.0) was downloaded and profiled during the project. It is **not used** in the findings or dashboard, and its data and derived outputs are kept out of this repository until its licence is confirmed.

## AI assistance
I built this project with help from an AI coding assistant (Claude). It wrote most of the Python, SQL and PBIP-generation code to my specifications. It also drafted documentation and labelled the 290-posting sample used to estimate the accuracy of the AI classification. I set the questions and analysis rules and reviewed the outputs, and every figure is computed from the data and checked by the validation scripts. A human spot-check of the AI-labelled sample is still pending, so the classification accuracy estimates should be treated as provisional.

---
Klent Paraiso · Data Analyst portfolio project
