"""
Small cleaning helpers used by the pipeline.

Each function does ONE simple job, so it is easy to test:
  - normalize_name()      "Google, LLC."  -> "GOOGLE"
  - annual_wage()         $50 per Hour    -> 104000.0
  - fiscal_year()         2026-03-15      -> 2026   (US fiscal year starts Oct 1)
  - likely_cap_exempt()   "University of Alabama" -> True
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime

# ---------------------------------------------------------------------------
# Company names
# ---------------------------------------------------------------------------

# Endings that mean "this is a company" but don't change WHICH company it is.
_SUFFIXES = {
    "LLC", "L L C", "INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY",
    "LTD", "LIMITED", "LP", "LLP", "PLLC", "PC", "PLC", "NA",
    "GMBH", "AG", "SA", "BV", "PVT",
}
# NOTE: we do NOT strip words like "AMERICA", "USA" or "GROUP":
# "BANK OF AMERICA" must not become "BANK OF".

# only when something comes BEFORE it: "Acme dba X" -> "Acme", but "AKA Comp Inc" stays
_DBA = re.compile(r"\s+(D/?B/?A|DOING BUSINESS AS|AKA|F/?K/?A)\b.*$")
_NON_ALNUM = re.compile(r"[^A-Z0-9& ]+")
_SPACES = re.compile(r"\s+")


def normalize_name(name: object) -> str:
    """Turn a messy company name into a simple key for grouping.

    "Google LLC" / "GOOGLE, L.L.C." / "Google Inc." -> "GOOGLE"
    "The University of Alabama"                    -> "UNIVERSITY OF ALABAMA"
    """
    if name is None or (isinstance(name, float) and math.isnan(name)):
        return ""
    s = str(name).upper().strip()
    s = _DBA.sub("", s)                      # drop "dba ..." part
    s = s.replace(".", "")                   # L.L.C. -> LLC
    s = _NON_ALNUM.sub(" ", s)               # commas, quotes, etc -> space
    s = s.replace("&", " AND ")
    words = _SPACES.sub(" ", s).strip().split(" ")
    if words and words[0] == "THE":
        words = words[1:]
    # remove company-type endings from the END only ("CO" in the middle stays)
    while len(words) > 1 and words[-1] in _SUFFIXES:
        words.pop()
    # "L L C" written with spaces
    joined = " ".join(words)
    for suf in (" L L C", " L L P"):
        if joined.endswith(suf) and len(joined) > len(suf):
            joined = joined[: -len(suf)]
    joined = joined.strip()
    if not joined:  # never return empty for a real name
        joined = _SPACES.sub(" ", _NON_ALNUM.sub(" ", str(name).upper())).strip()
    return joined


def clean_fein(fein: object) -> str:
    """Employer tax ID -> 9 digits, or "" if missing/masked."""
    if fein is None or (isinstance(fein, float) and math.isnan(fein)):
        return ""
    digits = re.sub(r"\D", "", str(fein))
    if len(digits) != 9 or digits == "000000000" or len(set(digits)) == 1:
        return ""
    return digits


# ---------------------------------------------------------------------------
# Wages
# ---------------------------------------------------------------------------

_PER_YEAR = {
    "HOUR": 2080,        # 40 hours x 52 weeks
    "WEEK": 52,
    "BI-WEEKLY": 26,
    "BIWEEKLY": 26,
    "MONTH": 12,
    "YEAR": 1,
}


def to_number(x: object) -> float | None:
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return None if (isinstance(x, float) and math.isnan(x)) else float(x)
    s = re.sub(r"[^\d.]", "", str(x))
    if not s or s.count(".") > 1:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def annual_wage(amount: object, unit: object) -> float | None:
    """Convert any pay (hourly, weekly, ...) to a yearly number.

    Returns None for obviously broken values (e.g. $5/year or $10M/year),
    so one typo in the government file does not ruin an average.
    """
    value = to_number(amount)
    if value is None or value <= 0:
        return None
    factor = _PER_YEAR.get(str(unit).strip().upper()) if unit is not None else None
    if factor is None:
        return None
    yearly = value * factor
    if yearly < 15_000 or yearly > 2_000_000:
        return None
    return round(yearly, 2)


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------

def fiscal_year(d: object) -> int | None:
    """US government fiscal year: Oct 1 2025 - Sep 30 2026 is FY 2026."""
    if d is None or (isinstance(d, float) and math.isnan(d)):
        return None
    if isinstance(d, str):
        try:
            d = datetime.fromisoformat(d.strip()[:10])
        except ValueError:
            return None
    if isinstance(d, datetime):
        d = d.date()
    if not isinstance(d, date):
        try:  # pandas Timestamp
            d = d.date()  # type: ignore[union-attr]
        except Exception:
            return None
    return d.year + 1 if d.month >= 10 else d.year


# ---------------------------------------------------------------------------
# Cap-exempt (no lottery) employers
# ---------------------------------------------------------------------------

# Universities, their research groups and some nonprofit research orgs can
# sponsor H-1B without the lottery. We can only GUESS from the name / industry,
# so the app always shows this as "likely" and explains why.
_CAP_EXEMPT_WORDS = re.compile(
    r"\b(UNIVERSITY|UNIVERSITIES|COLLEGE|BOARD OF REGENTS|BOARD OF TRUSTEES|"
    r"SCHOOL OF MEDICINE|RESEARCH FOUNDATION|RESEARCH INSTITUTE|"
    r"INSTITUTE OF TECHNOLOGY|NATIONAL LABORATORY|CANCER CENTER|"
    r"CHILDRENS HOSPITAL|COLLEGE OF MEDICINE|MEDICAL SCHOOL)\b"
)

# NAICS 6113 = Colleges, Universities, and Professional Schools
# NAICS 5417 = Scientific Research and Development Services
_CAP_EXEMPT_NAICS = ("6113", "5417")


def likely_cap_exempt(name: object, naics: object = None) -> bool:
    n = normalize_name(name)
    if _CAP_EXEMPT_WORDS.search(n):
        return True
    code = re.sub(r"\D", "", str(naics or ""))
    if code.startswith("6113"):
        return True
    # research org + nonprofit-ish name
    if code.startswith("5417") and re.search(r"\b(FOUNDATION|INSTITUTE)\b", n):
        return True
    return False
