// Employers that can (likely) sponsor H-1B without the lottery.
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import EmployerCard from "../components/EmployerCard";
import { Pager, StateSelect } from "../components/Filters";
import { Empty, ErrorBox, Loading } from "../components/Status";
import { num, stateName } from "../lib/format";
import { useApi } from "../lib/useApi";

const PAGE_SIZE = 24;

export default function NoLottery() {
  const [params, setParams] = useSearchParams();
  const state = params.get("state") ?? "";
  const page = Math.max(1, Number(params.get("page") ?? 1));

  const { data, error, loading } = useApi(
    (s) => api.employers({ cap_exempt: true, state, sort: "filings", limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE }, s),
    [state, page],
  );

  return (
    <>
      <h1 className="page-title">Employers that can skip the lottery</h1>
      <div className="note note-blue intro">
        <p>
          Most companies can only file a new H-1B after winning the yearly lottery. But <strong>universities</strong>,
          their <strong>affiliated nonprofits</strong>, and <strong>nonprofit or government research organizations</strong> are
          usually <em>cap-exempt</em>: they can sponsor H-1B <strong>any time of year, with no lottery</strong>.
        </p>
        <p className="small">
          We mark employers as “likely” cap-exempt from their name and industry code. It's a guess — always confirm with
          the employer.
        </p>
      </div>

      <div className="toolbar">
        <StateSelect value={state} onChange={(v) => setParams(v ? { state: v } : {})} />
      </div>

      {loading && <Loading />}
      {error && <ErrorBox message={error} />}
      {data && data.total === 0 && <Empty title={`No likely no-lottery employers found${state ? ` in ${stateName(state)}` : ""}.`} />}
      {data && data.total > 0 && (
        <>
          <p className="result-count">
            {num(data.total)} likely no-lottery employers{state ? ` in ${stateName(state)}` : ""}
          </p>
          <div className="cards">
            {data.results.map((e) => (
              <EmployerCard key={e.id} e={e} />
            ))}
          </div>
          <Pager
            page={page}
            pages={Math.ceil(data.total / PAGE_SIZE)}
            onPage={(p) => setParams({ ...(state ? { state } : {}), page: String(p) })}
          />
        </>
      )}
    </>
  );
}
