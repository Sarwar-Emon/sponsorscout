-- Created AFTER loading (much faster than indexing while inserting)

CREATE INDEX IF NOT EXISTS employers_name_trgm   ON employers USING gin (name_key gin_trgm_ops);
CREATE INDEX IF NOT EXISTS employers_total       ON employers (total_filings DESC);
CREATE INDEX IF NOT EXISTS employers_cap_exempt  ON employers (likely_cap_exempt) WHERE likely_cap_exempt;

CREATE INDEX IF NOT EXISTS filings_employer      ON filings (employer_id);
CREATE INDEX IF NOT EXISTS filings_soc_state     ON filings (soc_code, worksite_state);
CREATE INDEX IF NOT EXISTS filings_year          ON filings (fiscal_year);
CREATE INDEX IF NOT EXISTS filings_title_trgm    ON filings USING gin (job_title gin_trgm_ops);
CREATE INDEX IF NOT EXISTS filings_soc_trgm      ON filings USING gin (soc_title gin_trgm_ops);

CREATE INDEX IF NOT EXISTS perm_employer         ON perm_filings (employer_id);
CREATE INDEX IF NOT EXISTS employers_perm        ON employers (perm_filings DESC);

ANALYZE;
