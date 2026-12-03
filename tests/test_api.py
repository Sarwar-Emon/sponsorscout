"""API tests. They load FAKE sample data into a separate TEST database.

    docker exec sponsorscout-db createdb -U sponsorscout sponsorscout_test
    TEST_DATABASE_URL=postgresql://sponsorscout:sponsorscout@localhost:5433/sponsorscout_test python -m pytest
"""

import os

import pytest

pytestmark = pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="needs a TEST database (set TEST_DATABASE_URL)")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient

    from api.main import app
    from pipeline.ingest import transform
    from pipeline.load import build_tables, write_to_db
    from pipeline.make_sample import make

    # point the API at the TEST database, never your real one
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
    from api import db
    db.close()

    clean = transform(make(n=400, seed=7).astype(str))
    write_to_db(os.environ["TEST_DATABASE_URL"], *build_tables(clean))
    with TestClient(app) as c:
        yield c


def _id_of(client, name):
    r = client.get("/employers", params={"q": name})
    return r.json()["results"][0]["id"]


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["employers"] == 6


def test_overview(client):
    d = client.get("/overview").json()
    assert d["total_employers"] == 6
    assert d["cap_exempt_employers"] == 2
    assert d["fiscal_years"] == [2024, 2025, 2026]
    assert len(d["top_employers"]) == 6
    assert d["median_wage"] > 50_000


def test_search_exact_and_typo(client):
    for q in ["Acme Cloud", "acme cloud llc", "ACMEE CLOD", "acm"]:
        res = client.get("/employers", params={"q": q}).json()["results"]
        assert res, q
        assert res[0]["name"].lower().startswith("acme"), q


def test_search_no_match(client):
    d = client.get("/employers", params={"q": "zzzzqqq"}).json()
    assert d == {"total": 0, "results": []}


def test_search_filters(client):
    d = client.get("/employers", params={"cap_exempt": True}).json()
    assert d["total"] == 2 and all(r["likely_cap_exempt"] for r in d["results"])
    d = client.get("/employers", params={"state": "tx"}).json()
    assert {r["state"] for r in d["results"]} == {"TX"}


def test_search_sort_and_paging(client):
    d = client.get("/employers", params={"sort": "wage"}).json()["results"]
    wages = [r["median_wage"] for r in d]
    assert wages == sorted(wages, reverse=True)
    page2 = client.get("/employers", params={"limit": 2, "offset": 2}).json()
    assert page2["total"] == 6 and len(page2["results"]) == 2


def test_bad_inputs(client):
    assert client.get("/employers", params={"state": "Texas"}).status_code == 422
    assert client.get("/employers", params={"sort": "random"}).status_code == 422
    assert client.get("/employers", params={"limit": 1000}).status_code == 422
    assert client.get("/employers/999999").status_code == 404
    # SQL injection attempt is treated as plain text
    r = client.get("/employers", params={"q": "'; DROP TABLE employers; --"})
    assert r.status_code == 200
    assert client.get("/health").json()["employers"] == 6


def test_employer_detail(client):
    eid = _id_of(client, "University of Alabama")
    d = client.get(f"/employers/{eid}").json()
    assert d["likely_cap_exempt"] is True
    assert [y["fiscal_year"] for y in d["years"]] == [2024, 2025, 2026]
    assert sum(y["filings"] for y in d["years"]) == d["total_filings"]
    assert d["salary"]["p25"] <= d["salary"]["median"] <= d["salary"]["p75"]
    assert d["top_jobs"] and d["top_locations"]
    assert abs(sum(w["share"] for w in d["wage_levels"]) - 1) < 1e-6


def test_employer_filings(client):
    eid = _id_of(client, "Bluefin")
    d = client.get(f"/employers/{eid}/filings", params={"limit": 5}).json()
    assert len(d["results"]) == 5 and d["total"] > 5
    years = [f["fiscal_year"] for f in d["results"]]
    assert years == sorted(years, reverse=True)
    d = client.get(f"/employers/{eid}/filings", params={"title": "data"}).json()
    assert all("data" in f["job_title"].lower() for f in d["results"])


def test_roles(client):
    d = client.get("/roles", params={"q": "data scientist"}).json()
    assert d["total_filings"] > 0
    assert sum(e["filings"] for e in d["employers"]) == d["total_filings"]
    d_tx = client.get("/roles", params={"q": "data scientist", "state": "TX"}).json()
    assert 0 < d_tx["total_filings"] < d["total_filings"]
    assert {e["state"] for e in d_tx["employers"]} <= {"TX"}
    prof = client.get("/roles", params={"q": "professor", "cap_exempt": True}).json()
    assert all(e["likely_cap_exempt"] for e in prof["employers"])


def test_roles_needs_query(client):
    assert client.get("/roles", params={"q": "a"}).status_code == 422
