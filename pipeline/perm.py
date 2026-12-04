"""
Green card sponsors: DOL PERM disclosure files.

Before most companies can sponsor a worker's green card (employment-based),
they must get a PERM labor certification. DOL publishes all decisions.

This module reads  data/raw/PERM_Disclosure_Data_*.xlsx , keeps CERTIFIED cases,
and saves  data/processed/perm.parquet . It runs automatically as part of
`python -m pipeline.ingest`.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from pipeline.clean import annual_wage, clean_fein, fiscal_year, normalize_name

# Columns of the PERM file for the new Form 9089 (June 2023 onward)
PERM_COLUMNS = [
    "CASE_NUMBER", "CASE_STATUS", "DECISION_DATE",
    "EMP_BUSINESS_NAME", "EMP_CITY", "EMP_STATE", "EMP_FEIN", "EMP_NAICS",
    "JOB_TITLE", "PWD_SOC_CODE", "PWD_SOC_TITLE",
    "JOB_OPP_WAGE_FROM", "JOB_OPP_WAGE_PER",
    "PRIMARY_WORKSITE_CITY", "PRIMARY_WORKSITE_STATE",
]

# Older PERM files (old Form 9089, before June 2023) use different names.
OLD_TO_NEW = {
    "EMPLOYER_NAME": "EMP_BUSINESS_NAME",
    "EMPLOYER_CITY": "EMP_CITY",
    "EMPLOYER_STATE_PROVINCE": "EMP_STATE",
    "EMPLOYER_FEIN": "EMP_FEIN",
    "NAICS_CODE": "EMP_NAICS",
    "PW_SOC_CODE": "PWD_SOC_CODE",
    "PW_SOC_TITLE": "PWD_SOC_TITLE",
    "WAGE_OFFER_FROM": "JOB_OPP_WAGE_FROM",
    "WAGE_OFFER_UNIT_OF_PAY": "JOB_OPP_WAGE_PER",
    "WORKSITE_CITY": "PRIMARY_WORKSITE_CITY",
    "WORKSITE_STATE": "PRIMARY_WORKSITE_STATE",
}
READ_COLUMNS = PERM_COLUMNS + list(OLD_TO_NEW)

KEEP_STATUS = {"CERTIFIED", "CERTIFIED-EXPIRED"}


def unify_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Make old-form and new-form PERM files look the same."""
    df = df.copy()
    for old, new in OLD_TO_NEW.items():
        if old in df.columns:
            if new not in df.columns:
                df[new] = None
            df[new] = df[new].where(df[new].notna() & (df[new].astype(str).str.strip() != ""), df[old])
    return df[PERM_COLUMNS]


def find_perm_files(folder: Path) -> list[Path]:
    return sorted(
        p for p in folder.glob("*")
        if p.suffix.lower() in {".xlsx", ".csv"} and re.search(r"PERM", p.name, re.I)
        and not re.search(r"(record|layout|appendix|statistic)", p.name, re.I)
        and not p.name.startswith("~$")
    )


def transform_perm(df: pd.DataFrame) -> pd.DataFrame:
    """Raw PERM rows -> clean rows (one per certified green card labor certification)."""
    df = unify_columns(df)
    status = df["CASE_STATUS"].fillna("").str.strip().str.upper().str.replace(" ", "")
    df = df[status.isin(KEEP_STATUS)].drop_duplicates("CASE_NUMBER")

    out = pd.DataFrame({
        "case_number": df["CASE_NUMBER"].str.strip(),
        "fiscal_year": pd.to_datetime(df["DECISION_DATE"], errors="coerce").map(fiscal_year),
        "employer_name": df["EMP_BUSINESS_NAME"].fillna("").str.strip(),
        "employer_fein": df["EMP_FEIN"].map(clean_fein),
        "job_title": df["JOB_TITLE"].fillna("").str.strip().str.title(),
        "soc_code": df["PWD_SOC_CODE"].fillna("").str.strip(),
        "soc_title": df["PWD_SOC_TITLE"].fillna("").str.strip().str.title(),
        "worksite_city": df["PRIMARY_WORKSITE_CITY"].fillna("").str.strip().str.title(),
        "worksite_state": df["PRIMARY_WORKSITE_STATE"].fillna("").str.strip().str.upper(),
        "wage_annual": [annual_wage(a, u) for a, u in zip(df["JOB_OPP_WAGE_FROM"], df["JOB_OPP_WAGE_PER"])],
    })
    out = out[out["fiscal_year"].notna() & (out["employer_name"] != "")]
    out["fiscal_year"] = out["fiscal_year"].astype(int)
    out["name_key"] = out["employer_name"].map(normalize_name)
    out["employer_key"] = [
        f"FEIN:{f}" if f else f"NAME:{n}" for f, n in zip(out["employer_fein"], out["name_key"])
    ]
    return out.reset_index(drop=True)


def ingest_folder(raw: Path, out: Path) -> int:
    """Read every PERM file in `raw`, save clean rows to `out`. Returns row count."""
    from pipeline.ingest import _read_one

    files = find_perm_files(raw)
    if not files:
        print("Green card (PERM): no files found - skipping. "
              "(Optional: download PERM_Disclosure_Data_FY*.xlsx into data/raw/)")
        if out.exists():
            out.unlink()       # don't keep stale green card data
        return 0

    print(f"Green card (PERM): found {len(files)} file(s):")
    parts = []
    for f in files:
        clean = transform_perm(_read_one(f, READ_COLUMNS))
        print(f"    -> {len(clean):,} certified green card (PERM) cases kept")
        parts.append(clean)
    rows = pd.concat(parts, ignore_index=True).drop_duplicates("case_number")
    out.parent.mkdir(parents=True, exist_ok=True)
    rows.to_parquet(out, index=False)
    print(f"  saved {len(rows):,} PERM rows to {out}")
    return len(rows)
