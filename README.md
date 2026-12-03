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
| 2 | API (FastAPI): search companies, company details, role stats | next |
| 3 | Frontend (React): search, company page with charts, no-lottery list | |
| 4 | Lottery odds checker (wage level I–IV) | |
| 5 | Job feed + resume match | |
| 6 | Deploy | |

---

## Where the data comes from

**U.S. Department of Labor — LCA disclosure data (H-1B).**
Every company must file a Labor Condition Application (LCA) before it can hire an
H-1B worker. DOL publishes all of them: company, job title, salary, work location,
wage level. Page: <https://www.dol.gov/agencies/eta/foreign-labor/performance>

What we keep: only filings that are **H-1B** and **Certified** (or Certified-Withdrawn).

Things to know (shown in the app too):
- An LCA is a step *before* the visa. A certified LCA means the company planned to
  hire an H-1B worker; it does not prove the visa was approved.
- "Likely cap-exempt" is a guess from the company name and industry code.

---

## Project layout

```
sponsorscout/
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

## Tests

```bash
python -m pytest                 # unit + pipeline tests
DATABASE_URL=... python -m pytest   # also runs the PostgreSQL test
```

## Tech

Python · pandas · PostgreSQL (pg_trgm fuzzy search) · Docker · pytest
