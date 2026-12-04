// Where the data comes from, and what it can (and can't) tell you.
import { Link } from "react-router-dom";
import "../styles/about.css";

export default function About() {
  return (
    <article className="prose">
      <h1 className="page-title">About the data</h1>

      <h2>Where it comes from</h2>
      <p>
        Before a U.S. company can hire someone on an H-1B visa, it must file a <strong>Labor Condition Application (LCA)</strong>{" "}
        with the U.S. Department of Labor. The LCA lists the company, job title, work location and salary. The Department
        of Labor publishes all of them as public data on its{" "}
        <a href="https://www.dol.gov/agencies/eta/foreign-labor/performance" target="_blank" rel="noreferrer">
          Office of Foreign Labor Certification performance page
        </a>
        .
      </p>
      <p>SponsorScout keeps only LCAs that are <strong>H-1B</strong> and were <strong>certified</strong>.</p>

      <h2>What the numbers mean</h2>
      <dl className="defs">
        <dt>Filings</dt>
        <dd>Certified H-1B LCAs. One filing can cover more than one worker.</dd>
        <dt>New hires</dt>
        <dd>
          Share of positions marked as <em>new employment</em> — brand-new H-1B workers, for example students changing
          from F-1/OPT. The rest are renewals, extensions and job changes of people who already have H-1B.
        </dd>
        <dt>Median pay</dt>
        <dd>The middle salary offered in the filings, turned into a yearly amount.</dd>
        <dt>Wage level I–IV</dt>
        <dd>
          The prevailing-wage level for the job (I = entry, IV = most senior). Since 2026, the H-1B lottery is weighted:
          higher levels get better odds.
        </dd>
        <dt>Green card too</dt>
        <dd>
          The company also has certified <em>PERM</em> labor certifications — the first step of most employment-based green
          cards. Comes from the Department of Labor's PERM disclosure data, matched to the company by tax ID or name.
        </dd>
        <dt>Likely no lottery</dt>
        <dd>
          Our guess that the employer is <em>cap-exempt</em> (a university, an affiliated nonprofit, or a nonprofit research
          organization), based on its name and industry code.
        </dd>
      </dl>

      <h2>What it can't tell you</h2>
      <ul>
        <li>A certified LCA is a step <em>before</em> the H-1B petition. It does not prove a visa was approved.</li>
        <li>Companies sometimes file many LCAs for one hire, so filings can be higher than real hires.</li>
        <li>A company that isn't listed may still sponsor — it may file under another legal name or in other years.</li>
        <li>Immigration rules change often. Check official sources for the latest rules.</li>
      </ul>

      <div className="note note-low">
        <strong>Not legal advice.</strong> SponsorScout is an independent student project. Talk to an immigration attorney
        or your school's international student office about your own situation.
      </div>

      <p>
        <Link to="/">← Back to search</Link>
      </p>
    </article>
  );
}
