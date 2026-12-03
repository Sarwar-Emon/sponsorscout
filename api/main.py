"""
SponsorScout API.

Run it:
    uvicorn api.main:app --reload
Then open  http://localhost:8000/docs  to try every endpoint in the browser.
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from api import db
from api.schemas import (
    EmployerDetail,
    EmployerList,
    FilingList,
    Overview,
    RoleSearch,
)
from pipeline.clean import normalize_name

DISCLAIMER = (
    "Public U.S. Department of Labor LCA data. A certified LCA is a step before an "
    "H-1B petition; it does not prove a visa was approved. Not legal advice."
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.pool()          # open the connection pool at startup
    yield
    db.close()


app = FastAPI(
    title="SponsorScout API",
    description="Find U.S. employers that sponsor H-1B visas. " + DISCLAIMER,
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],  # the React dev server
    allow_methods=["GET"],
    allow_headers=["*"],
)

# Columns shared by every "employer card"
EMPLOYER_COLS = """
    e.id, e.display_name AS name, e.city, e.state, e.likely_cap_exempt,
    e.total_filings, e.new_employment,
    LEAST(1.0, e.new_employment::float / NULLIF(e.total_positions, 0)) AS new_hire_share,
    e.median_wage::float AS median_wage, e.last_year
"""

SORTS = {
    "filings": "e.total_filings DESC",
    "new_hires": "e.new_employment DESC, e.total_filings DESC",
    "wage": "e.median_wage DESC NULLS LAST, e.total_filings DESC",
}


def _state(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip().upper()
    if len(value) != 2 or not value.isalpha():
        raise HTTPException(422, "state must be a 2-letter code like TX")
    return value


# ---------------------------------------------------------------------------
@app.get("/health", tags=["meta"])
def health():
    row = db.one_row("SELECT count(*) AS n FROM employers")
    return {"status": "ok", "employers": row["n"] if row else 0}


_overview_cache: dict = {"at": 0.0, "data": None}
OVERVIEW_TTL = 600  # seconds - the data only changes when you re-run the pipeline


@app.get("/overview", response_model=Overview, tags=["meta"])
def overview():
    """Big numbers for the home page (cached for 10 minutes)."""
    if _overview_cache["data"] and time.time() - _overview_cache["at"] < OVERVIEW_TTL:
        return _overview_cache["data"]
    totals = db.one_row("""
        SELECT (SELECT count(*) FROM filings)                         AS total_filings,
               (SELECT count(*) FROM employers)                       AS total_employers,
               (SELECT count(*) FROM employers WHERE likely_cap_exempt) AS cap_exempt_employers,
               (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY wage_annual)
                  FROM filings)::float                                AS median_wage,
               (SELECT array_agg(DISTINCT fiscal_year ORDER BY fiscal_year) FROM filings) AS fiscal_years
    """)
    top = db.all_rows(f"SELECT {EMPLOYER_COLS} FROM employers e ORDER BY e.total_filings DESC LIMIT 10")
    states = db.all_rows("""
        SELECT worksite_state AS label, count(*) AS filings,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY wage_annual)::float AS median_wage
        FROM filings WHERE worksite_state <> ''
        GROUP BY worksite_state ORDER BY filings DESC LIMIT 10
    """)
    data = {**totals, "fiscal_years": totals["fiscal_years"] or [],
            "top_employers": top, "top_states": states}
    _overview_cache.update(at=time.time(), data=data)
    return data


# ---------------------------------------------------------------------------
@app.get("/employers", response_model=EmployerList, tags=["employers"])
def search_employers(
    q: str = Query("", description="Company name. Typos are OK: 'gogle' finds Google."),
    state: str | None = Query(None, description="2-letter state, e.g. TX"),
    cap_exempt: bool = Query(False, description="Only employers that are likely cap-exempt (no lottery)"),
    sort: str | None = Query(None, description="filings | new_hires | wage (default: best match)"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """Search companies that filed H-1B LCAs."""
    key = normalize_name(q) if q.strip() else ""
    st = _state(state)
    if sort and sort not in SORTS:
        raise HTTPException(422, f"sort must be one of {sorted(SORTS)}")

    if sort:
        order = SORTS[sort]
    elif key:
        order = """CASE WHEN e.name_key = %(q)s THEN 0
                        WHEN e.name_key LIKE %(q)s || '%%' THEN 1 ELSE 2 END,
                   similarity(e.name_key, %(q)s) DESC, e.total_filings DESC"""
    else:
        order = SORTS["filings"]

    rows = db.all_rows(f"""
        SELECT {EMPLOYER_COLS}, count(*) OVER () AS _total
        FROM employers e
        WHERE (%(q)s = '' OR e.name_key ILIKE '%%' || %(q)s || '%%' OR e.name_key %% %(q)s)
          AND (%(state)s::text IS NULL OR e.state = %(state)s)
          AND (NOT %(cap)s OR e.likely_cap_exempt)
        ORDER BY {order}
        LIMIT %(limit)s OFFSET %(offset)s
    """, {"q": key, "state": st, "cap": cap_exempt, "limit": limit, "offset": offset})
    total = rows[0]["_total"] if rows else 0
    return {"total": total, "results": rows}


@app.get("/employers/{employer_id}", response_model=EmployerDetail, tags=["employers"])
def employer_detail(employer_id: int):
    """Everything about one company: yearly trend, jobs, locations, salaries, wage levels."""
    p = {"id": employer_id}
    emp = db.one_row(f"""
        SELECT {EMPLOYER_COLS}, e.naics_code, e.total_positions, e.first_year
        FROM employers e WHERE e.id = %(id)s
    """, p)
    if not emp:
        raise HTTPException(404, "employer not found")

    salary = db.one_row("""
        SELECT percentile_cont(0.25) WITHIN GROUP (ORDER BY wage_annual)::float AS p25,
               percentile_cont(0.50) WITHIN GROUP (ORDER BY wage_annual)::float AS median,
               percentile_cont(0.75) WITHIN GROUP (ORDER BY wage_annual)::float AS p75
        FROM filings WHERE employer_id = %(id)s
    """, p)
    years = db.all_rows("""
        SELECT fiscal_year, filings, new_employment, median_wage::float AS median_wage
        FROM employer_year_stats WHERE employer_id = %(id)s ORDER BY fiscal_year
    """, p)
    jobs = db.all_rows("""
        SELECT job_title AS label, count(*) AS filings,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY wage_annual)::float AS median_wage
        FROM filings WHERE employer_id = %(id)s AND job_title <> ''
        GROUP BY job_title ORDER BY filings DESC LIMIT 10
    """, p)
    places = db.all_rows("""
        SELECT worksite_city || ', ' || worksite_state AS label, count(*) AS filings,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY wage_annual)::float AS median_wage
        FROM filings WHERE employer_id = %(id)s AND worksite_state <> ''
        GROUP BY worksite_city, worksite_state ORDER BY filings DESC LIMIT 10
    """, p)
    levels = db.all_rows("""
        SELECT wage_level AS level, count(*) AS filings,
               count(*)::float / sum(count(*)) OVER () AS share
        FROM filings WHERE employer_id = %(id)s AND wage_level IS NOT NULL
        GROUP BY wage_level ORDER BY wage_level
    """, p)
    return {**emp, "salary": salary, "years": years, "top_jobs": jobs,
            "top_locations": places, "wage_levels": levels}


@app.get("/employers/{employer_id}/filings", response_model=FilingList, tags=["employers"])
def employer_filings(
    employer_id: int,
    title: str = Query("", description="Filter by job title, e.g. 'data'"),
    state: str | None = None,
    limit: int = Query(25, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Individual filings for one company (newest first)."""
    rows = db.all_rows("""
        SELECT case_number, fiscal_year, job_title, soc_title, worksite_city, worksite_state,
               wage_annual::float AS wage_annual, wage_level, new_employment,
               count(*) OVER () AS _total
        FROM filings
        WHERE employer_id = %(id)s
          AND (%(title)s = '' OR job_title ILIKE '%%' || %(title)s || '%%')
          AND (%(state)s::text IS NULL OR worksite_state = %(state)s)
        ORDER BY fiscal_year DESC, case_number DESC
        LIMIT %(limit)s OFFSET %(offset)s
    """, {"id": employer_id, "title": title.strip(), "state": _state(state),
          "limit": limit, "offset": offset})
    return {"total": rows[0]["_total"] if rows else 0, "results": rows}


# ---------------------------------------------------------------------------
@app.get("/roles", response_model=RoleSearch, tags=["roles"])
def search_role(
    q: str = Query(..., min_length=2, description="Job title, e.g. 'data scientist'"),
    state: str | None = Query(None, description="Work state, e.g. TX"),
    cap_exempt: bool = False,
    limit: int = Query(25, ge=1, le=100),
):
    """Which companies sponsor this job (optionally in one state), and what they pay."""
    params = {"pat": f"%{q.strip()}%", "state": _state(state), "cap": cap_exempt, "limit": limit}
    rows = db.all_rows("""
        WITH m AS MATERIALIZED (
            SELECT f.employer_id, f.wage_annual, f.new_employment
            FROM filings f JOIN employers e ON e.id = f.employer_id
            WHERE (f.job_title ILIKE %(pat)s OR f.soc_title ILIKE %(pat)s)
              AND (%(state)s::text IS NULL OR f.worksite_state = %(state)s)
              AND (NOT %(cap)s OR e.likely_cap_exempt)
        ),
        summary AS (
            SELECT count(*) AS total_filings, count(DISTINCT employer_id) AS employers_count,
                   percentile_cont(0.25) WITHIN GROUP (ORDER BY wage_annual)::float AS p25,
                   percentile_cont(0.50) WITHIN GROUP (ORDER BY wage_annual)::float AS median,
                   percentile_cont(0.75) WITHIN GROUP (ORDER BY wage_annual)::float AS p75
            FROM m
        ),
        top AS (
            SELECT employer_id, count(*) AS filings, coalesce(sum(new_employment), 0) AS new_employment,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY wage_annual)::float AS median_wage
            FROM m GROUP BY employer_id ORDER BY filings DESC LIMIT %(limit)s
        )
        SELECT s.*, e.id, e.display_name AS name, e.state, e.likely_cap_exempt,
               t.filings, t.new_employment, t.median_wage
        FROM summary s
        LEFT JOIN top t ON TRUE
        LEFT JOIN employers e ON e.id = t.employer_id
        ORDER BY t.filings DESC NULLS LAST
    """, params)
    summary = rows[0]
    employers = [r for r in rows if r["id"] is not None]
    return {
        "query": q.strip(), "state": params["state"],
        "total_filings": summary["total_filings"], "employers_count": summary["employers_count"],
        "salary": {k: summary[k] for k in ("p25", "median", "p75")},
        "employers": employers,
    }
