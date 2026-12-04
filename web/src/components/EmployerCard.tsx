// One company in a list of results.
import { Link } from "react-router-dom";
import type { EmployerSummary } from "../api/client";
import { moneyShort, niceName, num, pct } from "../lib/format";

export default function EmployerCard({ e }: { e: EmployerSummary }) {
  return (
    <Link to={`/companies/${e.id}`} className="ecard">
      <div className="ecard-head">
        <h3>{niceName(e.name)}</h3>
        <div className="tags">
          <span className="stamp">Sponsors H-1B</span>
          {e.perm_filings > 0 && <span className="stamp stamp-gold">Green card too</span>}
          {e.likely_cap_exempt && <span className="stamp stamp-blue">Likely no lottery</span>}
        </div>
      </div>
      <p className="ecard-place">{[e.city, e.state].filter(Boolean).join(", ")}</p>
      <dl className="ecard-nums">
        <div>
          <dt>Filings</dt>
          <dd>{num(e.total_filings)}</dd>
        </div>
        <div>
          <dt>New hires</dt>
          <dd>{pct(e.new_hire_share)}</dd>
        </div>
        <div>
          <dt>Median pay</dt>
          <dd>{moneyShort(e.median_wage)}</dd>
        </div>
      </dl>
    </Link>
  );
}
