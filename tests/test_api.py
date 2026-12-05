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

    from pipeline.load import attach_perm
    from pipeline.make_sample import make_perm
    from pipeline.perm import transform_perm

    clean = transform(make(n=400, seed=7).astype(str))
    employers, filings, stats = build_tables(clean)
    employers, perm = attach_perm(employers, transform_perm(make_perm().astype(str)))
    write_to_db(os.environ["TEST_DATABASE_URL"], employers, filings, stats, perm)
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


# ---------- "Is my offer fair?" ----------

def test_offer_check_basic(client):
    d = client.get("/offer-check", params={"job": "data scientist", "salary": 120000}).json()
    assert d["found"] and d["soc_code"] == "15-2051.00"
    assert d["scope"] == "United States"
    assert 0 <= d["percentile"] <= 1
    wages = [l["wage"] for l in d["levels"] if l["wage"] is not None]
    assert wages == sorted(wages)                       # levels always go up
    assert [l["entries"] for l in d["levels"]] == [1, 2, 3, 4]
    assert d["top_sponsors"]


def test_offer_check_higher_salary_never_lower_level(client):
    order = ["below I", "I", "II", "III", "IV"]
    got = []
    for pay in (30000, 90000, 130000, 400000):
        d = client.get("/offer-check", params={"job": "data scientist", "salary": pay}).json()
        got.append(order.index(d["estimated_level"]))
        if d["estimated_level"] == "below I":
            assert d["entries"] is None
    assert got == sorted(got)
    assert got[0] == 0 and got[-1] == 4
    low = client.get("/offer-check", params={"job": "data scientist", "salary": 30000}).json()["percentile"]
    high = client.get("/offer-check", params={"job": "data scientist", "salary": 400000}).json()["percentile"]
    assert low < high and high == 1.0


def test_offer_check_local_scope(client):
    # sample data has plenty of Texas filings for software jobs -> uses Texas, not whole US
    d = client.get("/offer-check", params={"job": "software engineer", "salary": 120000, "state": "TX"}).json()
    assert d["scope"] in ("Texas", "Austin, TX", "Dallas, TX", "United States")
    # unknown city falls back gracefully
    d2 = client.get("/offer-check", params={"job": "software engineer", "salary": 120000, "state": "TX", "city": "Nowhere"}).json()
    assert d2["found"] and d2["scope"] != "Nowhere, TX"
    assert d2["asked_scope"] == "Nowhere, TX"          # so the page can explain the switch


def test_offer_check_unknown_job(client):
    d = client.get("/offer-check", params={"job": "zzzz wizard", "salary": 90000}).json()
    assert d["found"] is False and d["levels"] == []


def test_offer_check_bad_input(client):
    assert client.get("/offer-check", params={"job": "data", "salary": 5}).status_code == 422
    assert client.get("/offer-check", params={"job": "d", "salary": 90000}).status_code == 422


# ---------- green card (PERM) ----------

def test_green_card_fields(client):
    acme = client.get("/employers", params={"q": "acme cloud"}).json()["results"][0]
    assert acme["perm_filings"] > 0
    peach = client.get("/employers", params={"q": "peachtree"}).json()["results"][0]
    assert peach["perm_filings"] == 0

    d = client.get(f"/employers/{acme['id']}").json()
    assert d["green_card"]["filings"] == acme["perm_filings"]
    assert sum(y["filings"] for y in d["green_card"]["years"]) == acme["perm_filings"]
    assert d["green_card"]["top_jobs"]
    p = client.get(f"/employers/{peach['id']}").json()["green_card"]
    assert p == {"filings": 0, "median_wage": None, "years": [], "top_jobs": []}


def test_green_card_filter_and_sort(client):
    d = client.get("/employers", params={"green_card": True}).json()
    assert d["total"] == 4 and all(r["perm_filings"] > 0 for r in d["results"])
    s = client.get("/employers", params={"sort": "green_cards"}).json()["results"]
    counts = [r["perm_filings"] for r in s]
    assert counts == sorted(counts, reverse=True)
    o = client.get("/overview").json()
    assert o["green_card_employers"] == 4 and o["green_card_filings"] > 0


def test_offer_check_uses_newest_year_only(client):
    # sample data spans several fiscal years; wages rise each year, so only the newest counts
    d = client.get("/offer-check", params={"job": "software", "salary": 100000}).json()
    newest = client.get("/overview").json()["fiscal_years"][-1]
    assert d["fiscal_year"] == newest
