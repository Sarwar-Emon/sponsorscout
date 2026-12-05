"""
SponsorScout API.

Run it:
    uvicorn api.main:app --reload
Then open  http://localhost:8000/docs  to try every endpoint in the browser.
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from api import db
from api.ask.llm import AINotConfigured
from api.ask.service import AskError, RateLimiter, ask
from api.schemas import (
    AskRequest,
    AskResponse,
    EmployerDetail,
    EmployerList,
    FilingList,
    OfferCheck,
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
    # any local dev server (5173, 5174, ...); add your real domain here when you deploy
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Columns shared by every "employer card"
EMPLOYER_COLS = """
    e.id, e.display_name AS name, e.city, e.state, e.likely_cap_exempt,
    e.total_filings, e.new_employment,
    LEAST(1.0, e.new_employment::float / NULLIF(e.total_positions, 0)) AS new_hire_share,
    e.median_wage::float AS median_wage, e.last_year, e.perm_filings
"""

SORTS = {
    "filings": "e.total_filings DESC",
    "new_hires": "e.new_employment DESC, e.total_filings DESC",
    "wage": "e.median_wage DESC NULLS LAST, e.total_filings DESC",
    "green_cards": "e.perm_filings DESC, e.total_filings DESC",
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
               (SELECT array_agg(DISTINCT fiscal_year ORDER BY fiscal_year) FROM filings) AS fiscal_years,
               (SELECT count(*) FROM employers WHERE perm_filings > 0)  AS green_card_employers,
               (SELECT count(*) FROM perm_filings)                     AS green_card_filings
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
    green_card: bool = Query(False, description="Only employers that also sponsored green cards (PERM)"),
    sort: str | None = Query(None, description="filings | new_hires | wage | green_cards (default: best match)"),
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
          AND (NOT %(gc)s OR e.perm_filings > 0)
        ORDER BY {order}
        LIMIT %(limit)s OFFSET %(offset)s
    """, {"q": key, "state": st, "cap": cap_exempt, "gc": green_card, "limit": limit, "offset": offset})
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
    gc = db.one_row("""
        SELECT count(*) AS filings,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY wage_annual)::float AS median_wage
        FROM perm_filings WHERE employer_id = %(id)s
    """, p)
    gc_years = db.all_rows("""
        SELECT fiscal_year::text AS label, count(*) AS filings
        FROM perm_filings WHERE employer_id = %(id)s GROUP BY fiscal_year ORDER BY fiscal_year
    """, p)
    gc_jobs = db.all_rows("""
        SELECT job_title AS label, count(*) AS filings,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY wage_annual)::float AS median_wage
        FROM perm_filings WHERE employer_id = %(id)s AND job_title <> ''
        GROUP BY job_title ORDER BY filings DESC LIMIT 8
    """, p)
    return {**emp, "salary": salary, "years": years, "top_jobs": jobs,
            "top_locations": places, "wage_levels": levels,
            "green_card": {**gc, "years": gc_years, "top_jobs": gc_jobs}}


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


# ---------------------------------------------------------------------------
LEVELS = ["I", "II", "III", "IV"]
MIN_FILINGS = 30   # need at least this many filings to trust a city / state estimate


@app.get("/offer-check", response_model=OfferCheck, tags=["offer"])
def offer_check(
    job: str = Query(..., min_length=2, description="Job title of your offer, e.g. 'Data Scientist'"),
    salary: float = Query(..., gt=10_000, lt=2_000_000, description="Yearly salary offered (USD)"),
    state: str | None = Query(None, description="Work state, e.g. TX"),
    city: str | None = Query(None, description="Work city, e.g. Austin (optional)"),
):
    """Compare a job offer with similar H-1B offers, and ESTIMATE its wage level (I-IV).

    Since 2026 the H-1B lottery is weighted by wage level: Level I = 1 entry ... Level IV = 4 entries.
    The official level uses DOL's OEWS wage tables for the exact occupation (SOC) and area.
    We estimate those thresholds from the prevailing wages written in real filings
    for the same occupation and place - so treat it as a guide, not an official answer.
    """
    st = _state(state)
    city_clean = (city or "").strip().title() or None
    pat = f"%{job.strip()}%"
    out = {"job": job.strip(), "salary": salary, "found": False}

    # 1) which occupation (SOC) does this job title usually map to?
    soc = db.one_row("""
        SELECT soc_code, soc_title, count(*) AS n
        FROM filings
        WHERE (job_title ILIKE %(pat)s OR soc_title ILIKE %(pat)s) AND soc_code <> ''
        GROUP BY soc_code, soc_title ORDER BY n DESC LIMIT 1
    """, {"pat": pat})
    if not soc:
        return out

    # 2) use only the NEWEST fiscal year: salaries and prevailing wages go up every year,
    #    so mixing in older years would make the level thresholds too low.
    fy = db.one_row("SELECT max(fiscal_year) AS fy FROM filings WHERE soc_code = %(soc)s",
                    {"soc": soc["soc_code"]})["fy"]

    # 3) pick the most local area that has enough data
    scopes = []
    if st and city_clean:
        scopes.append(("worksite_state = %(st)s AND worksite_city = %(city)s", f"{city_clean}, {st}"))
    if st:
        scopes.append(("worksite_state = %(st)s", _STATE_NAMES.get(st, st)))
    scopes.append(("TRUE", "United States"))

    scopes = [(f"fiscal_year = %(fy)s AND {w}", lab) for w, lab in scopes]
    params = {"soc": soc["soc_code"], "st": st, "city": city_clean, "salary": salary, "fy": fy}
    asked_for = scopes[0][1]                 # the place the student typed, e.g. "Troy, AL"
    where, label = scopes[-1]
    for w, lab in scopes:
        n = db.one_row(f"SELECT count(*) AS n FROM filings WHERE soc_code = %(soc)s AND {w}", params)["n"]
        if n >= MIN_FILINGS:
            where, label = w, lab
            break

    # 4) where does this salary sit among similar offers?
    stats = db.one_row(f"""
        SELECT count(*) AS n,
               avg((wage_annual < %(salary)s)::int)::float AS pct,
               percentile_cont(0.25) WITHIN GROUP (ORDER BY wage_annual)::float AS p25,
               percentile_cont(0.50) WITHIN GROUP (ORDER BY wage_annual)::float AS median,
               percentile_cont(0.75) WITHIN GROUP (ORDER BY wage_annual)::float AS p75
        FROM filings WHERE soc_code = %(soc)s AND {where} AND wage_annual IS NOT NULL
    """, params)

    # 5) estimated wage needed for each level = median prevailing wage at that level
    rows = db.all_rows(f"""
        SELECT wage_level AS level, count(*) AS n,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY prevailing_wage_annual)::float AS wage
        FROM filings
        WHERE soc_code = %(soc)s AND {where} AND wage_level IS NOT NULL AND prevailing_wage_annual IS NOT NULL
        GROUP BY wage_level
    """, params)
    by_level = {r["level"]: r for r in rows}
    levels, floor = [], 0.0
    for i, lv in enumerate(LEVELS, start=1):
        r = by_level.get(lv)
        wage = r["wage"] if r else None
        if wage is not None:
            wage = max(wage, floor)          # levels must go up
            floor = wage
        levels.append({"level": lv, "entries": i, "wage": wage, "filings": r["n"] if r else 0})

    known = [l for l in levels if l["wage"] is not None]
    reached = [l for l in known if salary >= l["wage"]]
    if reached:
        est = reached[-1]["level"]
        entries = reached[-1]["entries"]
    elif known:
        est, entries = "below I", None
    else:
        est, entries = None, None

    sponsors = db.all_rows(f"""
        SELECT e.id, e.display_name AS name, count(*) AS filings,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY f.wage_annual)::float AS median_wage
        FROM filings f JOIN employers e ON e.id = f.employer_id
        WHERE f.soc_code = %(soc)s AND {where.replace("worksite_", "f.worksite_").replace("fiscal_year", "f.fiscal_year")}
        GROUP BY e.id ORDER BY filings DESC LIMIT 8
    """, params)

    return {
        **out, "found": True,
        "soc_code": soc["soc_code"], "soc_title": soc["soc_title"], "scope": label, "asked_scope": asked_for, "fiscal_year": fy,
        "filings": stats["n"], "percentile": stats["pct"],
        "salary_range": {k: stats[k] for k in ("p25", "median", "p75")},
        "levels": levels, "estimated_level": est, "entries": entries,
        "top_sponsors": sponsors,
    }


_STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming", "PR": "Puerto Rico", "GU": "Guam",
}


# ---------------------------------------------------------------------------
_ask_limit = RateLimiter(per_hour=30)


@app.post("/ask", response_model=AskResponse, tags=["ai"])
def ask_question(body: AskRequest, request: Request):
    """Ask a question in plain English. AI (Gemini) writes a safe read-only SQL query,
    we run it, and the AI explains the result. Needs GEMINI_API_KEY in .env."""
    who = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "?")
    if not _ask_limit.allow(who):
        raise HTTPException(429, "Too many questions. Please wait a bit and try again.")
    try:
        return ask(body.question)
    except AINotConfigured as e:
        raise HTTPException(503, str(e))
    except AskError as e:
        raise HTTPException(422, str(e))
