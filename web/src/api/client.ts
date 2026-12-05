// Talks to the SponsorScout API (FastAPI).
// The address comes from .env (VITE_API_URL); default is the local API.

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

/** Full address for an API path. Works for "http://localhost:8000" (local) and "/api" (live site).
 *  Note: new URL("/x", ".../api") would DROP "/api", so we join the strings ourselves. */
export function apiUrl(path: string): URL {
  const base = new URL(API_URL, window.location.origin).href.replace(/\/+$/, "");
  return new URL(base + (path.startsWith("/") ? path : `/${path}`));
}

// ---------- shapes of the data the API sends back ----------

export interface EmployerSummary {
  id: number;
  name: string;
  city: string | null;
  state: string | null;
  likely_cap_exempt: boolean;
  total_filings: number;
  new_employment: number;
  new_hire_share: number | null;
  median_wage: number | null;
  last_year: number | null;
  perm_filings: number; // green card (PERM) certifications
}

export interface EmployerList {
  total: number;
  results: EmployerSummary[];
}

export interface YearStat {
  fiscal_year: number;
  filings: number;
  new_employment: number;
  median_wage: number | null;
}

export interface CountItem {
  label: string;
  filings: number;
  median_wage?: number | null;
}

export interface WageLevel {
  level: string;
  filings: number;
  share: number;
}

export interface SalaryRange {
  p25: number | null;
  median: number | null;
  p75: number | null;
}

export interface GreenCard {
  filings: number;
  median_wage: number | null;
  years: CountItem[];
  top_jobs: CountItem[];
}

export interface EmployerDetail extends EmployerSummary {
  naics_code: string | null;
  total_positions: number;
  first_year: number | null;
  salary: SalaryRange;
  years: YearStat[];
  top_jobs: CountItem[];
  top_locations: CountItem[];
  wage_levels: WageLevel[];
  green_card: GreenCard;
}

export interface Filing {
  case_number: string;
  fiscal_year: number;
  job_title: string | null;
  soc_title: string | null;
  worksite_city: string | null;
  worksite_state: string | null;
  wage_annual: number | null;
  wage_level: string | null;
  new_employment: number | null;
}

export interface FilingList {
  total: number;
  results: Filing[];
}

export interface RoleEmployer {
  id: number;
  name: string;
  state: string | null;
  likely_cap_exempt: boolean;
  filings: number;
  new_employment: number;
  median_wage: number | null;
}

export interface RoleSearch {
  query: string;
  state: string | null;
  total_filings: number;
  employers_count: number;
  salary: SalaryRange;
  employers: RoleEmployer[];
}

export interface Overview {
  fiscal_years: number[];
  total_filings: number;
  total_employers: number;
  cap_exempt_employers: number;
  median_wage: number | null;
  green_card_employers: number;
  green_card_filings: number;
  top_employers: EmployerSummary[];
  top_states: CountItem[];
}

export interface LevelThreshold {
  level: string;
  entries: number;
  wage: number | null;
  filings: number;
}

export interface OfferCheck {
  job: string;
  salary: number;
  found: boolean;
  soc_code: string | null;
  soc_title: string | null;
  scope: string | null;
  asked_scope: string | null;
  fiscal_year: number | null;
  filings: number;
  percentile: number | null;
  salary_range: SalaryRange | null;
  levels: LevelThreshold[];
  estimated_level: string | null;
  entries: number | null;
  top_sponsors: { id: number; name: string; filings: number; median_wage: number | null }[];
}

export interface AskResult {
  question: string;
  answer: string;
  sql: string | null;
  columns: string[];
  rows: (string | number | boolean | null)[][];
  row_count: number;
  timings?: Record<string, number>; // ms: ai_sql_ms, database_ms, ai_answer_ms
}

// ---------- the calls ----------

type Params = Record<string, string | number | boolean | undefined | null>;

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function get<T>(path: string, params: Params = {}, signal?: AbortSignal): Promise<T> {
  const url = apiUrl(path);
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "" && v !== false) url.searchParams.set(k, String(v));
  }
  let res: Response;
  try {
    res = await fetch(url, { signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "Can't reach the SponsorScout API. Is it running?");
  }
  if (!res.ok) {
    const msg = res.status === 404 ? "Not found." : `Something went wrong (${res.status}).`;
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiUrl(path), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Can't reach the SponsorScout API. Is it running?");
  }
  if (!res.ok) {
    let msg = `Something went wrong (${res.status}).`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") msg = j.detail;
      else if (res.status === 422) msg = "Please ask a question between 3 and 300 characters.";
    } catch {
      /* keep default message */
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  ask: (question: string) => post<AskResult>("/ask", { question }),

  overview: (signal?: AbortSignal) => get<Overview>("/overview", {}, signal),

  employers: (
    p: { q?: string; state?: string; cap_exempt?: boolean; green_card?: boolean; sort?: string; limit?: number; offset?: number },
    signal?: AbortSignal,
  ) => get<EmployerList>("/employers", p, signal),

  employer: (id: number, signal?: AbortSignal) => get<EmployerDetail>(`/employers/${id}`, {}, signal),

  filings: (
    id: number,
    p: { title?: string; state?: string; limit?: number; offset?: number },
    signal?: AbortSignal,
  ) => get<FilingList>(`/employers/${id}/filings`, p, signal),

  offerCheck: (p: { job: string; salary: number; state?: string; city?: string }, signal?: AbortSignal) =>
    get<OfferCheck>("/offer-check", p, signal),

  roles: (p: { q: string; state?: string; cap_exempt?: boolean; limit?: number }, signal?: AbortSignal) =>
    get<RoleSearch>("/roles", p, signal),
};
