"""Database connection pool (shared by all requests)."""

from __future__ import annotations

import os
from contextlib import contextmanager

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

DEFAULT_DB = "postgresql://sponsorscout:sponsorscout@localhost:5433/sponsorscout"

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            os.environ.get("DATABASE_URL", DEFAULT_DB),
            min_size=1, max_size=10, open=True,
            kwargs={"row_factory": dict_row, "autocommit": True},
        )
    return _pool


def close() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def connection():
    with pool().connection() as conn:
        yield conn


def all_rows(sql: str, params: dict | None = None) -> list[dict]:
    with connection() as conn:
        return conn.execute(sql, params or {}).fetchall()


def one_row(sql: str, params: dict | None = None) -> dict | None:
    with connection() as conn:
        return conn.execute(sql, params or {}).fetchone()
