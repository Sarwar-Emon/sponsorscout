"""
Step 1: read the government Excel files and turn them into one clean table.

    python -m pipeline.ingest

Reads every  data/raw/LCA_Disclosure_Data_*.xlsx  file, keeps only the
columns we need, keeps only H-1B filings that were certified, cleans names
and wages, and saves the result to  data/processed/lca.parquet .

The Excel files are big (500k+ rows each). Reading one takes a few minutes.
Each file is cached as parquet, so the second run is fast.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

import pandas as pd

from pipeline.clean import (
    annual_wage,
    clean_fein,
    fiscal_year,
    likely_cap_exempt,
    normalize_name,
)

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
CACHE = PROCESSED / "cache"

# Only the columns we use (the file has ~98). Reading fewer = faster + less RAM.
COLUMNS = [
    "CASE_NUMBER", "CASE_STATUS", "DECISION_DATE", "VISA_CLASS",
    "JOB_TITLE", "SOC_CODE", "SOC_TITLE", "FULL_TIME_POSITION",
    "TOTAL_WORKER_POSITIONS", "NEW_EMPLOYMENT", "CONTINUED_EMPLOYMENT",
    "CHANGE_EMPLOYER",
    "EMPLOYER_NAME", "EMPLOYER_CITY", "EMPLOYER_STATE", "EMPLOYER_FEIN", "NAICS_CODE",
    "WORKSITE_CITY", "WORKSITE_STATE",
    "WAGE_RATE_OF_PAY_FROM", "WAGE_UNIT_OF_PAY",
    "PREVAILING_WAGE", "PW_UNIT_OF_PAY", "PW_WAGE_LEVEL",
]

KEEP_STATUS = {"CERTIFIED", "CERTIFIED-WITHDRAWN"}


def _read_one(path: Path, columns: list[str] = COLUMNS) -> pd.DataFrame:
    """Read one Excel file (or its parquet cache), keeping only `columns`."""
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / (path.stem + ".parquet")
    if cached.exists() and cached.stat().st_mtime >= path.stat().st_mtime:
        return pd.read_parquet(cached)

    t = time.time()
    print(f"  reading {path.name} (this can take a few minutes)...", flush=True)
    if path.suffix.lower() == ".csv":
        df = pd.read_csv(path, dtype=str, usecols=lambda c: c.strip().upper() in columns)
    else:
        df = pd.read_excel(
            path, dtype=str, engine="openpyxl",
            usecols=lambda c: str(c).strip().upper() in columns,
        )
    df.columns = [str(c).strip().upper() for c in df.columns]
    missing = [c for c in columns if c not in df.columns]
    for c in missing:            # older files may miss a column or two
        df[c] = None
    df = df[columns]
    df.to_parquet(cached, index=False)
    print(f"    {len(df):,} rows in {time.time() - t:.0f}s", flush=True)
    return df


def _yes(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip().str.upper().isin({"Y", "YES", "1", "TRUE"})


def _positive_int(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").fillna(0).clip(lower=0).astype(int)


def transform(df: pd.DataFrame) -> pd.DataFrame:
    """Raw government rows -> clean rows (one per certified H-1B filing)."""
    df = df.copy()
    status = df["CASE_STATUS"].fillna("").str.strip().str.upper()
    visa = df["VISA_CLASS"].fillna("").str.strip().str.upper()
    df = df[status.isin(KEEP_STATUS) & (visa == "H-1B")]
    df = df.drop_duplicates("CASE_NUMBER")

    out = pd.DataFrame({
        "case_number": df["CASE_NUMBER"].str.strip(),
        "fiscal_year": pd.to_datetime(df["DECISION_DATE"], errors="coerce").map(fiscal_year),
        "employer_name": df["EMPLOYER_NAME"].fillna("").str.strip(),
        "employer_city": df["EMPLOYER_CITY"].fillna("").str.strip().str.title(),
        "employer_state": df["EMPLOYER_STATE"].fillna("").str.strip().str.upper(),
        "employer_fein": df["EMPLOYER_FEIN"].map(clean_fein),
        "naics_code": df["NAICS_CODE"].fillna("").str.replace(r"\D", "", regex=True),
        "job_title": df["JOB_TITLE"].fillna("").str.strip().str.title(),
        "soc_code": df["SOC_CODE"].fillna("").str.strip(),
        "soc_title": df["SOC_TITLE"].fillna("").str.strip().str.title(),
        "full_time": _yes(df["FULL_TIME_POSITION"]),
        "positions": _positive_int(df["TOTAL_WORKER_POSITIONS"]),
        "new_employment": _positive_int(df["NEW_EMPLOYMENT"]),
        "continued_employment": _positive_int(df["CONTINUED_EMPLOYMENT"]),
        "change_employer": _positive_int(df["CHANGE_EMPLOYER"]),
        "worksite_city": df["WORKSITE_CITY"].fillna("").str.strip().str.title(),
        "worksite_state": df["WORKSITE_STATE"].fillna("").str.strip().str.upper(),
        "wage_annual": [annual_wage(a, u) for a, u in zip(df["WAGE_RATE_OF_PAY_FROM"], df["WAGE_UNIT_OF_PAY"])],
        "prevailing_wage_annual": [annual_wage(a, u) for a, u in zip(df["PREVAILING_WAGE"], df["PW_UNIT_OF_PAY"])],
        "wage_level": df["PW_WAGE_LEVEL"].fillna("").str.strip().str.upper().where(
            lambda s: s.isin({"I", "II", "III", "IV"}), None
        ),
    })
    out = out[out["fiscal_year"].notna() & (out["employer_name"] != "")]
    out["fiscal_year"] = out["fiscal_year"].astype(int)
    out["name_key"] = out["employer_name"].map(normalize_name)

    # One id per real company: tax id (FEIN) if we have it, else the cleaned name.
    out["employer_key"] = [
        f"FEIN:{f}" if f else f"NAME:{n}" for f, n in zip(out["employer_fein"], out["name_key"])
    ]
    out["likely_cap_exempt"] = [
        likely_cap_exempt(n, c) for n, c in zip(out["employer_name"], out["naics_code"])
    ]
    return out.reset_index(drop=True)


def find_files(folder: Path = RAW) -> list[Path]:
    files = sorted(
        p for p in folder.glob("*")
        if p.suffix.lower() in {".xlsx", ".csv"} and re.search(r"LCA", p.name, re.I)
        and not p.name.startswith("~$")
    )
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Clean DOL H-1B (LCA) files")
    ap.add_argument("--raw", type=Path, default=RAW, help="folder with the downloaded files")
    ap.add_argument("--out", type=Path, default=PROCESSED / "lca.parquet")
    args = ap.parse_args(argv)

    files = find_files(args.raw)
    if not files:
        print(f"No LCA files found in {args.raw}.\n"
              "Download them first - see README.md, step 2.")
        return 1

    from pipeline import perm   # green card (PERM) files, if you downloaded any
    perm.ingest_folder(args.raw, args.out.parent / "perm.parquet")

    print(f"\nH-1B (LCA): found {len(files)} file(s):")
    parts = []
    for f in files:
        raw = _read_one(f)
        clean = transform(raw)
        print(f"    -> {len(clean):,} certified H-1B filings kept")
        parts.append(clean)

    all_rows = pd.concat(parts, ignore_index=True).drop_duplicates("case_number")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    all_rows.to_parquet(args.out, index=False)
    print(f"\nSaved {len(all_rows):,} rows to {args.out}")
    print(all_rows.groupby("fiscal_year").size().rename("filings").to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
