-- =============================================================================
-- OWID / AI Index (Lightcast) country-year statistics - PRIVATE database.
-- Origin licence CC BY-ND 4.0 (per OWID metadata, not yet confirmed at the AI Index source).
-- This database and anything derived from it stay private until licensing is resolved.
-- Kept in a separate file from the NextGig database; the two are never joined.
-- =============================================================================
CREATE TABLE owid_ai_job_share (
    country_iso3        TEXT    NOT NULL CHECK (length(country_iso3) = 3),
    year                INTEGER NOT NULL CHECK (year BETWEEN 2014 AND 2025),
    country_name        TEXT    NOT NULL,
    ai_job_share_pct    REAL    NOT NULL CHECK (ai_job_share_pct BETWEEN 0 AND 100),  -- published value, unchanged
    first_year_in_data  INTEGER NOT NULL,
    panel_group         TEXT    NOT NULL,
    in_panel_2014       INTEGER NOT NULL CHECK (in_panel_2014 IN (0, 1)),
    in_panel_2018       INTEGER NOT NULL CHECK (in_panel_2018 IN (0, 1)),
    in_panel_2020       INTEGER NOT NULL CHECK (in_panel_2020 IN (0, 1)),
    yoy_change_pp       REAL,
    yoy_ratio           REAL,
    jump_flag           INTEGER NOT NULL CHECK (jump_flag IN (0, 1)),
    PRIMARY KEY (country_iso3, year)
) WITHOUT ROWID;

CREATE INDEX ix_owid_year ON owid_ai_job_share (year);

-- Unweighted average across a FIXED set of countries, so the trend is not distorted by
-- countries entering the data later. Derived output - private.
CREATE VIEW v_owid_panel_trend AS
SELECT 'Panel 2014 (8 countries)' AS panel, year, COUNT(*) AS countries,
       ROUND(AVG(ai_job_share_pct), 4) AS avg_share_pct
FROM owid_ai_job_share WHERE in_panel_2014 = 1 GROUP BY year
UNION ALL
SELECT 'Panel 2018 (18 countries)', year, COUNT(*), ROUND(AVG(ai_job_share_pct), 4)
FROM owid_ai_job_share WHERE in_panel_2018 = 1 AND year >= 2018 GROUP BY year
UNION ALL
SELECT 'Panel 2020 (22 countries)', year, COUNT(*), ROUND(AVG(ai_job_share_pct), 4)
FROM owid_ai_job_share WHERE year >= 2020 GROUP BY year;
