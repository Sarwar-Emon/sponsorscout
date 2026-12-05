// Job search: who sponsors this job title, and what do they pay?
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { SalaryBand } from "../components/Charts";
import { Check, StateSelect } from "../components/Filters";
import { Empty, ErrorBox, Loading } from "../components/Status";
import { money, niceName, num, stateName } from "../lib/format";
import { jobLinks } from "../lib/jobLinks";
import { useApi } from "../lib/useApi";
import "../styles/apply.css";

const EXAMPLES = ["Software Engineer", "Data Scientist", "Data Analyst", "Machine Learning", "Business Analyst", "Postdoctoral"];

export default function Jobs() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const state = params.get("state") ?? "";
  const capExempt = params.get("cap_exempt") === "true";
  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    setParams(next);
  }

  const ready = q.trim().length >= 2;
  const { data, error, loading } = useApi(
    (s) => (ready ? api.roles({ q, state, cap_exempt: capExempt, limit: 50 }, s) : Promise.resolve(null)),
    [q, state, capExempt],
  );

  return (
    <>
      <h1 className="page-title">Who sponsors this job?</h1>
      <form
        className="toolbar"
        onSubmit={(e) => {
          e.preventDefault();
          update({ q: text.trim() });
        }}
      >
        <label className="ctl ctl-grow" htmlFor="job-q">
          <span>Job title</span>
          <input id="job-q" value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. Data Scientist" />
        </label>
        <StateSelect value={state} onChange={(v) => update({ state: v })} />
        <Check id="jcap" label="Likely no lottery" checked={capExempt} onChange={(v) => update({ cap_exempt: v ? "true" : "" })} />
        <button className="btn" type="submit">
          Search
        </button>
      </form>

      {!ready && (
        <div className="examples">
          <p className="muted">Popular searches:</p>
          {EXAMPLES.map((x) => (
            <button key={x} className="chip" onClick={() => update({ q: x })}>
              {x}
            </button>
          ))}
        </div>
      )}

      {ready && loading && <Loading text="Searching filings…" />}
      {error && <ErrorBox message={error} />}

      {ready && data && !loading && data.total_filings === 0 && (
        <Empty title={`No filings found for “${q}”${state ? ` in ${stateName(state)}` : ""}`}>
          <p>Try a shorter or more common title (for example “Analyst” instead of “Junior Business Data Analyst II”), or remove the state filter.</p>
        </Empty>
      )}

      {ready && data && !loading && data.total_filings > 0 && (
        <>
          <section className="role-sum">
            <div className="panel">
              <p className="kicker">“{data.query}”{data.state ? ` in ${stateName(data.state)}` : " — all states"}</p>
              <p className="role-big">
                <strong>{num(data.total_filings)}</strong> H-1B filings from <strong>{num(data.employers_count)}</strong> companies
              </p>
            </div>
            <div className="panel">
              <h2>Salary range</h2>
              <SalaryBand s={data.salary} />
            </div>
          </section>

          <section className="panel">
            <h2>Top sponsors for this job</h2>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Company</th>
                    <th>State</th>
                    <th className="r">Filings</th>
                    <th className="r">New hires</th>
                    <th className="r">Median pay</th>
                    <th>Open jobs</th>
                  </tr>
                </thead>
                <tbody>
                  {data.employers.map((e, i) => (
                    <tr key={e.id}>
                      <td className="muted">{i + 1}</td>
                      <td>
                        <Link to={`/companies/${e.id}`}>{niceName(e.name)}</Link>
                        {e.likely_cap_exempt && <span className="stamp stamp-blue stamp-sm">No lottery</span>}
                      </td>
                      <td>{e.state}</td>
                      <td className="r">{num(e.filings)}</td>
                      <td className="r">{num(e.new_employment)}</td>
                      <td className="r">{money(e.median_wage)}</td>
                      <td>
                        <a
                          className="mini-link"
                          href={jobLinks(e.name, q, state ? stateName(state) : "")[0].url}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          LinkedIn ↗
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </>
  );
}
