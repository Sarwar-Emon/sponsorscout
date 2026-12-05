"""Shapes of the JSON the API returns (also used for the /docs page)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class EmployerSummary(BaseModel):
    id: int
    name: str
    city: str | None
    state: str | None
    likely_cap_exempt: bool
    total_filings: int
    new_employment: int
    new_hire_share: float | None      # 0..1 - how many filings were brand-new H-1B workers
    median_wage: float | None
    last_year: int | None
    perm_filings: int = 0             # green card (PERM) certifications


class EmployerList(BaseModel):
    total: int
    results: list[EmployerSummary]


class YearStat(BaseModel):
    fiscal_year: int
    filings: int
    new_employment: int
    median_wage: float | None


class CountItem(BaseModel):
    label: str
    filings: int
    median_wage: float | None = None


class WageLevel(BaseModel):
    level: str          # I, II, III, IV
    filings: int
    share: float


class SalaryRange(BaseModel):
    p25: float | None
    median: float | None
    p75: float | None


class GreenCard(BaseModel):
    filings: int
    median_wage: float | None
    years: list[CountItem]            # label = fiscal year
    top_jobs: list[CountItem]


class EmployerDetail(EmployerSummary):
    naics_code: str | None
    total_positions: int
    first_year: int | None
    salary: SalaryRange
    years: list[YearStat]
    top_jobs: list[CountItem]
    top_locations: list[CountItem]
    wage_levels: list[WageLevel]
    green_card: GreenCard


class Filing(BaseModel):
    case_number: str
    fiscal_year: int
    job_title: str | None
    soc_title: str | None
    worksite_city: str | None
    worksite_state: str | None
    wage_annual: float | None
    wage_level: str | None
    new_employment: int | None


class FilingList(BaseModel):
    total: int
    results: list[Filing]


class RoleEmployer(BaseModel):
    id: int
    name: str
    state: str | None
    likely_cap_exempt: bool
    filings: int
    new_employment: int
    median_wage: float | None


class RoleSearch(BaseModel):
    query: str
    state: str | None
    total_filings: int
    employers_count: int
    salary: SalaryRange
    employers: list[RoleEmployer]


class Overview(BaseModel):
    fiscal_years: list[int]
    total_filings: int
    total_employers: int
    cap_exempt_employers: int
    median_wage: float | None
    green_card_employers: int = 0
    green_card_filings: int = 0
    top_employers: list[EmployerSummary]
    top_states: list[CountItem]


class LevelThreshold(BaseModel):
    level: str              # I, II, III, IV
    entries: int            # lottery entries under the 2026 weighted selection
    wage: float | None      # estimated yearly wage needed to reach this level
    filings: int            # how many filings this estimate is based on


class OfferSponsor(BaseModel):
    id: int
    name: str
    filings: int
    median_wage: float | None


class OfferCheck(BaseModel):
    job: str
    salary: float
    found: bool
    soc_code: str | None = None
    soc_title: str | None = None
    scope: str | None = None          # "Austin, TX" / "Texas" / "United States"
    asked_scope: str | None = None    # the place the student asked for (differs from scope if too few filings)
    fiscal_year: int | None = None    # newest year, the only one used for the comparison
    filings: int = 0
    percentile: float | None = None   # 0..1 share of similar offers BELOW this salary
    salary_range: SalaryRange | None = None
    levels: list[LevelThreshold] = []
    estimated_level: str | None = None   # I..IV, or "below I"
    entries: int | None = None
    top_sponsors: list[OfferSponsor] = []


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=300)


class AskResponse(BaseModel):
    question: str
    answer: str
    sql: str | None
    columns: list[str]
    rows: list[list[Any]]
    row_count: int
    timings: dict[str, int] = {}      # how long each step took (milliseconds)
