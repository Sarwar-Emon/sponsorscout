"""The production server (serve.py): website + API in one service, as on Render.

Uses the TEST database (loaded by the API tests' sample data, or empty tables are fine
for these checks). Builds nothing: it uses a tiny fake web/dist.
"""

import os

import pytest

pytestmark = pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="needs a TEST database (set TEST_DATABASE_URL)")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    from fastapi.testclient import TestClient

    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
    from api import db
    db.close()

    import serve

    dist = tmp_path_factory.mktemp("dist")
    (dist / "index.html").write_text("<!doctype html><div id=root>SPONSORSCOUT</div>")
    (dist / "favicon.svg").write_text("<svg/>")
    serve.DIST = dist          # the catch-all route reads this at request time
    with TestClient(serve.app) as c:
        yield c


def test_api_lives_under_api(site):
    r = site.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


@pytest.mark.parametrize("page", ["/", "/companies/5", "/ask", "/offer", "/jobs?q=data"])
def test_pages_return_the_website(site, page):
    # refreshing any page must load the React app, not a 404 or the API
    r = site.get(page)
    assert r.status_code == 200 and "SPONSORSCOUT" in r.text


def test_real_files_are_served(site):
    r = site.get("/favicon.svg")
    assert r.status_code == 200 and r.text == "<svg/>"


def test_cannot_read_files_outside_the_website(site):
    r = site.get("/..%2F..%2Fserve.py")
    assert "DIST" not in r.text           # gets the website, never our source code


def test_ask_post_goes_to_api(site):
    r = site.post("/api/ask", json={"question": "x"})   # too short -> API validation, not the website
    assert r.status_code == 422
