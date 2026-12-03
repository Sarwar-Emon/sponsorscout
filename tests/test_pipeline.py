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
