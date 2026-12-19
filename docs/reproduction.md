# Reproduction guide

How to rebuild the data, database, analysis and Power BI dashboard for **Global AI Job Market & Skills Intelligence** from the public source data. For the results, see the [README](../README.md) and the [case study](../reports/case_study.md).

## Requirements
- Python 3.12 (packages in [`requirements.txt`](../requirements.txt))
- Power BI Desktop (Windows), for the dashboard only

## Pipeline overview
1. **Download and profile.** The data is pinned to a Hugging Face revision, and SHA-256 hashes are kept in [`data/raw/download_manifest.json`](../data/raw/download_manifest.json).
2. **Clean.** Country, work model, job level, experience, salary and skills are standardised; the original values stay next to the clean ones. Salaries are never imputed, and annual and hourly pay are kept apart. Column definitions are in the [data dictionary](../reports/data_dictionary.md).
3. **Classify and deduplicate.** AI postings are classified with keyword rules. Possible duplicates (same employer, title and location) are flagged rather than deleted, and results were compared both with and without them.
4. **Model in SQLite.** A posting fact table, dimension tables, and a posting–skill bridge so each skill counts once per posting.
5. **Analyse in SQL and Python, then build Power BI.** The dashboard reuses the same tables and rules.

**Validation:** 48 data validation checks, 27 SQL-vs-Python checks and 25 dashboard-vs-SQL checks, all passing ([`reports/validation/`](../reports/validation/)).

## Steps
Run from the repository root.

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

## Power BI dashboard
The published PBIP has a placeholder `DataFolder` path (`C:\path\to\global-ai-job-market\data\processed\powerbi\`). Step 11 replaces it with your local path; to use a different folder, edit the parameter in Power BI (Transform data → Edit parameters). Then open `dashboard/AIJobMarket.pbip` in Power BI Desktop and select **Refresh**.

To check the dashboard against SQL, run `python src/12_validate_dashboard.py` while the report is open.
