-- =============================================================================
-- NextGig analytical views.
-- Counting rule: every view counts DISTINCT postings, i.e. rows NOT flagged as possible
-- duplicates (v_posting_distinct). v_job_demand also shows the all-rows count so the
-- effect of the duplicate flag stays visible.
-- Segments (v_posting_segment): 'All postings', 'Core AI', 'Broad AI only', 'Not AI',
-- 'Broad AI (incl. core)'. A posting appears at most once per segment, so sums inside one
-- segment never double count. Do NOT add segments together ('Broad AI (incl. core)'
-- overlaps 'Core AI' and 'Broad AI only').
-- Percentages describe this June 2026 snapshot only - not a labour-market census, and not
-- comparable with the OWID/Lightcast shares.
-- =============================================================================

CREATE VIEW v_posting_distinct AS
SELECT * FROM fact_posting WHERE is_possible_duplicate = 0;

CREATE VIEW v_posting_segment AS
SELECT posting_id, 'All postings' AS segment FROM v_posting_distinct
UNION ALL
SELECT posting_id, ai_category FROM v_posting_distinct
UNION ALL
SELECT posting_id, 'Broad AI (incl. core)' FROM v_posting_distinct WHERE is_ai_broad = 1;

-- ---------------------------------------------------------------- job demand
CREATE VIEW v_job_demand AS
SELECT ai_category,
       COUNT(*)                               AS postings_all_rows,
       SUM(is_possible_duplicate = 0)         AS postings,
       ROUND(100.0 * SUM(is_possible_duplicate = 0)
             / (SELECT COUNT(*) FROM v_posting_distinct), 2) AS share_pct
FROM fact_posting
GROUP BY ai_category;

CREATE VIEW v_company_ai_demand AS
SELECT c.company_id,
       c.company_name,
       COUNT(*)            AS postings,
       SUM(p.is_ai_core)   AS core_ai_postings,
       SUM(p.is_ai_broad)  AS broad_ai_postings
FROM v_posting_distinct p
JOIN dim_company c USING (company_id)
GROUP BY c.company_id
HAVING SUM(p.is_ai_broad) > 0;

-- ---------------------------------------------------------------- geography
CREATE VIEW v_geography AS
SELECT p.country_iso3,
       COALESCE(d.country_name, 'Unknown')                  AS country_name,
       COUNT(*)                                             AS postings,
       SUM(p.is_ai_core)                                    AS core_ai_postings,
       SUM(p.is_ai_broad)                                   AS broad_ai_postings,
       ROUND(100.0 * SUM(p.is_ai_core)  / COUNT(*), 2)      AS core_ai_share_pct,
       ROUND(100.0 * SUM(p.is_ai_broad) / COUNT(*), 2)      AS broad_ai_share_pct,
       SUM(p.is_ai_core) < 30                               AS small_ai_sample   -- 1 = under 30 core AI postings
FROM v_posting_distinct p
LEFT JOIN dim_country d USING (country_iso3)
GROUP BY p.country_iso3;

-- ---------------------------------------------------------------- skills
-- pct_of_segment = share of the segment's postings that list at least one skill.
CREATE VIEW v_skill_demand AS
WITH seg_size AS (
    SELECT s.segment, COUNT(*) AS postings_with_skills
    FROM v_posting_segment s JOIN fact_posting p USING (posting_id)
    WHERE p.skills_count > 0
    GROUP BY s.segment
),
counts AS (
    SELECT s.segment, b.skill_id, COUNT(*) AS postings   -- PK (posting_id, skill_id) => distinct postings
    FROM v_posting_segment s
    JOIN bridge_posting_skill b USING (posting_id)
    GROUP BY s.segment, b.skill_id
)
SELECT c.segment,
       k.skill_id,
       k.skill_name,
       k.skill_ai_type,
       c.postings,
       ROUND(100.0 * c.postings / z.postings_with_skills, 2)                   AS pct_of_segment,
       RANK() OVER (PARTITION BY c.segment ORDER BY c.postings DESC)           AS skill_rank
FROM counts c
JOIN seg_size z USING (segment)
JOIN dim_skill k USING (skill_id);

-- ---------------------------------------------------------------- salaries
-- Valid USD salaries only; annual and hourly are separate periods and never mixed.
CREATE VIEW v_salary_postings AS
SELECT posting_id, ai_category, is_ai_core, is_ai_broad, salary_period,
       salary_min, salary_max, salary_mid, country_iso3, job_level, work_model,
       salary_period_corrected, salary_bounds_swapped, salary_wide_range
FROM v_posting_distinct
WHERE salary_status IN ('valid_usd_annual', 'valid_usd_hourly');

-- Statistics use the range midpoint, so only postings with BOTH bounds are included
-- (postings_with_range). p25/p75 = nearest rank; median = mean of the middle value(s).
CREATE VIEW v_salary_summary AS
WITH base AS (
    SELECT s.segment, v.salary_period, COALESCE(v.job_level, 'Unknown') AS job_level, v.salary_mid
    FROM v_salary_postings v JOIN v_posting_segment s USING (posting_id)
    WHERE v.salary_mid IS NOT NULL
),
levels AS (
    SELECT segment, salary_period, job_level, salary_mid FROM base
    UNION ALL
    SELECT segment, salary_period, 'All levels', salary_mid FROM base
),
ranked AS (
    SELECT *,
           ROW_NUMBER() OVER w AS rn,
           COUNT(*)     OVER (PARTITION BY segment, salary_period, job_level) AS n
    FROM levels
    WINDOW w AS (PARTITION BY segment, salary_period, job_level ORDER BY salary_mid)
)
SELECT segment,
       salary_period,
       job_level,
       MAX(n)                                                              AS postings_with_range,
       ROUND(AVG(salary_mid), 2)                                           AS mean_mid,
       MAX(CASE WHEN rn = (25 * n + 99) / 100 THEN salary_mid END)         AS p25_mid,
       ROUND(AVG(CASE WHEN rn IN ((n + 1) / 2, (n + 2) / 2) THEN salary_mid END), 2) AS median_mid,
       MAX(CASE WHEN rn = (75 * n + 99) / 100 THEN salary_mid END)         AS p75_mid,
       MAX(n) < 30                                                         AS small_sample
FROM ranked
GROUP BY segment, salary_period, job_level;

-- ---------------------------------------------------------------- experience
CREATE VIEW v_experience_mix AS
WITH d AS (
    SELECT s.segment, 'Job level' AS dimension, COALESCE(p.job_level, 'Unknown') AS value,
           CASE p.job_level WHEN 'Intern' THEN 1 WHEN 'Entry' THEN 2 WHEN 'Mid' THEN 3
                WHEN 'Senior' THEN 4 WHEN 'Lead/Staff/Principal' THEN 5
                WHEN 'Manager/Director' THEN 6 WHEN 'Executive' THEN 7 ELSE 99 END AS sort_order
    FROM v_posting_segment s JOIN fact_posting p USING (posting_id)
    UNION ALL
    SELECT s.segment, 'Years of experience', COALESCE(p.years_experience_band, 'Unknown'),
           CASE p.years_experience_band WHEN '0-1 years' THEN 1 WHEN '2-4 years' THEN 2
                WHEN '5-9 years' THEN 3 WHEN '10+ years' THEN 4 ELSE 99 END
    FROM v_posting_segment s JOIN fact_posting p USING (posting_id)
)
SELECT segment, dimension, value, sort_order,
       COUNT(*) AS postings,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY segment, dimension), 2) AS pct_of_all,
       CASE WHEN value = 'Unknown' THEN NULL
            ELSE ROUND(100.0 * COUNT(*) / SUM(CASE WHEN value <> 'Unknown' THEN COUNT(*) ELSE 0 END)
                       OVER (PARTITION BY segment, dimension), 2) END AS pct_of_known
FROM d
GROUP BY segment, dimension, value;

-- ---------------------------------------------------------------- remote work
CREATE VIEW v_remote_work AS
SELECT s.segment,
       COALESCE(p.work_model, 'Unknown') AS work_model,
       COUNT(*) AS postings,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY s.segment), 2) AS pct_of_all,
       CASE WHEN p.work_model IS NULL THEN NULL
            ELSE ROUND(100.0 * COUNT(*) / SUM(CASE WHEN p.work_model IS NOT NULL THEN COUNT(*) ELSE 0 END)
                       OVER (PARTITION BY s.segment), 2) END AS pct_of_known
FROM v_posting_segment s
JOIN fact_posting p USING (posting_id)
GROUP BY s.segment, COALESCE(p.work_model, 'Unknown');
