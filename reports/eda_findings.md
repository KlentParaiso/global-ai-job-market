# AI Job Market — Exploratory Findings

**Project:** Global AI Job Market & Skills Intelligence · **Author:** Klent Paraiso · **Date:** 17 December 2026
**Data:** NextGig multi-ATS job postings snapshot, June 2026 (CC BY 4.0). OWID data is not used here; it stays private until its licence is confirmed.
**Reproduce:** `python src/09_eda.py` (queries in `sql/eda_queries.sql`; result tables in `reports/eda/tables/`; charts in `reports/eda/figures/`).

## How to read these results
- **One snapshot.** Every figure describes postings collected around June 2026. Nothing here shows growth or decline over time.
- **Not a census.** The snapshot covers the employers whose applicant tracking systems NextGig collects (69% US). Shares describe this collection, not national labour markets.
- **Two AI groups, never mixed:**
  - **Core AI:** the title names AI, or the posting asks for skills to *build* AI.
  - **Broad AI only:** the posting asks only for AI *use* or other AI skills.
  - "Broad AI (incl. core)" is used only where it is labelled.
- **Distinct postings (estimated).** Counts are estimates of unique postings after excluding rows flagged as possible duplicates, unless stated otherwise. The duplicate flag is a rule-based estimate, not a confirmed match. **n** is the number of postings behind each figure. Groups with **fewer than 30** postings are marked *(n<30)* and should not be compared.
- **Role family** is a simple keyword grouping of job titles, done in SQL. It is approximate: about a tenth of core AI titles fall into "Other roles".

### Sample sizes and missing data (distinct postings)
| | Postings | No country | No work model | No job level | No years of experience | No skills | No annual USD salary midpoint |
|---|---|---|---|---|---|---|---|
| Core AI | 1,663 | 9.3% | 24.8% | 10.8% | 22.5% | 9.0% | 65.0% |
| Broad AI only | 1,551 | 9.0% | 17.8% | 11.6% | 18.9% | 0.0%* | 63.0% |
| Not AI | 102,924 | 4.6% | 21.9% | 37.5% | 57.0% | 28.9% | 85.3% |

\* Broad-only postings are defined by their skills, so all of them have skills.

### With and without possible duplicates
| | All rows | Excluding duplicates | Change |
|---|---|---|---|
| All postings | 112,816 | 106,138 | −5.9% |
| Core AI | 1,862 | 1,663 | **−10.7%** |
| Broad AI only | 1,650 | 1,551 | −6.0% |
| Core AI: median annual salary | $174,700 | $177,350 | +1.5% |
| Core AI: remote (% of known) | 25.1% | 25.3% | ≈ |
| Core AI: entry-level (% of known) | 8.0% | 7.7% | ≈ |

Duplicates hit core AI almost twice as hard as other postings, mostly because one employer repeats its listings: Accenture has 111 core AI rows, but only 44 are distinct. **Counts and employer rankings change; shares and medians barely move.** The conclusions below hold either way.

---

## Findings

### 1. AI is a specialist niche in this snapshot: 1.6% of postings are core AI and 3.0% are AI-related
- 1,663 of 106,138 distinct postings are core AI.
- Another 1,551 are broad AI only, for 3,214 AI-related postings in total.
- The Phase 2 review found that missed and wrongly included core AI postings roughly cancel out, so the core count is close to its estimated true size. The broad AI count is a lower bound: about 14% of broad AI postings are missed.
- The NextGig and OWID/Lightcast AI shares use different definitions and should not be compared.

### 2. Core AI jobs are mostly engineering; "AI-only" requirements have spread into business roles (fig 1)
- **Core AI** postings (n=1,663) by role family:
  - AI/ML engineering titles: 35% (578)
  - Software & data engineering: 15% (252)
  - Data science & analytics: 12% (205)
- **Broad-AI-only** postings (n=1,551) are spread evenly across:
  - Sales, solutions & marketing: 23%
  - Software & data engineering: 21%
  - Leadership & management: 20%
  - Other roles: 21%
- Their top skills are **AI tools (22%)**, AI integration (11%) and AI automation (7%), alongside stakeholder management (11%) and project management (10%).
- This suggests AI shows up in two ways in this snapshot: as a specialist engineering job, and as a tool skill added to ordinary business roles.
- AI training and annotation jobs are rare: 21 core AI postings *(n<30)*.

### 3. Demand is concentrated in a few countries and employers (fig 2, fig 6)
- **Countries:**
  - **United States:** 751 core AI postings, or 50% of core AI postings that have a known country.
  - **India:** 225 postings. Its share of postings that are core AI is the highest of any large country, at **6.5%** vs 1.0% for the US. Accenture alone accounts for 38 of India's 225.
  - **Singapore:** 9.0% *(n=34)*.
  - Only **6 countries have 30 or more core AI postings**, and 154 core AI postings (9%) have no country.
- **Employers:** 1,455 employers posted at least one AI-related role. The **top 10 hold 19% of core AI postings**:
  - Google: 92, which is 26% of its own postings in the snapshot.
  - Accenture: 44.
  - JPMorgan Chase: 35.
  - Bright Vision Technologies: 34 (61 before removing duplicates).
- Country shares mostly reflect *which employers* NextGig collects in each country, not how much of each country's job market is AI.

### 4. Core AI asks for Python plus production engineering, not only modelling (fig 3)
Among the 1,514 core AI postings that list skills:

| Skill | Share of core AI postings | vs. all postings |
|---|---|---|
| Python | 46% | 15× |
| Machine learning | 17% | 51× |
| SQL | 15% | 7× |
| Generative AI | 13% | 51× |
| LLMs | 10% | — |
| AWS | 10% | — |
| CI/CD | 10% | — |
| Kubernetes | 8% | — |
| MLOps | 8% | — |
| PyTorch | 7% | — |

**Most common skill pairs:**

| Pair | Share of core AI postings |
|---|---|
| Python + SQL | 13.6% |
| Python + Machine learning | 11.6% |
| Python + LLM | 7.3% |
| Python + AWS | 6.3% |
| Python + PyTorch | 6.3% |
| Python + MLOps | 5.7% |
| Python + Kubernetes | 5.2% |
| PyTorch + TensorFlow | 4.4% |
| Kubernetes + Docker | 3.7% |

Deployment skills (AWS, CI/CD, Kubernetes, MLOps) appear about as often as modelling frameworks. Employers in this snapshot seem to want people who can ship AI systems, not only build models.

### 5. AI postings advertise much higher pay, even within the same role family and level (fig 4)
**Median advertised annual pay (USD midpoint):**

| Group | Median | n | US-only median |
|---|---|---|---|
| Core AI | **$177,350** | 582 | $180,000 |
| Broad AI only | **$163,500** | 574 | $167,500 |
| Not AI | **$100,000** | 15,127 | $100,000 |

90% of all usable annual salaries in the snapshot come from US postings (87% for core AI, 85% for broad AI only). The gap is still there within the same role family and level:

| Within the same… | Core AI | Not AI |
|---|---|---|
| Software & data engineering titles | $163,500 (n=117) | $132,575 (n=2,132), about 23% lower |
| Data science & analytics titles | $162,110 (n=65) | $97,620 (n=890) |
| Mid level | $168,000 (n=261) | $97,500 (n=7,816) |
| Senior level | $184,875 (n=216) | $149,500 (n=2,513) |

**Cautions:**
- 65% of core AI postings show no usable annual salary.
- These are advertised ranges, not actual pay.
- The gap may partly reflect *who* posts AI roles (large tech and finance firms, US states that require salary ranges). It doesn't show that AI skills *cause* higher pay.
- Entry-level and intern AI salaries rest on 5 and 3 postings *(n<30)*, so they are not reported as findings.

### 6. Entry-level AI openings are scarce (fig 5)
- **Share of postings (with a known level) that are intern or entry-level:**
  - Core AI: **7.7%** (114 postings: 65 internships, 49 entry-level)
  - Broad AI only: 5.5% (76)
  - Not AI: **28.4%**
- **Same role family only** (software & data engineering titles): AI 3.7% vs not AI 7.3%.
- **Years of experience:** only **4%** of core AI postings that state years ask for 0–1 years, and 53% ask for 5–9 years.
- **Where the entry-level core AI openings are:**
  - Mostly AI/ML engineering (42) and internships.
  - 9 are AI training and annotation jobs, and all 8 with a known work model are remote *(n<30)*.

### 7. AI postings are about four times as likely to be fully remote (fig 5)
- **Share of postings (with a known work model) that are fully remote:**
  - Core AI: **25%** (316 postings)
  - Broad AI only: **28%** (360)
  - Not AI: **6%**
- **Same role family only** (software & data engineering titles): AI 35% vs not AI 15%. Part of the gap is the role mix, but not all of it.
- **Checked against one employer:** one company is literally named "Remote" and posts the same role for many countries. Excluding it, core AI is still 24% remote.
- **By country** (broad AI, known work model):
  - US: 23% remote (n=1,192)
  - Canada: 33% (n=113)
  - India: **8%** (n=238)

  Remote AI work in this snapshot is concentrated in North America.
- **Unknown work model:** 25% of core AI postings, so these shares could change if the missing values are not random.

---

## Recommendations
Written for people deciding what to learn or offer (career changers, training providers, career advisers), and grounded in the findings above.

1. **Build a "Python + SQL + one cloud/deployment tool" foundation before specialising** (finding 4). Python appears in nearly half of core AI postings, and it anchors every top skill pair. A portfolio project that deploys a model (Docker, CI/CD, AWS) matches more postings than one that only trains a model.
2. **Non-technical professionals should show applied AI-tool skills inside their existing role, rather than switch tracks** (finding 2). Broad-AI-only postings are business roles that ask for AI tools, AI integration and automation next to stakeholder and project management. They carry a median of $163,500 (mostly US postings).
3. **Plan for an experience gap when targeting core AI** (finding 6). Entry-level openings are about a quarter as common as elsewhere. The realistic route is internships, adjacent entry roles (data analyst, software engineer) or annotation and evaluation work, then a move into AI once 2–5 years of experience are reached.
4. **Remote-first job seekers should focus on North American AI postings** (finding 7), where about a quarter to a third are fully remote, compared with 8% in India.
5. **Treat salary benchmarks as US-centred and senior-weighted** (finding 5). Use the level-specific medians, not the overall AI median, and don't quote entry-level AI pay from this data (n<30).
6. **In the dashboard (next phase):**
   - Always show n and missing-data rates next to shares.
   - Default to "excluding duplicates".
   - Keep core and broad-only AI as separate filters.
   - Suppress or grey out any group with n<30.

## Limitations
- One collection of postings from selected applicant tracking systems. It is US-heavy, has no time dimension and is not representative of any country.
- Fields were extracted by a language model. The AI classification was reviewed by an AI assistant and is awaiting a human spot-check. Role families come from title keywords.
- Salary is advertised, USD only, and missing for most postings. Non-USD salaries are excluded by design.
- All findings show associations, not causes.
- Publishing: the NextGig dataset is CC BY 4.0 (Hugging Face card); the nextgig.rocks Terms of Service (updated 1 Dec 2025) govern use of the website, not the dataset. OWID-derived results stay private.
