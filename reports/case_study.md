# Case study: what does the AI job market ask for?

**Author:** Klent Paraiso · **Data:** NextGig multi-ATS job postings snapshot, June 2026 (CC BY 4.0)
**Tools:** Python (pandas), SQLite, SQL, Power BI (DAX)

## 1. Business problem
Career changers, training providers and career advisers need to know where AI jobs are, what skills they ask for, what they pay, and how accessible they are to newcomers. Most commentary mixes "AI engineering" roles with ordinary jobs that only mention AI tools. That inflates demand and blurs the skills picture.

**Questions:**
1. How much of the market is AI work, and in which roles, countries and employers?
2. Which skills and skill combinations do AI postings ask for?
3. What do AI postings advertise in salary, by role and level?
4. How open are AI roles to entry-level candidates, and how often are they remote?

## 2. Data
- **Source:** 112,816 job postings from 23 applicant tracking systems, collected around June 2026 and structured by NextGig with a language model. Downloaded from Hugging Face at a pinned revision, with SHA-256 hashes recorded.
- **Scope:** one snapshot, 69% US and not a labour-market census. Results describe this collection of postings only.
- **Distinct postings (estimated):** 106,138, after excluding 6,678 rows flagged as possible duplicates. The flag is a rule-based estimate, not a confirmed match.

## 3. Method
1. **Profiling and cleaning (Python).**
   - Original values are kept next to the standardised ones (country, work model, job level, years of experience, salary, skills).
   - Annual and hourly salaries are kept separate, and salaries are never imputed.
   - 48 validation checks pass.
2. **AI classification.** Two groups that are never mixed:
   - **Core AI:** the title names AI, or the posting asks for skills to *build* AI.
   - **Broad AI only:** the posting asks only for AI *use* or adjacent AI skills.
3. **SQLite model.**
   - Posting fact table plus company, country and skill dimensions.
   - A posting–skill bridge counted once per posting, so skills are never double counted.
   - Views for demand, geography, skills, salaries, experience and remote work. 27 checks against Python pass.
4. **Exploratory analysis.**
   - SQL queries, with medians computed in Python.
   - Every figure shows n. Groups under 30 are flagged.
   - Results were compared with and without possible duplicates.
5. **Power BI dashboard.**
   - Four pages built as a PBIP project from the same tables and role rules.
   - Every dashboard KPI was checked against SQL: 25 of 25 checks pass.

## 4. Key findings
| # | Finding | Evidence |
|---|---|---|
| 1 | **AI is a specialist niche in this snapshot.** | 1.6% of distinct postings are core AI (1,663) and another 1.5% are broad AI only (1,551). |
| 2 | **Core AI is engineering work; AI-tool skills have spread into business roles.** | AI/ML engineering titles are 35% of core AI. Broad-AI-only postings sit in sales (23%), engineering (21%) and leadership (20%). |
| 3 | **Demand is concentrated.** | The US holds 50% of core AI postings with a known country (45% of all core AI postings). Ten employers hold 19% of core AI postings (Google 92, Accenture 44). |
| 4 | **Python plus production skills, not modelling alone.** | Python appears in 46% of core AI postings that list skills, and Python + SQL is the top pair (13.6%). AWS, CI/CD, Kubernetes and MLOps each appear in 8–10%. |
| 5 | **AI postings advertise much higher pay, even within the same level.** | Median advertised annual salary: core AI $177,350 (n=582), broad AI only $163,500 (n=574), not AI $100,000 (n=15,127). Mid level: $168,000 vs $97,500. 90% of usable salaries are from US postings (87% for core AI). |
| 6 | **Entry-level AI openings are scarce.** | 7.7% of core AI postings with a known level are intern or entry-level, vs 28.4% of non-AI postings. Only 4% of those stating years ask for 0–1. |
| 7 | **AI postings are about four times as likely to be fully remote.** | 25% of core AI postings (known work model) are fully remote, vs 6% of non-AI. Within software and data engineering titles: AI-related 35% vs non-AI 15%. "Worldwide" eligibility is a separate label and also appears on on-site jobs. |

## 5. Recommendations
1. **Learners:** build a Python + SQL + one deployment tool foundation (Docker, CI/CD or AWS) before specialising (finding 4).
2. **Non-technical professionals:** show applied AI-tool skills inside your current role rather than switching tracks (finding 2).
3. **Core AI candidates:** plan for the experience gap. Use internships, adjacent entry roles (data analyst, software engineer) or annotation and evaluation work, then move into AI (finding 6).
4. **Remote-first job seekers:** focus on North American AI postings. About a quarter to a third of them are fully remote, compared with 8% in India (finding 7).
5. **Salary benchmarking:** treat figures as US-centred and senior-weighted. Use level-specific medians, and don't quote entry-level AI pay from this data, because n < 30 (finding 5).

## 6. Limitations
- **One snapshot.** There is no time dimension, so nothing here shows growth or decline.
- **Collection, not census.** The postings come from employers whose applicant tracking systems NextGig collects, so country shares reflect the employer mix.
- **LLM-extracted fields.** NextGig's fields were extracted by a language model. The AI classification was tested on a labelled sample of 290 postings; a human check of those labels is still pending. Role families come from title keywords and are approximate.
- **Salaries.** These are advertised USD ranges (midpoints), not actual pay. 65% of core AI postings show no usable annual salary, and non-USD salaries are excluded.
- **Associations, not causes.** For example, the pay gap may partly reflect which employers post AI roles and US pay-transparency laws.
- **Unknown fields.** The work model is unknown for 25% of core AI postings, and the job level for 11%.

## 7. Attribution
"Multi-ATS Job Postings Snapshot (June 2026)" by NextGig (https://www.nextgig.rocks), via Hugging Face, licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).
**Changes:** cleaned and standardised (country, work model, level, dates, salary and skills), AI classification and role families added, and duplicates flagged. Only aggregated results are published here; the raw data is not redistributed.
