-- SponsorScout database tables (PostgreSQL)
-- The loader drops and rebuilds these every time (full refresh).
-- No FOREIGN KEY checks: the loader builds consistent ids itself, and per-row checks
-- make uploads to a small cloud database (Neon free) much slower.

CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- fast "fuzzy" name search

DROP TABLE IF EXISTS perm_filings;
DROP TABLE IF EXISTS employer_year_stats;
DROP TABLE IF EXISTS filings;
DROP TABLE IF EXISTS employers;

-- One row per company (grouped by tax id, or by cleaned name if no tax id)
CREATE TABLE employers (
    id                 INTEGER PRIMARY KEY,
    employer_key       TEXT UNIQUE NOT NULL,   -- "FEIN:123456789" or "NAME:GOOGLE"
    display_name       TEXT NOT NULL,          -- most common name as filed
    name_key           TEXT NOT NULL,          -- cleaned name, used for search
    city               TEXT,
    state              TEXT,
    naics_code         TEXT,
    likely_cap_exempt  BOOLEAN NOT NULL DEFAULT FALSE,
    total_filings      INTEGER NOT NULL,
    total_positions    INTEGER NOT NULL,
    new_employment     INTEGER NOT NULL,       -- brand-new H-1B workers (not renewals)
    first_year         INTEGER,
    last_year          INTEGER,
    median_wage        NUMERIC,
    perm_filings       INTEGER NOT NULL DEFAULT 0,   -- green card (PERM) certifications
    perm_last_year     INTEGER
);

-- One row per certified H-1B filing (LCA)
CREATE TABLE filings (
    id                      INTEGER PRIMARY KEY,
    employer_id             INTEGER NOT NULL,  -- employers.id
    case_number             TEXT NOT NULL,
    fiscal_year             INTEGER NOT NULL,
    job_title               TEXT,
    soc_code                TEXT,
    soc_title               TEXT,
    worksite_city           TEXT,
    worksite_state          TEXT,
    wage_annual             NUMERIC,
    prevailing_wage_annual  NUMERIC,
    wage_level              TEXT,                -- I, II, III, IV
    positions               INTEGER,
    new_employment          INTEGER,
    change_employer         INTEGER,
    full_time               BOOLEAN
);

-- Pre-computed numbers for the company page chart (fast to read)
CREATE TABLE employer_year_stats (
    employer_id     INTEGER NOT NULL,  -- employers.id
    fiscal_year     INTEGER NOT NULL,
    filings         INTEGER NOT NULL,
    positions       INTEGER NOT NULL,
    new_employment  INTEGER NOT NULL,
    median_wage     NUMERIC,
    PRIMARY KEY (employer_id, fiscal_year)
);

-- One row per certified green card labor certification (PERM), matched to an employer
CREATE TABLE perm_filings (
    id              INTEGER PRIMARY KEY,
    employer_id     INTEGER NOT NULL,  -- employers.id
    case_number     TEXT NOT NULL,
    fiscal_year     INTEGER NOT NULL,
    job_title       TEXT,
    soc_code        TEXT,
    soc_title       TEXT,
    worksite_city   TEXT,
    worksite_state  TEXT,
    wage_annual     NUMERIC
);
