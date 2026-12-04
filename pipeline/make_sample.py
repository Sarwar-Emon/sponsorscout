"""
Make a small FAKE data file that looks like the real government file.

    python -m pipeline.make_sample

Useful for testing the pipeline before (or without) downloading the real
500 MB files. The companies and numbers here are made up.
"""

from __future__ import annotations

import random
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "sample" / "LCA_Disclosure_Data_SAMPLE.xlsx"

# (name variants, FEIN, city, state, naics) - same company written different ways
COMPANIES = [
    (["Acme Cloud LLC", "ACME CLOUD, L.L.C.", "Acme Cloud, LLC."], "111111111", "Seattle", "WA", "541511"),
    (["Bluefin Analytics Inc.", "BLUEFIN ANALYTICS INC"], "222222222", "Austin", "TX", "541512"),
    (["The University of Alabama", "University of Alabama"], "333333333", "Tuscaloosa", "AL", "611310"),
    (["Northstar Research Institute"], "444444444", "Boston", "MA", "541715"),
    (["Peachtree Health Systems, Inc."], "555555555", "Atlanta", "GA", "622110"),
    (["Small Startup Co"], "", "Dallas", "TX", "541511"),
]
JOBS = [
    ("Software Engineer", "15-1252.00", "Software Developers", 95000, 165000),
    ("Data Scientist", "15-2051.00", "Data Scientists", 90000, 150000),
    ("Machine Learning Engineer", "15-1252.00", "Software Developers", 110000, 190000),
    ("Postdoctoral Researcher", "19-1042.00", "Medical Scientists", 55000, 70000),
    ("Assistant Professor", "25-1021.00", "Computer Science Teachers, Postsecondary", 85000, 120000),
]
LEVELS = ["I", "II", "III", "IV"]


def make(n: int = 400, seed: int = 7) -> pd.DataFrame:
    rnd = random.Random(seed)
    rows = []
    for i in range(n):
        names, fein, city, state, naics = rnd.choice(COMPANIES)
        title, soc, soc_title, lo, hi = rnd.choice(JOBS)
        hourly = rnd.random() < 0.1
        yearly = rnd.randint(lo, hi)
        decided = date(2023, 10, 1) + timedelta(days=rnd.randint(0, 3 * 365 - 1))
        status = rnd.choices(["Certified", "Certified - Withdrawn", "Denied", "Withdrawn"], [85, 7, 3, 5])[0]
        status = status.replace(" - ", "-")
        new = rnd.random() < 0.4
        rows.append({
            "CASE_NUMBER": f"I-200-{i:05d}-SAMPLE",
            "CASE_STATUS": status,
            "RECEIVED_DATE": decided - timedelta(days=7),
            "DECISION_DATE": decided,
            "VISA_CLASS": rnd.choices(["H-1B", "E-3 Australian"], [95, 5])[0],
            "JOB_TITLE": title.upper(),
            "SOC_CODE": soc,
            "SOC_TITLE": soc_title,
            "FULL_TIME_POSITION": "Y",
            "TOTAL_WORKER_POSITIONS": 1,
            "NEW_EMPLOYMENT": 1 if new else 0,
            "CONTINUED_EMPLOYMENT": 0 if new else 1,
            "CHANGE_EMPLOYER": 0,
            "EMPLOYER_NAME": rnd.choice(names),
            "EMPLOYER_CITY": city.upper(),
            "EMPLOYER_STATE": state,
            "EMPLOYER_FEIN": f"{fein[:2]}-{fein[2:]}" if fein else "",
            "NAICS_CODE": naics,
            "WORKSITE_CITY": city,
            "WORKSITE_STATE": state,
            "WAGE_RATE_OF_PAY_FROM": f"${yearly / 2080:.2f}" if hourly else f"${yearly:,}.00",
            "WAGE_UNIT_OF_PAY": "Hour" if hourly else "Year",
            "PREVAILING_WAGE": f"{int(yearly * 0.85)}",
            "PW_UNIT_OF_PAY": "Year",
            "PW_WAGE_LEVEL": rnd.choice(LEVELS),
        })
    return pd.DataFrame(rows)


PERM_OUT = ROOT / "data" / "sample" / "PERM_Disclosure_Data_SAMPLE.xlsx"


def make_perm(n: int = 120, seed: int = 11) -> pd.DataFrame:
    """Fake green card (PERM) rows. Acme + Bluefin + University sponsor green cards,
    'Small Startup Co' matches by NAME only, and one company has no H-1B at all."""
    rnd = random.Random(seed)
    who = [
        ("Acme Cloud LLC", "11-1111111", "Seattle", "WA", 40),
        ("Bluefin Analytics Inc.", "22-2222222", "Austin", "TX", 25),
        ("The University of Alabama", "33-3333333", "Tuscaloosa", "AL", 10),
        ("Small Startup Co", "", "Dallas", "TX", 5),
        ("Green Card Only Corp", "99-9999999", "Miami", "FL", 5),
    ]
    names = [w for w in who for _ in range(w[4])]
    rows = []
    for i in range(n):
        name, fein, city, state, _ = rnd.choice(names)
        title, soc, soc_title, lo, hi = rnd.choice(JOBS)
        decided = date(2023, 10, 1) + timedelta(days=rnd.randint(0, 3 * 365 - 1))
        rows.append({
            "CASE_NUMBER": f"G-100-{i:05d}-SAMPLE",
            "CASE_STATUS": rnd.choices(["Certified", "Certified-Expired", "Denied", "Withdrawn"], [80, 8, 6, 6])[0],
            "DECISION_DATE": decided,
            "EMP_BUSINESS_NAME": name,
            "EMP_CITY": city, "EMP_STATE": state, "EMP_FEIN": fein, "EMP_NAICS": "541511",
            "JOB_TITLE": title, "PWD_SOC_CODE": soc, "PWD_SOC_TITLE": soc_title,
            "JOB_OPP_WAGE_FROM": rnd.randint(lo, hi), "JOB_OPP_WAGE_PER": "Year",
            "PRIMARY_WORKSITE_CITY": city, "PRIMARY_WORKSITE_STATE": state,
        })
    return pd.DataFrame(rows)


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    make().to_excel(OUT, index=False)
    make_perm().to_excel(PERM_OUT, index=False)
    print(f"Wrote sample files: {OUT.name}, {PERM_OUT.name}")
    print("Try:  python -m pipeline.ingest --raw data/sample")
    return 0


if __name__ == "__main__":
    sys.exit(main())
