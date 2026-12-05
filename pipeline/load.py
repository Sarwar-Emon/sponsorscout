"""
Step 2: put the clean data into PostgreSQL.

    python -m pipeline.load

Reads  data/processed/lca.parquet  (made by pipeline.ingest), builds three
tables (employers, filings, employer_year_stats) and loads them into the
database in DATABASE_URL (see .env). It rebuilds everything from scratch,
so you can run it again whenever you add a new file.
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import time
from pathlib import Path

import pandas as pd

try:  # read DATABASE_URL from .env if present
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
HERE = Path(__file__).resolve().parent

DEFAULT_DB = "postgresql://sponsorscout:sponsorscout@localhost:5433/sponsorscout"


def _most_common(rows: pd.DataFrame, key: str, col: str) -> pd.Series:
    """For each key, the most common non-empty value of col (fast, vectorized)."""
    sub = rows[[key, col]]
    sub = sub[sub[col].notna() & (sub[col] != "")]
    counts = sub.groupby([key, col], sort=False).size().reset_index(name="n")
    counts = counts.sort_values([key, "n", col], ascending=[True, False, True])
    return counts.drop_duplicates(key).set_index(key)[col]


def build_tables(rows: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Clean filing rows -> (employers, filings, employer_year_stats). Pure pandas."""
    g = rows.groupby("employer_key", sort=False)
    key = "employer_key"
    employers = pd.DataFrame({
        "display_name": _most_common(rows, key, "employer_name"),
        "name_key": _most_common(rows, key, "name_key"),
        "city": _most_common(rows, key, "employer_city"),
        "state": _most_common(rows, key, "employer_state"),
        "naics_code": _most_common(rows, key, "naics_code"),
        "likely_cap_exempt": g["likely_cap_exempt"].any(),
        "total_filings": g.size(),
        "total_positions": g["positions"].sum(),
        "new_employment": g["new_employment"].sum(),
        "first_year": g["fiscal_year"].min(),
        "last_year": g["fiscal_year"].max(),
        "median_wage": g["wage_annual"].median(),
    }).reset_index()
    # safety net: a company must always have a search name
    employers["name_key"] = employers["name_key"].fillna(employers["display_name"].str.upper())
    employers = employers.sort_values("total_filings", ascending=False).reset_index(drop=True)
    employers.insert(0, "id", range(1, len(employers) + 1))

    id_of = dict(zip(employers["employer_key"], employers["id"]))
    filings = pd.DataFrame({
        "employer_id": rows["employer_key"].map(id_of),
        "case_number": rows["case_number"],
        "fiscal_year": rows["fiscal_year"],
        "job_title": rows["job_title"],
        "soc_code": rows["soc_code"],
        "soc_title": rows["soc_title"],
        "worksite_city": rows["worksite_city"],
        "worksite_state": rows["worksite_state"],
        "wage_annual": rows["wage_annual"],
        "prevailing_wage_annual": rows["prevailing_wage_annual"],
        "wage_level": rows["wage_level"],
        "positions": rows["positions"],
        "new_employment": rows["new_employment"],
        "change_employer": rows["change_employer"],
        "full_time": rows["full_time"],
    })
    filings.insert(0, "id", range(1, len(filings) + 1))

    ys = filings.groupby(["employer_id", "fiscal_year"])
    year_stats = pd.DataFrame({
        "filings": ys.size(),
        "positions": ys["positions"].sum(),
        "new_employment": ys["new_employment"].sum(),
        "median_wage": ys["wage_annual"].median(),
    }).reset_index()

    employers["perm_filings"] = 0
    employers["perm_last_year"] = pd.NA
    return employers, filings, year_stats


def attach_perm(employers: pd.DataFrame, perm: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Match green card (PERM) rows to H-1B employers.

    Match by tax id (FEIN) first, then by cleaned name. PERM cases from companies
    that have no H-1B filings in our data are dropped (the app is about H-1B sponsors).
    Returns (employers with perm columns filled, perm table for the database).
    """
    employers = employers.copy()
    by_key = dict(zip(employers["employer_key"], employers["id"]))
    # employers is sorted biggest first -> keep the biggest company for each name
    by_name = dict(zip(employers["name_key"][::-1], employers["id"][::-1]))

    ids = [by_key.get(k) or by_name.get(n) for k, n in zip(perm["employer_key"], perm["name_key"])]
    perm = perm.assign(employer_id=ids)
    perm = perm[perm["employer_id"].notna()].copy()
    perm["employer_id"] = perm["employer_id"].astype(int)

    g = perm.groupby("employer_id")
    counts, last = g.size(), g["fiscal_year"].max()
    employers["perm_filings"] = employers["id"].map(counts).fillna(0).astype(int)
    employers["perm_last_year"] = employers["id"].map(last).astype("Int64")

    table = perm[["employer_id", "case_number", "fiscal_year", "job_title", "soc_code", "soc_title",
                  "worksite_city", "worksite_state", "wage_annual"]].reset_index(drop=True)
    table.insert(0, "id", range(1, len(table) + 1))
    return employers, table


def _copy(conn, table: str, df: pd.DataFrame) -> None:
    """Fast bulk insert using PostgreSQL COPY."""
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=False, na_rep="\\N")
    buf.seek(0)
    cols = ", ".join(df.columns)
    with conn.cursor() as cur:
        with cur.copy(f"COPY {table} ({cols}) FROM STDIN WITH (FORMAT csv, NULL '\\N')") as cp:
            while chunk := buf.read(1 << 20):
                cp.write(chunk)


# Keep the connection alive on long uploads (home internet / cloud databases drop idle sockets).
KEEPALIVE = dict(keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=5,
                 connect_timeout=20)
BATCH_ROWS = 50_000     # rows per saved piece; a dropped connection loses at most one piece
RETRIES = 8


def _rows_already_loaded(conn, table: str) -> int:
    """How far this table got. Tables with an `id` column load in id order, so max(id) tells us."""
    if table == "employer_year_stats":
        return conn.execute("SELECT count(*) FROM employer_year_stats").fetchone()[0]
    return conn.execute(f"SELECT coalesce(max(id), 0) FROM {table}").fetchone()[0]


def _load_table(conn, name: str, df: pd.DataFrame, batch_rows: int) -> None:
    """Upload one table in committed pieces, skipping what is already there (resume)."""
    done = _rows_already_loaded(conn, name)
    if "id" in df.columns:
        todo = df[df["id"] > done]
    elif done == len(df):
        todo = df.iloc[0:0]
    else:                                    # small table without id: just reload it
        conn.execute(f"TRUNCATE {name}")
        conn.commit()
        todo = df
    total, sent = len(df), len(df) - len(todo)
    for start in range(0, len(todo), batch_rows):
        piece = todo.iloc[start:start + batch_rows]
        _copy(conn, name, piece)
        conn.commit()                        # this piece is safe now
        sent += len(piece)
        if total > batch_rows:
            print(f"    {name}: {sent:,} / {total:,}", flush=True)


def write_to_db(db_url: str, employers, filings, year_stats, perm=None, *,
                resume: bool = False, batch_rows: int = BATCH_ROWS) -> None:
    """Load all tables. Saves in pieces; if the connection drops it reconnects and continues.

    resume=True keeps what an earlier (stopped) run already uploaded.
    """
    import psycopg

    if "perm_filings" not in employers:          # called without attach_perm
        employers = employers.assign(perm_filings=0, perm_last_year=pd.NA)
    tables = [("employers", employers), ("filings", filings), ("employer_year_stats", year_stats)]
    if perm is not None and len(perm):
        tables.append(("perm_filings", perm))

    def connect():
        return psycopg.connect(db_url, **KEEPALIVE)

    if not resume:
        with connect() as conn:
            conn.execute((HERE / "schema.sql").read_text())
            conn.commit()

    for name, df in tables:
        t = time.time()
        for attempt in range(1, RETRIES + 1):
            try:
                with connect() as conn:
                    _load_table(conn, name, df, batch_rows)
                break
            except psycopg.OperationalError as e:
                if attempt == RETRIES:
                    raise
                wait = min(5 * attempt, 30)
                print(f"    connection lost ({str(e).splitlines()[0][:80]}). "
                      f"Reconnecting in {wait}s and continuing... (try {attempt + 1}/{RETRIES})", flush=True)
                time.sleep(wait)
        print(f"  {name}: {len(df):,} rows ({time.time() - t:.1f}s)", flush=True)

    print("  building search indexes...", flush=True)
    for attempt in range(1, RETRIES + 1):
        try:
            with connect() as conn:
                conn.autocommit = True
                conn.execute((HERE / "indexes.sql").read_text())   # IF NOT EXISTS -> safe to repeat
            break
        except psycopg.OperationalError:
            if attempt == RETRIES:
                raise
            print("    connection lost while building indexes. Retrying...", flush=True)
            time.sleep(min(5 * attempt, 30))


def check_db_url(url: str) -> str | None:
    """Refuse empty or example database addresses (the loader REPLACES all tables)."""
    url = (url or "").strip()
    if not url:
        return "the database address is empty. Paste the real one (it starts with postgresql://)."
    if not url.startswith(("postgresql://", "postgres://")):
        return "the database address must start with postgresql://  (copy it again from Neon)."
    if "PASTE" in url.upper():
        return "that is the example text, not your real database address."
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Load clean H-1B data into PostgreSQL")
    ap.add_argument("--input", type=Path, default=PROCESSED / "lca.parquet")
    ap.add_argument("--db", default=os.environ.get("DATABASE_URL", DEFAULT_DB))
    ap.add_argument("--resume", action="store_true",
                    help="continue an upload that stopped (keeps the rows already uploaded)")
    args = ap.parse_args(argv)

    if not args.input.exists():
        print(f"{args.input} not found. Run  python -m pipeline.ingest  first.")
        return 1

    problem = check_db_url(args.db)
    if problem:
        print(f"Stopped: {problem}")
        return 2

    rows = pd.read_parquet(args.input)
    print(f"Building tables from {len(rows):,} filings...")
    employers, filings, year_stats = build_tables(rows)
    print(f"  {len(employers):,} employers "
          f"({int(employers['likely_cap_exempt'].sum()):,} likely cap-exempt)")

    perm_table = None
    perm_path = args.input.parent / "perm.parquet"
    if perm_path.exists():
        perm_rows = pd.read_parquet(perm_path)
        employers, perm_table = attach_perm(employers, perm_rows)
        print(f"  green card (PERM): {len(perm_table):,} of {len(perm_rows):,} cases matched to "
              f"{int((employers['perm_filings'] > 0).sum()):,} H-1B employers")

    print("Loading into PostgreSQL...")
    if args.resume:
        print("Resuming: rows that are already uploaded are skipped.")
    write_to_db(args.db, employers, filings, year_stats, perm_table, resume=args.resume)
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
