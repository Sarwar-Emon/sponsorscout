// Home page: big search + headline numbers + top sponsors.
import { Link } from "react-router-dom";
import { api } from "../api/client";
import EmployerCard from "../components/EmployerCard";
import SearchBar from "../components/SearchBar";
import { BarList } from "../components/Charts";
import { ErrorBox, Loading } from "../components/Status";
import { num, stateName } from "../lib/format";
import { useApi } from "../lib/useApi";
import "../styles/home.css";

export default function Home() {
  const { data, error, loading } = useApi((s) => api.overview(s), []);
  const years = data?.fiscal_years ?? [];
  const yearText = years.length > 1 ? `FY${years[0]}–FY${years[years.length - 1]}` : years.length ? `FY${years[0]}` : "";

  return (
    <>
      <section className="hero">
        <div className="hero-text">
          <p className="kicker">For international students in the U.S.</p>
          <h1>Does this company sponsor H-1B visas?</h1>
          <p className="lede">
            Search real U.S. Department of Labor filings. See who sponsors, for which jobs, what they pay — and which
            employers can hire you <strong>without the H-1B lottery</strong>.
          </p>
          <SearchBar big />
          <p className="try">
            Try:{" "}
            <Link to="/companies?q=amazon">Amazon</Link> · <Link to="/jobs?q=data%20scientist">Data Scientist</Link> ·{" "}
            <Link to="/no-lottery?state=AL">No-lottery employers in Alabama</Link> ·{" "}
            <Link to="/offer">Is my offer fair?</Link>
          </p>
        </div>

        <div className="hero-card" aria-label="What the data says">
          {loading && <Loading />}
          {error && <ErrorBox message={error} />}
          {data && (
            <>
              <p className="hero-card-k">In the {yearText} data</p>
              <dl className="big-nums">
                <div>
                  <dt>H-1B filings</dt>
                  <dd>{num(data.total_filings)}</dd>
                </div>
                <div>
                  <dt>Companies</dt>
                  <dd>{num(data.total_employers)}</dd>
                </div>
                <div>
                  <dt>Likely no-lottery employers</dt>
                  <dd>{num(data.cap_exempt_employers)}</dd>
                </div>
                <div>
                  <dt>Also sponsor green cards</dt>
                  <dd>{num(data.green_card_employers)}</dd>
                </div>
              </dl>
            </>
          )}
        </div>
      </section>

      {data && (
        <section className="home-grid">
          <div>
            <div className="sec-head">
              <h2>Biggest H-1B sponsors</h2>
              <Link to="/companies?sort=filings" className="more">
                See all →
              </Link>
            </div>
            <div className="cards">
              {data.top_employers.slice(0, 6).map((e) => (
                <EmployerCard key={e.id} e={e} />
              ))}
            </div>
          </div>
          <aside className="panel">
            <h2>Where the jobs are</h2>
            <p className="muted">Filings by work state</p>
            <BarList items={data.top_states.map((s) => ({ ...s, label: stateName(s.label) }))} />
          </aside>
        </section>
      )}

      <section className="how">
        <h2>Three ways to use SponsorScout</h2>
        <ol>
          <li>
            <h3>Check a company</h3>
            <p>Before you apply, see if they sponsor, how many people, and if they hire new grads or only renew current workers.</p>
          </li>
          <li>
            <h3>Search your job</h3>
            <p>Type your role — like "Data Analyst" — to see every company that sponsored it and the salary range.</p>
          </li>
          <li>
            <h3>Skip the lottery</h3>
            <p>Universities and research institutes can usually sponsor H-1B any time of year, with no lottery.</p>
          </li>
        </ol>
      </section>
    </>
  );
}
