// "Find open jobs" box on a company page: pick a role + place, then jump to LinkedIn, Indeed, etc.
import { useState } from "react";
import type { CountItem } from "../api/client";
import { jobLinks, searchName, searchRole } from "../lib/jobLinks";
import "../styles/apply.css";

interface Props {
  company: string;
  jobs: CountItem[]; // this company's top sponsored jobs
  places: CountItem[]; // this company's top work locations, e.g. "Seattle, WA"
}

export default function ApplyLinks({ company, jobs, places }: Props) {
  // unique, cleaned job titles (e.g. "SOFTWARE ENGINEER II" and "Software Engineer" become one)
  const roles = Array.from(new Set(jobs.map((j) => searchRole(j.label)).filter(Boolean))).slice(0, 6);
  const [role, setRole] = useState(roles[0] ?? "");
  const [place, setPlace] = useState("");

  const links = jobLinks(company, role, place);

  return (
    <section className="panel apply">
      <div className="apply-head">
        <h2>Find open jobs at {searchName(company)}</h2>
        <p className="muted small">
          This company has sponsored H-1B for these jobs. Pick one and search live job posts.
        </p>
      </div>

      {roles.length > 0 && (
        <div className="apply-chips" role="group" aria-label="Job title">
          {roles.map((r) => (
            <button
              key={r}
              type="button"
              className={`chip ${r === role ? "chip-on" : ""}`}
              onClick={() => setRole(r)}
            >
              {r}
            </button>
          ))}
        </div>
      )}

      <div className="apply-form">
        <label className="ctl ctl-grow" htmlFor="apply-role">
          <span>Job title</span>
          <input id="apply-role" value={role} onChange={(e) => setRole(e.target.value)} placeholder="any job" />
        </label>
        <label className="ctl" htmlFor="apply-place">
          <span>Location</span>
          <select id="apply-place" value={place} onChange={(e) => setPlace(e.target.value)}>
            <option value="">Anywhere in the US</option>
            {places.map((p) => (
              <option key={p.label} value={p.label}>
                {p.label}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="apply-links">
        {links.map((l) => (
          <a key={l.site} className={`apply-btn apply-${l.site.split(" ")[0].toLowerCase()}`} href={l.url} target="_blank" rel="noopener noreferrer">
            {l.site} ↗
          </a>
        ))}
      </div>

      <p className="muted small apply-tip">
        💡 Tip: a company that sponsored this job before is more likely to sponsor again, but not every post offers
        sponsorship. Check the post, or ask the recruiter: <em>"Is this role open to candidates who need H-1B
        sponsorship?"</em>
      </p>
    </section>
  );
}
