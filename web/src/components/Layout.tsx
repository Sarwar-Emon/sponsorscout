// Header + page + footer, shared by every page.
import { Link, NavLink, Outlet } from "react-router-dom";
import "../styles/layout.css";

const NAV = [
  ["/companies", "Companies"],
  ["/jobs", "Jobs"],
  ["/offer", "Is my offer fair?"],
  ["/ask", "Ask AI"],
  ["/no-lottery", "No-lottery employers"],
  ["/about", "About the data"],
];

export default function Layout() {
  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/" className="brand" aria-label="SponsorScout home">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32">
              <circle cx="16" cy="16" r="13" fill="none" stroke="currentColor" strokeWidth="2.5" strokeDasharray="4 3" />
              <path d="M10 16.5l4 4 8-9" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </span>
          SponsorScout
        </Link>
        <nav className="nav">
          {NAV.map(([to, label]) => (
            <NavLink key={to} to={to} className={({ isActive }) => (isActive ? "on" : "")}>
              {label}
            </NavLink>
          ))}
        </nav>
      </header>

      <main className="page">
        <Outlet />
      </main>

      <footer className="footer">
        <p>
          <strong>Not legal advice.</strong> SponsorScout shows public U.S. Department of Labor data
          (H-1B Labor Condition Applications). A certified LCA is a step before an H-1B petition — it does not
          prove a visa was approved. Always confirm with the employer and an immigration attorney or your
          school's international office.
        </p>
        <p className="muted">
          Built by <a href="https://github.com/Sarwar-Emon" target="_blank" rel="noreferrer">Sayem Sarwar</a> ·{" "}
          <Link to="/about">About the data</Link>
        </p>
      </footer>
    </div>
  );
}
