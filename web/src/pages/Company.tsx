// One company's page: does it sponsor, how much, for which jobs, what pay.
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type EmployerDetail } from "../api/client";
import ApplyLinks from "../components/ApplyLinks";
import { BarList, SalaryBand, WageLevels, YearChart } from "../components/Charts";
import { Pager } from "../components/Filters";
import { ErrorBox, Loading } from "../components/Status";
import { hiringSignal, money, niceName, num, pct } from "../lib/format";
import { useApi } from "../lib/useApi";
import "../styles/company.css";

const FILINGS_PAGE = 15;

export default function Company() {
  const id = Number(useParams().id);
  const { data: e, error, loading } = useApi((s) => api.employer(id, s), [id]);

  if (loading) return <Loading text="Loading company…" />;
  if (error) return <ErrorBox message={error} />;
  if (!e) return null;

  const signal = hiringSignal(e.new_hire_share);
  const years = e.years.map((y) => y.fiscal_year);
  const yearText = years.length > 1 ? `FY${years[0]}–FY${years[years.length - 1]}` : `FY${years[0]}`;

  return (
    <>
      <p className="crumbs">
        <Link to="/companies">Companies</Link> / {niceName(e.name)}
      </p>

      <section className="co-head">
        <div>
          <h1>{niceName(e.name)}</h1>
          <p className="muted">
            {[e.city, e.state].filter(Boolean).join(", ")}
            {e.naics_code ? ` · industry code ${e.naics_code}` : ""}
          </p>
          <div className="verdict">
            <span className="stamp stamp-big">✓ Sponsors H-1B</span>
            <p>
              <strong>{num(e.total_filings)}</strong> certified H-1B filings in {yearText}, covering{" "}
              <strong>{num(e.total_positions)}</strong> positions.
            </p>
          </div>
          {e.likely_cap_exempt && (
            <div className="note note-blue">
              <strong>Likely no lottery.</strong> This looks like a university or nonprofit research employer. These are
              often <em>cap-exempt</em>: they can sponsor H-1B any time of year without the lottery. Confirm with the
              employer — this is a guess from the name and industry.
            </div>
          )}
        </div>
        <dl className="co-nums">
          <div>
            <dt>New hires</dt>
            <dd>{pct(e.new_hire_share)}</dd>
          </div>
          <div>
            <dt>Median pay</dt>
            <dd>{money(e.median_wage)}</dd>
          </div>
          <div>
            <dt>Brand-new H-1B workers</dt>
            <dd>{num(e.new_employment)}</dd>
          </div>
        </dl>
      </section>

      {signal && <div className={`note note-${signal.tone}`}>{signal.text}</div>}
      <Trend years={e.years} />

      <ApplyLinks company={e.name} jobs={e.top_jobs} places={e.top_locations} />

      <section className="co-grid">
        <div className="panel">
          <h2>Filings per year</h2>
          <YearChart years={e.years} />
        </div>
        <div className="panel">
          <h2>Salary range</h2>
          <SalaryBand s={e.salary} />
          <h3 className="sub">Wage levels</h3>
          <p className="muted small">
            Since 2026 the H-1B lottery gives higher wage levels better odds. Level I = entry, IV = most senior.
          </p>
          <WageLevels levels={e.wage_levels} />
        </div>
        <div className="panel">
          <h2>Top jobs sponsored</h2>
          <BarList items={e.top_jobs} />
        </div>
        <div className="panel">
          <h2>Top work locations</h2>
          <BarList items={e.top_locations} />
        </div>
      </section>

      <GreenCardPanel e={e} />

      <FilingsTable id={e.id} />
    </>
  );
}

// Does this company also sponsor green cards (PERM)?
function GreenCardPanel({ e }: { e: EmployerDetail }) {
  const gc = e.green_card;
  return (
    <section className={`panel gc ${gc.filings ? "gc-yes" : "gc-no"}`}>
      <div className="gc-head">
        <div>
          <h2>Green card sponsorship</h2>
          {gc.filings > 0 ? (
            <p>
              <span className="stamp stamp-gold">✓ Sponsors green cards</span>{" "}
              <strong>{num(gc.filings)}</strong> certified green card (PERM) labor certifications
              {gc.median_wage ? <>, median pay {money(gc.median_wage)}</> : null}. A good sign if you want to stay long term.
            </p>
          ) : (
            <p className="muted">
              No green card (PERM) filings found for this company in our data. It may file under another legal name, or not
              sponsor green cards — ask the employer.
            </p>
          )}
        </div>
      </div>
      {gc.filings > 0 && (
        <div className="gc-grid">
          <div>
            <h3 className="sub">By year</h3>
            <BarList items={gc.years.map((y) => ({ ...y, label: `FY${y.label}` }))} showPay={false} />
          </div>
          <div>
            <h3 className="sub">Top jobs sponsored for green cards</h3>
            <BarList items={gc.top_jobs} />
          </div>
        </div>
      )}
    </section>
  );
}

// Is the company sponsoring more or less than the year before?
function Trend({ years }: { years: { fiscal_year: number; filings: number }[] }) {
  // US fiscal year starts Oct 1; a year that isn't over yet would look like a drop
  const now = new Date();
  const currentFY = now.getMonth() >= 9 ? now.getFullYear() + 1 : now.getFullYear();
  const full = years.filter((y) => y.fiscal_year < currentFY);
  if (full.length < 2) return null;
  const [prev, last] = full.slice(-2);
  if (prev.filings === 0) return null;
  const change = (last.filings - prev.filings) / prev.filings;
  const pctText = `${Math.abs(Math.round(change * 100))}%`;
  if (Math.abs(change) < 0.05)
    return <p className="trend">About the same number of filings in FY{last.fiscal_year} as in FY{prev.fiscal_year}.</p>;
  return (
    <p className={`trend ${change > 0 ? "up" : "down"}`}>
      {change > 0 ? "▲" : "▼"} {pctText} {change > 0 ? "more" : "fewer"} filings in FY{last.fiscal_year} than in FY{prev.fiscal_year}
      {change < 0 ? " — sponsoring less than before." : " — sponsoring more than before."}
    </p>
  );
}

function FilingsTable({ id }: { id: number }) {
  const [title, setTitle] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading } = useApi(
    (s) => api.filings(id, { title: query, limit: FILINGS_PAGE, offset: (page - 1) * FILINGS_PAGE }, s),
    [id, query, page],
  );

  return (
    <section className="panel filings">
      <div className="sec-head">
        <h2>Individual filings</h2>
        <form
          className="inline-search"
          onSubmit={(ev) => {
            ev.preventDefault();
            setPage(1);
            setQuery(title.trim());
          }}
        >
          <input value={title} onChange={(ev) => setTitle(ev.target.value)} placeholder="Filter by job title" aria-label="Filter by job title" />
          <button className="btn btn-small" type="submit">
            Filter
          </button>
        </form>
      </div>
      {loading && <Loading />}
      {error && <ErrorBox message={error} />}
      {data && (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Job title</th>
                  <th>Location</th>
                  <th className="r">Salary</th>
                  <th>Level</th>
                  <th>Type</th>
                  <th>Year</th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((f) => (
                  <tr key={f.case_number}>
                    <td>{f.job_title}</td>
                    <td>{[f.worksite_city, f.worksite_state].filter(Boolean).join(", ")}</td>
                    <td className="r">{money(f.wage_annual)}</td>
                    <td>{f.wage_level ?? "—"}</td>
                    <td>{f.new_employment ? <span className="pill pill-green">New hire</span> : <span className="pill">Renewal / other</span>}</td>
                    <td>FY{f.fiscal_year}</td>
                  </tr>
                ))}
                {data.results.length === 0 && (
                  <tr>
                    <td colSpan={6} className="muted">
                      No filings match “{query}”.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <Pager page={page} pages={Math.ceil(data.total / FILINGS_PAGE)} onPage={setPage} />
        </>
      )}
    </section>
  );
}
