"""
Safety check for SQL written by the AI.

The AI turns a question into SQL. We never trust that SQL. It must pass ALL of these:
  1. It is exactly ONE statement.
  2. It is a read-only SELECT (or WITH ... SELECT / UNION of SELECTs).
  3. It only reads our public tables (employers, filings, employer_year_stats, perm_filings).
  4. It doesn't call risky database functions (pg_sleep, pg_read_file, dblink, ...).
  5. It doesn't use SELECT ... INTO or row locks.
Then we rebuild the SQL ourselves (comments removed) and cap it at MAX_ROWS rows.

On top of this, the database runs it inside a READ ONLY transaction with a time limit
(see service.py) - so even a mistake here cannot change data.
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {"employers", "filings", "employer_year_stats", "perm_filings"}
MAX_ROWS = 100

# Functions sqlglot does not know by name ("Anonymous") are blocked unless listed here.
ALLOWED_UNKNOWN_FUNCTIONS = {
    "similarity", "word_similarity", "initcap", "to_char", "date_part", "split_part",
    "string_agg", "array_agg", "regexp_replace", "width_bucket", "format", "btrim",
}


class UnsafeSQL(ValueError):
    """The SQL was rejected. The message is safe to show to the user."""


def check_sql(sql: str) -> str:
    """Return a safe, normalized version of `sql` with a row limit, or raise UnsafeSQL."""
    if not sql or not sql.strip():
        raise UnsafeSQL("The AI did not write a query.")
    if len(sql) > 4000:
        raise UnsafeSQL("The query is too long.")

    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except Exception:
        raise UnsafeSQL("The AI wrote a query I couldn't read.")
    if len(statements) != 1:
        raise UnsafeSQL("Only one query is allowed.")
    tree = statements[0]

    # 2) read-only SELECT only
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise UnsafeSQL("Only SELECT queries are allowed.")
    for bad in (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter,
                exp.Command, exp.Into, exp.Lock, exp.Merge, exp.TruncateTable):
        if tree.find(bad) is not None:
            raise UnsafeSQL("Only plain read-only SELECT queries are allowed.")

    # 3) only our tables (names defined in WITH ... are fine)
    cte_names = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        schema = (table.db or "").lower()
        if schema and schema != "public":
            raise UnsafeSQL(f"Table '{schema}.{name}' is not allowed.")
        if name not in ALLOWED_TABLES and name not in cte_names:
            raise UnsafeSQL(f"Table '{name}' is not allowed.")

    # 4) no risky functions
    for fn in tree.find_all(exp.Anonymous):
        name = (fn.name or "").lower()
        if name not in ALLOWED_UNKNOWN_FUNCTIONS:
            raise UnsafeSQL(f"Function '{name}' is not allowed.")

    clean = tree.sql(dialect="postgres", comments=False)
    return f"SELECT * FROM ({clean}) AS answer LIMIT {MAX_ROWS}"
