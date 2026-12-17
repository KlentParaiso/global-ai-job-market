-- =============================================================================
-- NextGig job postings - analytical star schema (SQLite)
-- Source: data/processed/nextgig/*.parquet (Phase 2). Built by src/07_build_database.py
-- Grain: fact_posting = one job posting; bridge_posting_skill = one posting x one skill.
-- Booleans are INTEGER 0/1. Dates are ISO text 'YYYY-MM-DD'.
-- Column names drop the Phase 2 "_clean" suffix (e.g. work_model_clean -> work_model).
-- =============================================================================
PRAGMA foreign_keys = ON;

CREATE TABLE dim_company (
    company_id    INTEGER PRIMARY KEY,
    company_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE dim_country (
    country_iso3  TEXT PRIMARY KEY CHECK (length(country_iso3) = 3),
    country_name  TEXT NOT NULL
);

CREATE TABLE dim_skill (
    skill_id       INTEGER PRIMARY KEY,
    skill_key      TEXT NOT NULL UNIQUE,      -- standardised key (lowercase, synonyms merged)
    skill_name     TEXT NOT NULL,             -- display name
    skill_ai_type  TEXT CHECK (skill_ai_type IN ('build', 'use', 'other_ai')),
    raw_spellings  INTEGER NOT NULL
);

CREATE TABLE fact_posting (
    posting_id               INTEGER PRIMARY KEY,   -- = row position in the pinned raw file
    company_id               INTEGER NOT NULL REFERENCES dim_company (company_id),
    country_iso3             TEXT REFERENCES dim_country (country_iso3),   -- NULL = unresolved
    title                    TEXT NOT NULL,
    normalized_title         TEXT,
    ats_name                 TEXT,
    city                     TEXT,
    location_resolved        TEXT,
    latitude                 REAL,
    longitude                REAL,
    coordinates_suspect      INTEGER NOT NULL CHECK (coordinates_suspect IN (0, 1)),
    country_source           TEXT NOT NULL,
    work_model               TEXT CHECK (work_model IN ('On-site', 'Hybrid', 'Remote')),
    work_model_source        TEXT,
    employment_type          TEXT,
    job_level                TEXT,
    job_level_source         TEXT,
    years_experience_min     REAL CHECK (years_experience_min BETWEEN 0 AND 30),
    years_experience_band    TEXT,
    education_level          TEXT,
    date_posted              TEXT,
    date_posted_status       TEXT,
    closing_date             TEXT,
    -- salary (amounts in original currency; never imputed)
    salary_min               REAL,
    salary_max               REAL,
    salary_mid               REAL,                  -- only when both bounds exist
    salary_currency          TEXT,
    salary_period            TEXT,
    salary_rate_unit_raw     TEXT,                  -- original label, for audit of corrections
    salary_period_corrected  INTEGER NOT NULL CHECK (salary_period_corrected IN (0, 1)),
    salary_bounds_swapped    INTEGER NOT NULL CHECK (salary_bounds_swapped IN (0, 1)),
    salary_wide_range        INTEGER NOT NULL CHECK (salary_wide_range IN (0, 1)),
    salary_status            TEXT NOT NULL CHECK (salary_status IN (
                                 'valid_usd_annual', 'valid_usd_hourly', 'non_usd',
                                 'missing_or_invalid_currency', 'usd_other_period',
                                 'usd_missing_period', 'usd_implausible', 'no_salary')),
    salary_issue             TEXT,
    -- skills and AI classification
    skills_count             INTEGER NOT NULL,
    ai_title                 INTEGER NOT NULL CHECK (ai_title IN (0, 1)),
    ai_build_skill           INTEGER NOT NULL CHECK (ai_build_skill IN (0, 1)),
    ai_use_skill             INTEGER NOT NULL CHECK (ai_use_skill IN (0, 1)),
    ai_other_skill           INTEGER NOT NULL CHECK (ai_other_skill IN (0, 1)),
    data_science_title       INTEGER NOT NULL CHECK (data_science_title IN (0, 1)),
    ai_text_mention          INTEGER NOT NULL CHECK (ai_text_mention IN (0, 1)),
    is_ai_core               INTEGER NOT NULL CHECK (is_ai_core IN (0, 1)),
    is_ai_broad              INTEGER NOT NULL CHECK (is_ai_broad IN (0, 1)),
    ai_category              TEXT NOT NULL CHECK (ai_category IN ('Core AI', 'Broad AI only', 'Not AI')),
    ai_match_basis           TEXT,
    -- possible duplicates (flagged in Phase 2, never deleted)
    dup_group_id             INTEGER,
    dup_group_size           INTEGER NOT NULL,
    dup_rank                 INTEGER NOT NULL,
    is_possible_duplicate    INTEGER NOT NULL CHECK (is_possible_duplicate IN (0, 1)),
    dup_strength             TEXT CHECK (dup_strength IN ('strong', 'weak')),
    CHECK (is_ai_core <= is_ai_broad)
);

-- One row per posting per skill. The composite primary key makes it impossible to store
-- the same skill twice for one posting, so COUNT(*) per skill = distinct postings.
CREATE TABLE bridge_posting_skill (
    posting_id      INTEGER NOT NULL REFERENCES fact_posting (posting_id),
    skill_id        INTEGER NOT NULL REFERENCES dim_skill (skill_id),
    skill_position  INTEGER NOT NULL,
    PRIMARY KEY (posting_id, skill_id)
) WITHOUT ROWID;

CREATE INDEX ix_bridge_skill            ON bridge_posting_skill (skill_id, posting_id);
CREATE INDEX ix_posting_company         ON fact_posting (company_id);
CREATE INDEX ix_posting_country         ON fact_posting (country_iso3);
CREATE INDEX ix_posting_dup_ai          ON fact_posting (is_possible_duplicate, ai_category);
CREATE INDEX ix_posting_salary          ON fact_posting (salary_status, salary_period);
CREATE INDEX ix_skill_ai_type           ON dim_skill (skill_ai_type);
