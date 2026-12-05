"""End-to-end tests on the fake sample file."""

import os

import pandas as pd
import pytest

from pipeline.ingest import transform
from pipeline.load import build_tables, write_to_db
from pipeline.make_sample import make


@pytest.fixture(scope="module")
def raw():
    return make(n=400, seed=7).astype(str)


@pytest.fixture(scope="module")
def clean(raw):
    return transform(raw)


def test_keeps_only_certified_h1b(raw, clean):
    ok = raw["CASE_STATUS"].str.upper().isin(["CERTIFIED", "CERTIFIED-WITHDRAWN"]) & (raw["VISA_CLASS"] == "H-1B")
    assert len(clean) == ok.sum()
    assert clean["case_number"].is_unique


def test_name_variants_become_one_employer(clean):
    acme = clean[clean["employer_name"].str.contains("acme", case=False)]
    assert acme["employer_key"].nunique() == 1
    assert acme["name_key"].unique().tolist() == ["ACME CLOUD"]


def test_company_without_fein_grouped_by_name(clean):
    small = clean[clean["employer_name"] == "Small Startup Co"]
    assert set(small["employer_key"]) == {"NAME:SMALL STARTUP"}


def test_wages_are_yearly(clean):
    w = clean["wage_annual"].dropna()
    assert len(w) > 0 and w.between(50_000, 200_000).all()


def test_fiscal_years(clean):
    assert set(clean["fiscal_year"]) <= {2024, 2025, 2026}


def test_cap_exempt_flag(clean):
    flags = clean.groupby("name_key")["likely_cap_exempt"].first()
    assert flags["UNIVERSITY OF ALABAMA"]
    assert flags["NORTHSTAR RESEARCH INSTITUTE"]
    assert not flags["ACME CLOUD"]


def test_build_tables(clean):
    employers, filings, stats = build_tables(clean)
    assert len(employers) == 6
    assert employers["total_filings"].sum() == len(filings)
    assert filings["employer_id"].notna().all()
    assert stats["filings"].sum() == len(filings)
    # biggest sponsor first
    assert employers["total_filings"].is_monotonic_decreasing


@pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="needs a TEST database (set TEST_DATABASE_URL)")
def test_load_into_postgres(clean):
    import psycopg

    employers, filings, stats = build_tables(clean)
    write_to_db(os.environ["TEST_DATABASE_URL"], employers, filings, stats)
    with psycopg.connect(os.environ["TEST_DATABASE_URL"]) as conn:
        n = conn.execute("SELECT count(*) FROM filings").fetchone()[0]
        assert n == len(filings)
        # fuzzy search works (typo "acmee clod")
        hit = conn.execute(
            "SELECT display_name FROM employers "
            "WHERE name_key % 'ACMEE CLOD' ORDER BY similarity(name_key, 'ACMEE CLOD') DESC LIMIT 1"
        ).fetchone()
        assert hit and "acme" in hit[0].lower()


# ---------- green card (PERM) ----------

def test_perm_transform_and_match(clean):
    from pipeline.load import attach_perm
    from pipeline.make_sample import make_perm
    from pipeline.perm import transform_perm

    raw = make_perm().astype(str)
    perm = transform_perm(raw)
    ok = raw["CASE_STATUS"].str.upper().isin(["CERTIFIED", "CERTIFIED-EXPIRED"])
    assert len(perm) == ok.sum()
    assert perm["wage_annual"].notna().all()

    employers, _, _ = build_tables(clean)
    assert (employers["perm_filings"] == 0).all()
    employers, table = attach_perm(employers, perm)
    has = dict(zip(employers["name_key"], employers["perm_filings"]))
    assert has["ACME CLOUD"] > 0 and has["BLUEFIN ANALYTICS"] > 0
    assert has["SMALL STARTUP"] > 0                 # matched by name (no FEIN)
    assert has["PEACHTREE HEALTH SYSTEMS"] == 0
    # company with green cards but no H-1B is dropped
    assert len(table) == len(perm) - (perm["name_key"] == "GREEN CARD ONLY").sum()
    assert employers["perm_filings"].sum() == len(table)


def test_perm_file_finder(tmp_path):
    from pipeline.perm import find_perm_files
    for name in ["PERM_Disclosure_Data_FY2026_Q4.xlsx", "PERM_Record_Layout_FY2026_Q4.pdf",
                 "PERM_Appendix_A_FY2026.xlsx", "LCA_Disclosure_Data_FY2026_Q4.xlsx", "~$PERM_x.xlsx"]:
        (tmp_path / name).write_text("x")
    assert [p.name for p in find_perm_files(tmp_path)] == ["PERM_Disclosure_Data_FY2026_Q4.xlsx"]


def test_perm_old_form_columns():
    """Old-form PERM files (before June 2023) use different column names."""
    from pipeline.make_sample import make_perm
    from pipeline.perm import OLD_TO_NEW, transform_perm

    new = make_perm().astype(str)
    old = new.rename(columns={v: k for k, v in OLD_TO_NEW.items()})
    a, b = transform_perm(new), transform_perm(old)
    assert len(a) == len(b) > 0
    assert a["employer_key"].tolist() == b["employer_key"].tolist()
    assert a["wage_annual"].tolist() == b["wage_annual"].tolist()


def test_loader_refuses_bad_db_address():
    from pipeline.load import check_db_url, main
    assert check_db_url("") and check_db_url("   ")
    assert check_db_url("PASTE-YOUR-NEON-CONNECTION-STRING-HERE")
    assert check_db_url("psql 'postgresql://u:p@host/db'")
    assert check_db_url("postgresql://u:p@ep-x.neon.tech/neondb?sslmode=require") is None
    assert main(["--db", ""]) in (1, 2)          # never touches any database


def _counts(url):
    import psycopg
    with psycopg.connect(url) as conn:
        return {t: conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("employers", "filings", "employer_year_stats")}


@pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="needs a TEST database (set TEST_DATABASE_URL)")
def test_upload_resumes_after_a_stop(clean):
    """A stopped upload continues with --resume: no missing rows, no duplicates."""
    import psycopg

    url = os.environ["TEST_DATABASE_URL"]
    employers, filings, stats = build_tables(clean)
    write_to_db(url, employers, filings, stats, batch_rows=50)
    with psycopg.connect(url) as conn:            # pretend the upload stopped half way
        conn.execute("DELETE FROM filings WHERE id > %s", (len(filings) // 2,))
        conn.execute("DELETE FROM employer_year_stats WHERE employer_id > 2")
    write_to_db(url, employers, filings, stats, resume=True, batch_rows=50)
    assert _counts(url) == {"employers": len(employers), "filings": len(filings),
                            "employer_year_stats": len(stats)}


@pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="needs a TEST database (set TEST_DATABASE_URL)")
def test_upload_reconnects_when_connection_drops(clean, monkeypatch, capsys):
    """If the internet drops in the middle, it reconnects and continues by itself."""
    import psycopg

    from pipeline import load

    url = os.environ["TEST_DATABASE_URL"]
    employers, filings, stats = build_tables(clean)
    real_copy, calls = load._copy, {"n": 0}

    def flaky_copy(conn, table, df):
        calls["n"] += 1
        if table == "filings" and calls["n"] == 4:        # drop once, in the middle of filings
            raise psycopg.OperationalError("connection socket closed")
        real_copy(conn, table, df)

    monkeypatch.setattr(load, "_copy", flaky_copy)
    monkeypatch.setattr(load.time, "sleep", lambda s: None)
    write_to_db(url, employers, filings, stats, batch_rows=50)
    assert "Reconnecting" in capsys.readouterr().out
    assert _counts(url)["filings"] == len(filings)
