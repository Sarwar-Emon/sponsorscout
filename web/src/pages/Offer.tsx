// "Is my offer fair?" — compare a job offer with real H-1B offers,
// and estimate its wage level (which decides lottery entries since 2026).
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type OfferCheck } from "../api/client";
import { SalaryBand } from "../components/Charts";
import { StateSelect } from "../components/Filters";
import { Empty, ErrorBox, Loading } from "../components/Status";
import { money, niceName, num, pct } from "../lib/format";
import { useApi } from "../lib/useApi";
import "../styles/offer.css";

const LEVEL_NAME: Record<string, string> = { I: "entry", II: "qualified", III: "experienced", IV: "fully competent" };

export default function Offer() {
  const [params, setParams] = useSearchParams();
  const job = params.get("job") ?? "";
  const salary = Number(params.get("salary") ?? 0);
  const state = params.get("state") ?? "";
  const city = params.get("city") ?? "";

  const [f, setF] = useState({ job, salary: salary ? String(salary) : "", state, city });
  useEffect(() => setF({ job, salary: salary ? String(salary) : "", state, city }), [job, salary, state, city]);

  const ready = job.trim().length >= 2 && salary > 10000;
  const { data, error, loading } = useApi(
    (s) => (ready ? api.offerCheck({ job, salary, state, city }, s) : Promise.resolve(null)),
    [job, salary, state, city],
  );

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const pay = Number(f.salary.replace(/[^\d.]/g, ""));
    const next: Record<string, string> = { job: f.job.trim(), salary: pay ? String(Math.round(pay)) : "" };
    if (f.state) next.state = f.state;
    if (f.city.trim()) next.city = f.city.trim();
    setParams(next);
  }

  return (
    <>
      <h1 className="page-title">Is my offer fair?</h1>
      <p className="lede-sm">
        Compare your job offer with real H-1B offers for the same kind of job, and see your estimated{" "}
        <strong>wage level</strong> — which decides how many chances you get in the H-1B lottery.
      </p>

      <form className="toolbar offer-form" onSubmit={submit}>
        <label className="ctl ctl-grow" htmlFor="o-job">
          <span>Job title</span>
          <input id="o-job" value={f.job} onChange={(e) => setF({ ...f, job: e.target.value })} placeholder="e.g. Data Scientist" required />
        </label>
        <label className="ctl" htmlFor="o-salary">
          <span>Yearly salary (USD)</span>
          <input
            id="o-salary"
            inputMode="numeric"
            value={f.salary}
            onChange={(e) => setF({ ...f, salary: e.target.value })}
            placeholder="e.g. 95000"
            required
          />
        </label>
        <StateSelect id="o-state" value={f.state} onChange={(v) => setF({ ...f, state: v })} />
        <label className="ctl" htmlFor="o-city">
          <span>City (optional)</span>
          <input id="o-city" value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} placeholder="e.g. Austin" />
        </label>
        <button className="btn" type="submit">
          Check my offer
        </button>
      </form>

      {!ready && <HowItWorks />}
      {ready && loading && <Loading text="Comparing with real H-1B offers…" />}
      {error && <ErrorBox message={error} />}
      {ready && data && !loading && !data.found && (
        <Empty title={`We couldn't find filings for “${data.job}”`}>
          <p>Try a more common title, like “Software Engineer”, “Data Analyst” or “Mechanical Engineer”.</p>
        </Empty>
      )}
      {ready && data && !loading && data.found && <Result d={data} />}
    </>
  );
}

function Result({ d }: { d: OfferCheck }) {
  const p = d.percentile ?? 0;
  const verdict =
    p >= 0.75 ? { tone: "good", text: "Strong offer" } : p >= 0.4 ? { tone: "mixed", text: "Typical offer" } : { tone: "low", text: "Below most offers" };
  const below = d.estimated_level === "below I";

  return (
    <div className="offer-result">
      <section className="panel offer-main">
        <p className="kicker">
          {d.soc_title} · {d.scope} · based on {num(d.filings)} H-1B filings{d.fiscal_year ? ` from FY${d.fiscal_year}` : ""}
        </p>
        {d.asked_scope && d.asked_scope !== d.scope && (
          <p className="scope-note">
            ℹ️ Not enough filings in <strong>{d.asked_scope}</strong> for a fair comparison, so we compared with all of{" "}
            <strong>{d.scope}</strong>.
          </p>
        )}
        <div className="offer-verdict">
          <span className={`verdict-chip v-${verdict.tone}`}>{verdict.text}</span>
          <p>
            Your offer of <strong>{money(d.salary)}</strong>{" "}
            {p < 0.05 ? (
              <>
                is <strong>lower than almost all</strong> similar H-1B offers.
              </>
            ) : p > 0.95 ? (
              <>
                is <strong>higher than almost all</strong> similar H-1B offers.
              </>
            ) : (
              <>
                is higher than <strong>{pct(d.percentile)}</strong> of similar H-1B offers.
              </>
            )}
          </p>
        </div>
        <Meter p={p} />
        {d.salary_range && <SalaryBand s={d.salary_range} />}
      </section>

      <section className="panel">
        <h2>Your estimated wage level</h2>
        <div className="level-answer">
          {d.estimated_level && !below ? (
            <>
              <span className="level-big">Level {d.estimated_level}</span>
              <span className="muted">({LEVEL_NAME[d.estimated_level]})</span>
              <Tickets n={d.entries ?? 0} />
              <p>
                In the weighted H-1B lottery, Level {d.estimated_level} gets <strong>{d.entries}</strong>{" "}
                {d.entries === 1 ? "entry" : "entries"} (Level I = 1 … Level IV = 4).
              </p>
            </>
          ) : below ? (
            <div className="note note-low">
              <strong>This offer looks below the Level I wage</strong> for this job and area. An employer must pay at least the
              prevailing wage for an H-1B — ask the employer which occupation code and area they will use.
            </div>
          ) : (
            <p className="muted">Not enough data to estimate the wage level here.</p>
          )}
        </div>

        <ol className="ladder">
          {[...d.levels].reverse().map((l) => {
            const you = l.level === d.estimated_level;
            return (
              <li key={l.level} className={you ? "you" : ""}>
                <span className="ladder-lv">Level {l.level}</span>
                <span className="ladder-name">{LEVEL_NAME[l.level]}</span>
                <span className="ladder-wage">{l.wage ? `from ~${money(l.wage)}` : "no data"}</span>
                <span className="ladder-ent">
                  {l.entries} {l.entries === 1 ? "entry" : "entries"}
                </span>
                {you && <span className="you-tag">You</span>}
              </li>
            );
          })}
        </ol>
        <p className="muted small">
          Estimate only. Official levels come from DOL's OEWS wage tables for the exact occupation code and area. We estimate the
          thresholds from prevailing wages in real filings for {d.soc_title} in {d.scope}.
        </p>
      </section>

      {d.top_sponsors.length > 0 && (
        <section className="panel">
          <h2>Who sponsors this job in {d.scope}</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Company</th>
                  <th className="r">Filings</th>
                  <th className="r">Median pay</th>
                </tr>
              </thead>
              <tbody>
                {d.top_sponsors.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <Link to={`/companies/${s.id}`}>{niceName(s.name)}</Link>
                    </td>
                    <td className="r">{num(s.filings)}</td>
                    <td className="r">{money(s.median_wage)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <div className="note note-mixed small">
        <strong>Not legal advice.</strong> A higher wage level improves lottery odds, but selection never guarantees approval. Your
        employer's immigration attorney decides the occupation code and wage level on the real application.
      </div>
    </div>
  );
}

function Meter({ p }: { p: number }) {
  const left = Math.min(98, Math.max(2, p * 100));
  return (
    <div className="meter" aria-hidden="true">
      <div className="meter-track">
        <div className="meter-fill" style={{ width: `${left}%` }} />
        <div className="meter-pin" style={{ left: `${left}%` }}>
          <span>You</span>
        </div>
      </div>
      <div className="meter-scale">
        <span>Lowest offers</span>
        <span>Highest offers</span>
      </div>
    </div>
  );
}

function Tickets({ n }: { n: number }) {
  return (
    <span className="tickets" aria-label={`${n} lottery entries`}>
      {[1, 2, 3, 4].map((i) => (
        <span key={i} className={`ticket ${i <= n ? "on" : ""}`} />
      ))}
    </span>
  );
}

function HowItWorks() {
  return (
    <section className="how-offer">
      <div className="panel">
        <h2>How it works</h2>
        <ol>
          <li>Enter the job title, salary and place from your offer letter.</li>
          <li>We find real H-1B offers for the same occupation in the same area.</li>
          <li>You see where your salary ranks, and your estimated wage level (I–IV).</li>
        </ol>
      </div>
      <div className="panel">
        <h2>Why the wage level matters</h2>
        <p>
          Since 2026 the H-1B lottery is <strong>weighted</strong>. Each person gets more entries when the salary reaches a
          higher wage level:
        </p>
        <ul className="entries-list">
          <li>
            <strong>Level I</strong> — 1 entry
          </li>
          <li>
            <strong>Level II</strong> — 2 entries
          </li>
          <li>
            <strong>Level III</strong> — 3 entries
          </li>
          <li>
            <strong>Level IV</strong> — 4 entries
          </li>
        </ul>
        <p className="muted small">Employers at universities and nonprofit research groups usually skip the lottery entirely.</p>
      </div>
    </section>
  );
}
