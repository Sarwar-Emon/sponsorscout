from datetime import date

import pytest

from pipeline.clean import (
    annual_wage,
    clean_fein,
    fiscal_year,
    likely_cap_exempt,
    normalize_name,
)


@pytest.mark.parametrize("raw, expected", [
    ("Google LLC", "GOOGLE"),
    ("GOOGLE, L.L.C.", "GOOGLE"),
    ("Google Inc.", "GOOGLE"),
    ("Amazon.com Services LLC", "AMAZONCOM SERVICES"),
    ("The University of Alabama", "UNIVERSITY OF ALABAMA"),
    ("Bank of America, N.A.", "BANK OF AMERICA"),
    ("Deloitte & Touche LLP", "DELOITTE AND TOUCHE"),
    ("Acme Corp dba Acme Labs", "ACME"),
    ("AKA Comp Solutions, Inc.", "AKA COMP SOLUTIONS"),   # real company, name starts with AKA
    ("DBA Consulting LLC", "DBA CONSULTING"),
    ("LLC", "LLC"),
    ("  ", ""),
    (None, ""),
])
def test_normalize_name(raw, expected):
    assert normalize_name(raw) == expected


def test_bank_of_america_keeps_america():
    assert normalize_name("Bank of America Corporation") == "BANK OF AMERICA"


def test_suffix_only_name_is_kept():
    assert normalize_name("LLC") == "LLC"


@pytest.mark.parametrize("raw, expected", [
    ("12-3456789", "123456789"),
    ("123456789", "123456789"),
    ("00-0000000", ""),
    ("", ""),
    (None, ""),
    ("12-345", ""),
])
def test_clean_fein(raw, expected):
    assert clean_fein(raw) == expected


@pytest.mark.parametrize("amount, unit, expected", [
    ("$50.00", "Hour", 104000.0),
    ("120,000", "Year", 120000.0),
    (10000, "Month", 120000.0),
    ("2000", "Week", 104000.0),
    ("4000", "Bi-Weekly", 104000.0),
    ("5", "Year", None),            # typo, too small
    ("50000000", "Year", None),     # typo, too big
    ("abc", "Year", None),
    ("100000", "Fortnight", None),  # unknown unit
    (None, "Year", None),
])
def test_annual_wage(amount, unit, expected):
    assert annual_wage(amount, unit) == expected


@pytest.mark.parametrize("d, fy", [
    (date(2025, 9, 30), 2025),
    (date(2025, 10, 1), 2026),
    (date(2026, 3, 15), 2026),
    ("2025-12-01", 2026),
    (None, None),
    ("not a date", None),
])
def test_fiscal_year(d, fy):
    assert fiscal_year(d) == fy


@pytest.mark.parametrize("name, naics, expected", [
    ("University of Alabama", "", True),
    ("Troy University", None, True),
    ("Board of Regents of the University System of Georgia", "", True),
    ("Some Company", "611310", True),           # college NAICS
    ("Northstar Research Institute", "541715", True),
    ("Google LLC", "541511", False),
    ("College Board Software LLC", "541511", True),  # known false positive: we say "likely"
])
def test_likely_cap_exempt(name, naics, expected):
    assert likely_cap_exempt(name, naics) is expected
