// Company search results, with filters. Everything lives in the URL,
// so a search can be shared or bookmarked.
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import EmployerCard from "../components/EmployerCard";
import { Check, Pager, StateSelect } from "../components/Filters";
import { Empty, ErrorBox, Loading } from "../components/Status";
import { num } from "../lib/format";
import { useApi } from "../lib/useApi";

const PAGE_SIZE = 24;

export default function Companies() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const state = params.get("state") ?? "";
  const capExempt = params.get("cap_exempt") === "true";
  const greenCard = params.get("green_card") === "true";
  const sort = params.get("sort") ?? "";
  const page = Math.max(1, Number(params.get("page") ?? 1));

  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);

  function update(changes: Record<string, string>) {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    if (!("page" in changes)) next.delete("page");
    setParams(next);
  }

  const { data, error, loading } = useApi(
    (s) =>
      api.employers(
        { q, state, cap_exempt: capExempt, green_card: greenCard, sort: sort || undefined, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE },
        s,
      ),
    [q, state, capExempt, greenCard, sort, page],
  );

  return (
    <>
      <h1 className="page-title">Companies</h1>
      <form
        className="toolbar"
        onSubmit={(e) => {
          e.preventDefault();
          update({ q: text.trim() });
        }}
      >
        <label className="ctl ctl-grow" htmlFor="company-q">
          <span>Company name</span>
          <input id="company-q" value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a company — typos are OK" />
        </label>
        <StateSelect value={state} onChange={(v) => update({ state: v })} />
        <label className="ctl" htmlFor="sort">
          <span>Sort by</span>
          <select id="sort" value={sort} onChange={(e) => update({ sort: e.target.value })}>
            <option value="">{q ? "Best match" : "Most filings"}</option>
            <option value="filings">Most filings</option>
            <option value="new_hires">Most new hires</option>
            <option value="wage">Highest median pay</option>
            <option value="green_cards">Most green cards</option>
          </select>
        </label>
        <Check id="cap" label="Likely no lottery" checked={capExempt} onChange={(v) => update({ cap_exempt: v ? "true" : "" })} />
        <Check id="gc" label="Also sponsors green cards" checked={greenCard} onChange={(v) => update({ green_card: v ? "true" : "" })} />
        <button className="btn" type="submit">
          Search
        </button>
      </form>

      {loading && <Loading />}
      {error && <ErrorBox message={error} />}

      {data && !loading && data.total === 0 && (
        <Empty title={q ? `No H-1B filings found for “${q}”` : "No companies match these filters"}>
          <p>That does not always mean they never sponsor. Common reasons:</p>
          <ul>
            <li>
              They file under a different <strong>legal name</strong> (for example “Meta Platforms”, not “Facebook”).
            </li>
            <li>They sponsored in other years, but not in the years we have.</li>
            <li>It's a small company that hasn't sponsored yet — you can still ask them.</li>
          </ul>
          <p>
            Try a shorter name, remove filters, or <Link to="/jobs">search by job title</Link> instead.
          </p>
        </Empty>
      )}

      {data && data.total > 0 && (
        <>
          <p className="result-count">
            {num(data.total)} {data.total === 1 ? "company" : "companies"}
            {q && <> matching “{q}”</>}
          </p>
          <div className="cards">
            {data.results.map((e) => (
              <EmployerCard key={e.id} e={e} />
            ))}
          </div>
          <Pager page={page} pages={Math.ceil(data.total / PAGE_SIZE)} onPage={(p) => update({ page: String(p) })} />
        </>
      )}
    </>
  );
}
