# SponsorScout

**Find US employers that actually sponsor H-1B visas — using real government data.**

Built for international students: search a company and see how many H-1B workers it
sponsored, for which jobs, at what salary, in which cities — and find employers that
can hire **without the H-1B lottery** (universities and research institutes).

> ⚠️ SponsorScout shows public data. It is **not legal advice**. Always talk to an
> immigration attorney or your school's international office about your own case.

---

## Status

| Phase | What | Status |
|---|---|---|
| 1 | Data pipeline: DOL files → clean → PostgreSQL | ✅ done |
| 2 | API (FastAPI): search companies, company details, role stats | ✅ done |
| 3 | Frontend (React): search, company page with charts, no-lottery list | ✅ done |
| 4 | "Is my offer fair?" — salary rank + estimated wage level & lottery entries; yearly trend | ✅ done |
| 5 | Green card sponsors (PERM data) | ✅ done |
| 6 | E-Verify check | next |
| 7 | AI chat ("Ask SponsorScout") — Gemini text-to-SQL with safety guard | ✅ done |
| 8 | Deploy + a Google-friendly page per company | |

---

## Where the data comes from

**U.S. Department of Labor — LCA disclosure data (H-1B).**
Every company must file a Labor Condition Application (LCA) before it can hire an
H-1B worker. DOL publishes all of them: company, job title, salary, work location,
wage level. Page: <https://www.dol.gov/agencies/eta/foreign-labor/performance>

What we keep: only filings that are **H-1B** and **Certified** (or Certified-Withdrawn).

**U.S. Department of Labor — PERM disclosure data (green cards).** *Optional.* Before most
employment-based green cards, the employer needs a certified PERM labor certification.
We keep **Certified** and **Certified-Expired** cases and match them to H-1B employers by tax ID
(FEIN), or by cleaned name if there is no tax ID. Both the new Form 9089 layout (June 2023+) and
the older layout work.

Things to know (shown in the app too):
- An LCA is a step *before* the visa. A certified LCA means the company planned to
  hire an H-1B worker; it does not prove the visa was approved.
- "Likely cap-exempt" is a guess from the company name and industry code.

---

## Project layout

```
sponsorscout/
├── web/                React + TypeScript website (Vite)
│   └── src/
│       ├── pages/      Home, Companies, Company, Jobs, NoLottery, About
│       ├── components/ SearchBar, EmployerCard, Charts, Filters, Layout, Status
│       ├── api/        client.ts - every call to the API + data types
│       ├── lib/        formatting helpers, useApi hook
│       └── styles/     CSS, one file per area (global.css = colors & fonts)
├── api/
│   ├── main.py         the API endpoints (FastAPI)
│   ├── ask/            AI chat: prompts.py, llm.py (Gemini), sql_guard.py (safety), service.py
│   ├── schemas.py      shape of every JSON response
│   └── db.py           database connection pool
├── pipeline/
│   ├── clean.py        small cleaning helpers (names, wages, dates, cap-exempt)
│   ├── ingest.py       STEP 1: Excel files → data/processed/lca.parquet
│   ├── load.py         STEP 2: parquet → PostgreSQL tables
│   ├── schema.sql      table definitions
│   ├── indexes.sql     search indexes (fuzzy company-name search)
│   └── make_sample.py  makes a small FAKE file for testing
├── tests/              pytest tests
├── data/
│   ├── raw/            put the downloaded DOL files here (not committed to git)
│   └── processed/      generated files (not committed)
├── docker-compose.yml  PostgreSQL database
├── requirements.txt
└── .env.example
```

### Database tables

| Table | One row per | Used for |
|---|---|---|
| `employers` | company | search, totals, cap-exempt flag |
| `filings` | certified H-1B filing | job titles, salaries, cities, wage levels |
| `employer_year_stats` | company × year | the "filings per year" chart |
| `perm_filings` | certified green card (PERM) case | green card panel on the company page |

**Grouping companies:** the same company appears under many names
("GOOGLE LLC", "Google, L.L.C."). We group by the employer's **tax ID (FEIN)** when it is
present, otherwise by a cleaned name (`normalize_name()` in `clean.py`).

---

## Setup (Mac)

You need: **Python 3.11+** and **Docker Desktop**.

### 1. Install

```bash
cd ~/Desktop/sponsorscout
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
docker compose up -d          # starts PostgreSQL
```

Check everything works with fake data:

```bash
python -m pytest
python -m pipeline.make_sample
python -m pipeline.ingest --raw data/sample
python -m pipeline.load
```

### 2. Download the real data

1. Open <https://www.dol.gov/agencies/eta/foreign-labor/performance>
2. Under **Disclosure Data → LCA Programs (H-1B, H-1B1, E-3)**, download the Excel files,
   for example `LCA_Disclosure_Data_FY2026_Q4.xlsx`.
   For older years, use the **Historical / FLC Data Center** links on the same page.
   Start with the last 3 fiscal years (FY2024, FY2025, FY2026).
3. Move them into `data/raw/`.
4. *(Optional, for green cards)* On the same page, under **PERM Program**, download the
   `PERM_Disclosure_Data_*.xlsx` file(s) and put them in `data/raw/` too.

Each file is large (hundreds of MB). That's normal.

### 3. Run the pipeline

```bash
python -m pipeline.ingest     # reads data/raw/*.xlsx  (a few minutes per file, first time only)
python -m pipeline.load       # loads PostgreSQL (under a minute)
```

### 4. Look at the data

```bash
docker exec -it sponsorscout-db psql -U sponsorscout
```

```sql
-- top 20 sponsors
SELECT display_name, total_filings, new_employment, median_wage
FROM employers ORDER BY total_filings DESC LIMIT 20;

-- fuzzy search (typos ok)
SELECT display_name, total_filings FROM employers
WHERE name_key % 'MICROSFT' ORDER BY similarity(name_key, 'MICROSFT') DESC LIMIT 5;

-- no-lottery employers in Alabama
SELECT display_name, total_filings FROM employers
WHERE likely_cap_exempt AND state = 'AL' ORDER BY total_filings DESC;
```

---

## API (Phase 2)

Start it (database must be running):

```bash
uvicorn api.main:app --reload
```

Open **http://localhost:8000/docs** — every endpoint can be tried in the browser.

| Endpoint | What it gives you |
|---|---|
| `GET /overview` | big numbers for the home page, top 10 sponsors, top states |
| `GET /employers?q=gogle` | company search — typos OK. Filters: `state=TX`, `cap_exempt=true`, `green_card=true`, `sort=filings\|new_hires\|wage\|green_cards`, `limit`, `offset` |
| `GET /employers/{id}` | one company: filings per year, salary range, top jobs, top cities, wage levels I–IV, new-hire share, **green card** filings by year & job |
| `GET /employers/{id}/filings` | the individual filings (filter by `title`, `state`) |
| `GET /roles?q=data scientist&state=TX` | who sponsors this job, how many, and what they pay |
| `GET /offer-check?job=Data Scientist&salary=95000&state=TX&city=Austin` | where the salary ranks among similar H-1B offers + **estimated wage level I–IV** and lottery entries (I=1 … IV=4) |
| `POST /ask` `{"question": "..."}` | AI chat: answer + columns + rows + the SQL (needs `GEMINI_API_KEY`) |
| `GET /health` | is the API + database alive |

Examples:

```bash
curl "http://localhost:8000/employers?q=amazon&limit=3"
curl "http://localhost:8000/employers?cap_exempt=true&state=AL"
curl "http://localhost:8000/roles?q=software%20engineer&state=TX"
```

**new_hire_share** = brand-new H-1B workers ÷ all positions. High = the company hires new
people (good for students switching from F-1/OPT). Low = mostly renewals of existing workers.

Speed (≈500k filings): search < 70 ms, company page < 10 ms, role search 0.3–0.5 s.

## Website (Phase 3)

Needs the API running (see above). In a **second terminal**:

```bash
cd web
npm install        # first time only
npm run dev
```

Open **http://localhost:5173**.

| Page | Address | What it shows |
|---|---|---|
| Home | `/` | search box, headline numbers, biggest sponsors, top states |
| Companies | `/companies?q=google` | search results with filters (state, no-lottery, sort) — shareable URL |
| Company | `/companies/:id` | sponsors? yes/no, filings per year, new hires vs renewals, salary range, wage levels, top jobs & cities, every filing |
| Jobs | `/jobs?q=data scientist&state=TX` | who sponsors this job and what they pay |
| Ask AI | `/ask` | chat: plain-English questions → answer + table + the SQL it ran |
| Offer check | `/offer?job=Data Scientist&salary=95000&state=TX` | "Is my offer fair?" — rank, salary range, estimated wage level, lottery entries |
| No-lottery | `/no-lottery?state=AL` | likely cap-exempt employers |
| About | `/about` | where the data comes from and what it can't tell you |

The API address is set in `web/.env` (`VITE_API_URL`, default `http://localhost:8000`).

### How the wage-level estimate works

Since the FY2027 lottery (March 2026), H-1B selection is **weighted**: Level I = 1 entry, II = 2, III = 3, IV = 4.
The official level is the highest OEWS level the salary reaches for the job's occupation code (SOC) and area.

We don't use the OEWS tables yet. Instead `/offer-check`:
1. finds the most common occupation code (SOC) for the job title,
2. picks the most local area with ≥ 30 filings (city → state → whole U.S.),
3. takes the **median prevailing wage** written in filings at each level as that level's threshold.

It's shown as an *estimate*. A future upgrade: load DOL's OEWS wage tables for exact thresholds.

## AI chat — "Ask SponsorScout"

Ask in plain English, e.g. *"Which companies in Texas sponsor data analysts and pay over $90K?"*

```
question ──► Gemini writes SQL ──► sql_guard checks it ──► Postgres runs it READ-ONLY ──► Gemini explains the rows
```

**Setup:** get a free key at <https://aistudio.google.com/apikey>, then add to `.env`:

```
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=gemini-3.6-flash
```

Test from the terminal: `python -m api.ask "Which 5 companies filed the most H-1Bs?"`

**Safety — AI-written SQL is never trusted:**

| Layer | What it stops |
|---|---|
| `sql_guard.py` (sqlglot) | anything except ONE `SELECT`; tables other than our 4; risky functions (`pg_sleep`, `pg_read_file`, `dblink`…); `SELECT INTO`, row locks; comments removed; max 100 rows |
| `SET TRANSACTION READ ONLY` | any write, even if the guard missed something |
| `statement_timeout = 4s` | slow / expensive queries |
| rate limit (30 questions / hour / visitor) | someone using up your Gemini quota |
| question passed inside `<question>` tags as data | prompt-injection ("ignore your rules…") |

The answer text is written only from the real rows the query returned, and the UI always shows the SQL.
Tests use a **fake AI**, so they run without a key: `tests/test_ask.py`, `tests/test_sql_guard.py`.

## Tests

```bash
python -m pytest        # quick tests (no database needed)
```

Database + API tests use a **separate test database**, so they never touch your real data:

```bash
docker exec sponsorscout-db createdb -U sponsorscout sponsorscout_test     # one time
TEST_DATABASE_URL=postgresql://sponsorscout:sponsorscout@localhost:5433/sponsorscout_test python -m pytest
```

## Tech

React · TypeScript · Vite · Recharts · Python · FastAPI · pandas · PostgreSQL (pg_trgm fuzzy search) · Docker · pytest
