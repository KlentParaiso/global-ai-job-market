# Global AI Job Market & Skills Intelligence

## Overview
This project measures how much of today's job market is AI work, which skills those jobs ask for, what they advertise in pay, and how open they are to newcomers. It analyses **106,138 estimated distinct job postings** from a June 2026 snapshot collected from employers' hiring systems. The results are presented in a written case study and a four-page Power BI dashboard.

**Tools:** Python (pandas), SQL (SQLite), Power BI (DAX, PBIP), Git

![Market page of the dashboard: AI postings by role family, country and employer](dashboard/screenshots/1_market_overview.png)

## Business problem and objectives
Career changers, training providers and career advisers need to know where AI jobs are, what skills they require, what they pay and how accessible they are. Much public commentary mixes AI engineering roles with ordinary jobs that only mention AI tools, which inflates demand and blurs the skills picture.

This project keeps those two groups apart and answers four questions:
1. How much of the market is AI work, and in which roles, countries and employers?
2. Which skills and skill combinations do AI postings ask for?
3. What do AI postings advertise in salary, by role and level?
4. How open are AI roles to entry-level candidates, and how often are they remote?

## Headline results
| Metric | Value |
|---|---|
| Distinct postings (estimated, possible duplicates excluded) | 106,138 |
| Core AI postings | 1,663 (1.6%) |
| Broad AI only postings | 1,551 (1.5%) |
| Median advertised annual salary: core AI / broad AI only / not AI | $177,350 (n=582) / $163,500 (n=574) / $100,000 (n=15,127) |
| Core AI postings that are intern or entry-level (known level) | 7.7% (not AI: 28.4%) |
| Core AI postings that are fully remote (known work model) | 25% (not AI: 6%) |

**Core AI** postings build AI: the title names AI, or the posting asks for AI-building skills. **Broad AI only** postings ask only for AI use or adjacent AI skills. The two groups never overlap. *n* is the number of postings behind a figure.

## Key findings
**1. AI is a specialist niche in this snapshot.** 1.6% of postings are core AI, and AI/ML engineering titles make up 35% of them.
*Implication:* demand for people who build AI is real but small; most postings that mention AI are not AI engineering jobs.

**2. AI-tool skills appear in business roles.** Broad-AI-only postings sit mainly in sales (23%), engineering (21%) and leadership (20%), and ask for AI tools next to stakeholder and project management.
*Implication:* applied AI skills add value inside existing business careers, not only in technical ones.

**3. Demand is concentrated.** The US holds 50% of core AI postings with a known country (45% of all core AI postings). Ten employers hold 19% of core AI postings (Google 92, Accenture 44).
*Implication:* a few markets and employers shape the picture, so country and employer shares reflect this collection's employer mix.

**4. Python plus production skills.** Python is listed in 46% of core AI postings that list skills. Python + SQL is the top pair (13.6%), and AWS, CI/CD, Kubernetes and MLOps each appear in 8–10%.
*Implication:* employers want people who can put models into production, not only train them.

**5. Higher advertised pay, even at the same level.** At mid level, core AI postings advertise a median of $168,000 vs $97,500 for non-AI postings. 90% of usable annual salaries come from US postings (87% for core AI).
*Implication:* the premium is large, but the figures are US-centred advertised ranges, not actual pay.

**6. Few entry-level openings.** 7.7% of core AI postings with a known level are intern or entry-level, vs 28.4% of non-AI postings. Only 4% of core AI postings that state years of experience ask for 0–1 years.
*Implication:* newcomers should expect an experience gap before landing a core AI role.

**7. More remote work.** AI postings are about four times as likely as non-AI ones to be fully remote (25% vs 6% of postings with a known work model).
*Implication:* AI roles offer more location flexibility, especially in North America.

## Recommendations
These follow the [case study](reports/case_study.md#5-recommendations) and apply only to this snapshot.

| Who | What to do | Based on |
|---|---|---|
| Learners and career changers | Build a Python + SQL + one deployment tool foundation (Docker, CI/CD or AWS) before specialising. | Finding 4 |
| Non-technical professionals | Show applied AI-tool skills inside your current role rather than switching tracks. | Finding 2 |
| Core AI candidates | Plan for the experience gap: use internships, adjacent entry roles (data analyst, software engineer) or annotation and evaluation work, then move into AI. | Finding 6 |
| Remote-first job seekers | Focus on North American AI postings, where about a quarter to a third are fully remote, compared with 8% in India. | Finding 7 |
| Training providers and career advisers | Treat salary figures as US-centred and senior-weighted. Use level-specific medians, and don't quote entry-level AI pay from this data, because n < 30. | Finding 5 |

## Dashboard
Four Power BI pages, saved in PBIP format (a text-based Power BI project) in [`dashboard/`](dashboard/): Market, Skills, Salary and Careers. Each page asks one question, and most chart titles state the result and update with the filters. The Country and Role family filters work on all pages. Groups with fewer than 30 postings are hidden, or marked with * or a note. All 25 dashboard validation checks against SQL pass ([validation results](reports/validation/dashboard_validation_results.csv)).

| Skills | Salary | Careers |
|---|---|---|
| ![Skills page: top skills in AI postings and skills listed together](dashboard/screenshots/2_skills_intelligence.png) | ![Salary page: advertised pay by job level and role family](dashboard/screenshots/3_salary_intelligence.png) | ![Careers page: job levels, years of experience and remote work](dashboard/screenshots/4_career_opportunities.png) |

## Methodology and technology
- **Source data:** job postings that NextGig collected from employers' applicant tracking systems (ATS), the software companies use to publish jobs and manage applicants.
- **Cleaning (Python):** country, work model, job level, experience, salary and skills were standardised, keeping the original values alongside. Salaries are never filled in where missing.
- **AI classification:** keyword rules sort each posting into core AI, broad AI only or not AI.
- **Deduplication:** the same job is sometimes posted more than once. Postings with the same employer, title and location are flagged as possible duplicates and excluded from counts, but not deleted, and results were compared with and without them.
- **Database and analysis (SQL, SQLite, Python):** a small database where each skill counts once per posting, queried for every figure.
- **Dashboard (Power BI):** built from the same tables and rules.
- **Validation:** 48 data checks, 27 SQL-vs-Python checks and 25 dashboard-vs-SQL checks, all passing.

## Documentation and reproduction
- [Case study](reports/case_study.md): full write-up with recommendations
- [EDA findings](reports/eda_findings.md): detailed results with sample sizes
- [Data dictionary](reports/data_dictionary.md): column definitions
- [Validation results](reports/validation/): [data checks](reports/validation/validation_results.csv), [SQL checks](reports/validation/sql_validation_results.csv), [dashboard checks](reports/validation/dashboard_validation_results.csv)
- [Reproduction guide](docs/reproduction.md): pipeline overview, setup steps and Power BI data-path configuration

## Limitations
- **One snapshot.** Nothing here shows growth or decline over time.
- **Not a census.** The data covers employers whose applicant tracking systems NextGig collects (69% US), so results describe this collection, not national labour markets.
- **Estimated counts.** Distinct-posting counts are estimates after excluding possible duplicates.
- **Language-model fields.** NextGig extracted its fields with a language model. Role families come from title keywords and are approximate.
- **Salaries.** Advertised USD ranges (midpoints), not actual pay. Salary is missing for most postings, and the figures are US-centred.
- **Small groups.** Groups with fewer than 30 postings are flagged and should not be compared.
- **Associations only.** Findings show associations, not causes.

## Data and licensing
- **Source:** "Multi-ATS Job Postings Snapshot (June 2026)" by **NextGig** (https://www.nextgig.rocks), via [Hugging Face](https://huggingface.co/datasets/NextGig-Rocks/global-job-postings-multi-ats), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Changes:** cleaned and standardised, AI classification and role families added, and possible duplicates flagged.
- **What this repo publishes:** code, charts and aggregated results, plus two small row-level samples of the NextGig data used to check the AI classification: 290 postings with their review labels (`reports/validation/`) and 60 job titles (`reports/profiling/`). CC BY 4.0 permits sharing these with the attribution and change note above. The full raw data, cleaned files and databases are not redistributed; run the scripts to rebuild them.
- **OWID data:** a second source (Our World in Data / AI Index, origin licence CC BY-ND 4.0) was downloaded and profiled during the project. It is **not used** in the findings or dashboard, and its data and derived outputs are kept out of this repository until its licence is confirmed.

## AI assistance
I built this project with help from an AI coding assistant (Claude). It wrote most of the Python, SQL and PBIP-generation code to my specifications. It also drafted documentation and labelled the 290-posting sample used to estimate the accuracy of the AI classification. I set the questions and analysis rules and reviewed the outputs, and every figure is computed from the data and checked by the validation scripts. A human spot-check of the AI-labelled sample is still pending, so the classification accuracy estimates should be treated as provisional.

---
Klent Paraiso · Data Analyst portfolio project
