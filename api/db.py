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
        # On a free cloud database (Neon) that sleeps when idle, use DB_POOL_MIN=0 so we don't
        # keep it awake, and check each connection before use (it may have been closed while asleep).
        _pool = ConnectionPool(
            os.environ.get("DATABASE_URL", DEFAULT_DB),
            min_size=int(os.environ.get("DB_POOL_MIN", "1")),
            max_size=int(os.environ.get("DB_POOL_MAX", "10")),
            max_idle=float(os.environ.get("DB_MAX_IDLE", "600")),
            check=ConnectionPool.check_connection,
            open=True,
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
