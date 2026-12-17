-- =============================================================================
-- Phase 4 - Exploratory analysis queries (NextGig only; OWID is not used here).
-- Run by src/09_eda.py. Each query starts with "-- name: <query_name>".
-- All counts use distinct postings (v_posting_distinct) unless the query says otherwise.
-- One June 2026 snapshot: results describe this snapshot, not a trend over time.
-- =============================================================================

-- name: create_role_family
-- Role family from the job title (TEMP view: nothing is written to the database).
-- Titles are lowercased and punctuation becomes spaces, so ' ai ' matches "AI/ML Engineer"
-- and "Engineer - AI" but not "maintenance". The first matching rule wins.
CREATE TEMP VIEW v_role_family AS
WITH t AS (
    SELECT posting_id,
           ' ' || lower(replace(replace(replace(replace(replace(replace(replace(replace(replace(
               title, '/', ' '), ',', ' '), '-', ' '), '(', ' '), ')', ' '), '|', ' '), ':', ' '),
               '&', ' '), '.', ' ')) || ' ' AS t
    FROM fact_posting
),
f AS (
    SELECT posting_id, t,
           (t LIKE '%engineer%' OR t LIKE '%developer%' OR t LIKE '%architect%' OR t LIKE '%programmer%'
            OR t LIKE '%devops%' OR t LIKE '%ingénieur%' OR t LIKE '%ingeniero%' OR t LIKE '%entwickler%') AS eng,
           (t LIKE '% ai %' OR t LIKE '% ml %' OR t LIKE '% aiml %' OR t LIKE '%machine learning%'
            OR t LIKE '% llm%' OR t LIKE '%genai%' OR t LIKE '%generative%' OR t LIKE '%deep learning%'
            OR t LIKE '%computer vision%' OR t LIKE '% nlp %' OR t LIKE '%mlops%' OR t LIKE '%agentic%'
            OR t LIKE '%artificial intelligence%' OR t LIKE '%intelligence artificielle%'
            OR t LIKE '% ia %' OR t LIKE '% ki %') AS ai
    FROM t
)
SELECT posting_id,
       CASE
         WHEN t LIKE '%annotat%' OR t LIKE '%ai training%' OR t LIKE '%ai trainer%' OR t LIKE '%evaluator%'
              OR t LIKE '% rater %' OR t LIKE '%tutor%' OR t LIKE '%labeling%' OR t LIKE '%labelling%'
              THEN 'AI training & annotation'
         WHEN eng AND ai THEN 'AI/ML engineering'
         WHEN t LIKE '%data scien%' OR t LIKE '%analyst%' OR t LIKE '%analytics%' OR t LIKE '%statistic%'
              THEN 'Data science & analytics'
         WHEN t LIKE '%research%' OR t LIKE '%scientist%' THEN 'Research & science'
         WHEN eng THEN 'Software & data engineering'
         WHEN t LIKE '%product manager%' OR t LIKE '%product owner%' OR t LIKE '%program manager%'
              OR t LIKE '%programme manager%' OR t LIKE '%project manager%' OR t LIKE '%product lead%'
              THEN 'Product, program & project mgmt'
         WHEN t LIKE '%sales%' OR t LIKE '%account%' OR t LIKE '%go to market%' OR t LIKE '%business development%'
              OR t LIKE '%solution%' OR t LIKE '%customer%' OR t LIKE '%consult%' OR t LIKE '%marketing%'
              OR t LIKE '%partner%' THEN 'Sales, solutions & marketing'
         WHEN t LIKE '%director%' OR t LIKE '%head of%' OR t LIKE '% vp %' OR t LIKE '%vice president%'
              OR t LIKE '%chief%' OR t LIKE '%manager%' OR t LIKE '% lead %' OR t LIKE '%president%'
              THEN 'Leadership & management'
         ELSE 'Other roles'
       END AS role_family
FROM f;

-- name: duplicate_comparison
-- Key metrics with all rows vs excluding possible duplicates.
WITH pop AS (
    SELECT 'All rows' AS population, * FROM fact_posting
    UNION ALL
    SELECT 'Excluding possible duplicates', * FROM v_posting_distinct
),
seg AS (
    SELECT population, ai_category AS segment, * FROM pop
    UNION ALL
    SELECT population, 'Broad AI (incl. core)', * FROM pop WHERE is_ai_broad = 1
    UNION ALL
    SELECT population, 'All postings', * FROM pop
)
SELECT population, segment,
       COUNT(*)                                                         AS postings,
       ROUND(100.0 * SUM(work_model = 'Remote') / SUM(work_model IS NOT NULL), 1)   AS remote_pct_of_known,
       ROUND(100.0 * SUM(job_level IN ('Intern', 'Entry')) / SUM(job_level IS NOT NULL), 1) AS entry_pct_of_known,
       SUM(salary_status = 'valid_usd_annual' AND salary_mid IS NOT NULL) AS annual_salary_n
FROM seg
GROUP BY population, segment;

-- name: duplicate_salary_rows
-- Row-level annual midpoints for both populations (medians computed in Python).
SELECT 'All rows' AS population, ai_category, is_ai_broad, salary_mid FROM fact_posting
WHERE salary_status = 'valid_usd_annual' AND salary_mid IS NOT NULL
UNION ALL
SELECT 'Excluding possible duplicates', ai_category, is_ai_broad, salary_mid FROM v_posting_distinct
WHERE salary_status = 'valid_usd_annual' AND salary_mid IS NOT NULL;

-- name: coverage
-- Missing-data rates per segment (share of distinct postings WITHOUT a usable value).
SELECT s.segment,
       COUNT(*)                                                        AS postings,
       ROUND(100.0 * SUM(p.country_iso3 IS NULL) / COUNT(*), 1)        AS country_missing_pct,
       ROUND(100.0 * SUM(p.work_model IS NULL) / COUNT(*), 1)          AS work_model_missing_pct,
       ROUND(100.0 * SUM(p.job_level IS NULL) / COUNT(*), 1)           AS job_level_missing_pct,
       ROUND(100.0 * SUM(p.years_experience_min IS NULL) / COUNT(*), 1) AS years_missing_pct,
       ROUND(100.0 * SUM(p.skills_count = 0) / COUNT(*), 1)            AS skills_missing_pct,
       ROUND(100.0 * SUM(NOT (p.salary_status = 'valid_usd_annual' AND p.salary_mid IS NOT NULL)) / COUNT(*), 1)
                                                                       AS annual_usd_midpoint_missing_pct,
       ROUND(100.0 * SUM(p.salary_status NOT IN ('valid_usd_annual', 'valid_usd_hourly')) / COUNT(*), 1)
                                                                       AS any_valid_usd_salary_missing_pct
FROM v_posting_segment s
JOIN fact_posting p USING (posting_id)
GROUP BY s.segment;

-- name: roles
-- Role family mix inside each AI population (core and broad-only kept separate).
SELECT p.ai_category AS segment,
       r.role_family,
       COUNT(*) AS postings,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY p.ai_category), 1) AS pct_of_segment,
       COUNT(*) < 30 AS small_sample
FROM v_posting_distinct p
JOIN v_role_family r USING (posting_id)
WHERE p.is_ai_broad = 1
GROUP BY p.ai_category, r.role_family;

-- name: countries
-- Countries ranked by core AI postings (unknown country kept as its own row).
SELECT country_iso3, country_name, postings, core_ai_postings, broad_ai_postings,
       broad_ai_postings - core_ai_postings AS broad_only_postings,
       core_ai_share_pct, broad_ai_share_pct, small_ai_sample,
       RANK() OVER (ORDER BY core_ai_postings DESC) AS core_rank
FROM v_geography
ORDER BY core_ai_postings DESC;

-- name: companies
-- Employers ranked by core AI postings, with cumulative share of all core AI postings.
SELECT company_name, postings, core_ai_postings, broad_ai_postings,
       ROUND(100.0 * core_ai_postings / postings, 1) AS core_pct_of_company_postings,
       ROUND(100.0 * SUM(core_ai_postings) OVER (ORDER BY core_ai_postings DESC, company_name
                                                 ROWS UNBOUNDED PRECEDING)
             / SUM(core_ai_postings) OVER (), 1) AS cumulative_core_share_pct,
       COUNT(*) OVER () AS companies_with_ai
FROM v_company_ai_demand
ORDER BY core_ai_postings DESC, company_name;

-- name: skills
-- Top 25 skills per AI segment, with the same skill's share among all postings (lift).
SELECT v.segment, v.skill_rank, v.skill_name, v.skill_ai_type, v.postings, v.pct_of_segment,
       a.pct_of_segment AS pct_of_all_postings,
       ROUND(v.pct_of_segment / a.pct_of_segment, 1) AS lift_vs_all
FROM v_skill_demand v
JOIN v_skill_demand a ON a.skill_id = v.skill_id AND a.segment = 'All postings'
WHERE v.segment IN ('Core AI', 'Broad AI only') AND v.skill_rank <= 25
ORDER BY v.segment, v.skill_rank;

-- name: skill_pairs
-- Skill combinations: pairs listed together in the same core AI posting.
-- x.skill_id < y.skill_id counts each pair once per posting.
WITH core AS (
    SELECT b.posting_id, b.skill_id
    FROM bridge_posting_skill b JOIN v_posting_distinct p USING (posting_id)
    WHERE p.is_ai_core = 1
),
n AS (SELECT COUNT(DISTINCT posting_id) AS n FROM core)
SELECT s1.skill_name AS skill_a, s2.skill_name AS skill_b,
       COUNT(*) AS postings,
       ROUND(100.0 * COUNT(*) / (SELECT n FROM n), 1) AS pct_of_core_with_skills,
       (SELECT n FROM n) AS core_with_skills
FROM core x
JOIN core y ON y.posting_id = x.posting_id AND x.skill_id < y.skill_id
JOIN dim_skill s1 ON s1.skill_id = x.skill_id
JOIN dim_skill s2 ON s2.skill_id = y.skill_id
GROUP BY x.skill_id, y.skill_id
ORDER BY postings DESC
LIMIT 20;

-- name: salary_by_level
-- Annual USD medians by job level (reuses v_salary_summary).
SELECT segment, job_level, postings_with_range, p25_mid, median_mid, p75_mid, small_sample
FROM v_salary_summary
WHERE salary_period = 'year' AND segment IN ('Core AI', 'Broad AI only', 'Not AI')
ORDER BY segment, job_level;

-- name: salary_rows
-- Valid annual USD midpoints with role family and level (medians by role in Python).
SELECT v.posting_id, v.ai_category, v.job_level, v.country_iso3, v.salary_mid, r.role_family
FROM v_salary_postings v
JOIN v_role_family r USING (posting_id)
WHERE v.salary_period = 'year' AND v.salary_mid IS NOT NULL;

-- name: experience
SELECT segment, dimension, value, postings, pct_of_all, pct_of_known
FROM v_experience_mix
WHERE segment IN ('Core AI', 'Broad AI only', 'Not AI')
ORDER BY segment, dimension, sort_order;

-- name: entry_level_roles
-- Entry-level (Intern or Entry) AI postings: what roles, and how many are remote.
SELECT p.ai_category AS segment, r.role_family,
       COUNT(*) AS entry_postings,
       SUM(p.work_model = 'Remote') AS remote,
       SUM(p.work_model IS NOT NULL) AS work_model_known
FROM v_posting_distinct p
JOIN v_role_family r USING (posting_id)
WHERE p.is_ai_broad = 1 AND p.job_level IN ('Intern', 'Entry')
GROUP BY p.ai_category, r.role_family
ORDER BY p.ai_category, entry_postings DESC;

-- name: within_role
-- Same role family, AI vs not AI: separates the "AI effect" from the role mix.
SELECT r.role_family,
       CASE WHEN p.is_ai_broad = 1 THEN 'Broad AI (incl. core)' ELSE 'Not AI' END AS segment,
       COUNT(*) AS postings,
       SUM(p.work_model IS NOT NULL) AS work_model_known,
       ROUND(100.0 * SUM(p.work_model = 'Remote') / NULLIF(SUM(p.work_model IS NOT NULL), 0), 1) AS remote_pct_of_known,
       SUM(p.job_level IS NOT NULL) AS level_known,
       ROUND(100.0 * SUM(p.job_level IN ('Intern', 'Entry')) / NULLIF(SUM(p.job_level IS NOT NULL), 0), 1) AS entry_pct_of_known
FROM v_posting_distinct p
JOIN v_role_family r USING (posting_id)
GROUP BY r.role_family, segment
ORDER BY r.role_family, segment;

-- name: remote
SELECT segment, work_model, postings, pct_of_all, pct_of_known
FROM v_remote_work
WHERE segment IN ('Core AI', 'Broad AI only', 'Not AI')
ORDER BY segment, work_model;

-- name: remote_by_country
-- Remote share among postings with a known work model, top countries (all postings vs broad AI).
SELECT p.country_iso3,
       SUM(p.work_model IS NOT NULL) AS known_all,
       ROUND(100.0 * SUM(p.work_model = 'Remote') / SUM(p.work_model IS NOT NULL), 1) AS remote_pct_all,
       SUM(p.is_ai_broad = 1 AND p.work_model IS NOT NULL) AS known_broad_ai,
       ROUND(100.0 * SUM(p.is_ai_broad = 1 AND p.work_model = 'Remote')
             / NULLIF(SUM(p.is_ai_broad = 1 AND p.work_model IS NOT NULL), 0), 1) AS remote_pct_broad_ai
FROM v_posting_distinct p
WHERE p.country_iso3 IS NOT NULL
GROUP BY p.country_iso3
HAVING SUM(p.work_model IS NOT NULL) >= 300
ORDER BY known_all DESC
LIMIT 12;
