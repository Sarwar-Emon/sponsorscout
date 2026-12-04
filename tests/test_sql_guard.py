"""The SQL safety check must block anything that isn't a plain read of our tables."""

import pytest

from api.ask.sql_guard import MAX_ROWS, UnsafeSQL, check_sql

GOOD = [
    "SELECT display_name FROM employers WHERE state = 'TX' LIMIT 5",
    "SELECT e.display_name, count(*) FROM filings f JOIN employers e ON e.id = f.employer_id GROUP BY 1",
    "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY wage_annual)::int FROM filings WHERE job_title ILIKE '%data%'",
    "WITH tx AS (SELECT * FROM filings WHERE worksite_state = 'TX') SELECT count(*) FROM tx",
    "SELECT display_name FROM employers WHERE similarity(name_key, 'GOOGLE') > 0.3",
    "SELECT fiscal_year, sum(filings) FROM employer_year_stats GROUP BY fiscal_year",
    "SELECT count(*) FROM perm_filings",
    "SELECT id FROM employers UNION SELECT employer_id FROM perm_filings",
    "SELECT 1 FROM public.employers",
]

BAD = [
    "",
    "DELETE FROM employers",
    "DROP TABLE employers",
    "UPDATE employers SET display_name = 'x'",
    "INSERT INTO employers (id) VALUES (1)",
    "TRUNCATE employers",
    "SELECT 1; DROP TABLE employers",
    "SELECT * INTO stolen FROM employers",
    "SELECT * FROM employers FOR UPDATE",
    "SELECT usename, passwd FROM pg_shadow",
    "SELECT * FROM pg_catalog.pg_user",
    "SELECT * FROM information_schema.tables",
    "SELECT pg_sleep(10)",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT * FROM dblink('host=evil', 'select 1') AS t(x int)",
    "SELECT set_config('statement_timeout', '0', false)",
    "COPY employers TO '/tmp/x.csv'",
    "WITH d AS (DELETE FROM employers RETURNING *) SELECT * FROM d",
    "SELECT * FROM users",
    "this is not sql at all )))",
    "GRANT ALL ON employers TO public",
]


@pytest.mark.parametrize("sql", GOOD)
def test_allows_safe_reads(sql):
    out = check_sql(sql)
    assert out.startswith("SELECT * FROM (") and out.endswith(f"LIMIT {MAX_ROWS}")


@pytest.mark.parametrize("sql", BAD)
def test_blocks_everything_else(sql):
    with pytest.raises(UnsafeSQL):
        check_sql(sql)


def test_comments_removed():
    out = check_sql("SELECT 1 FROM employers /* sneaky */ -- hello")
    assert "sneaky" not in out and "hello" not in out
