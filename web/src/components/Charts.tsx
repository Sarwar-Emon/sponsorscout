// Charts and bar lists used on the company and job pages.
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { CountItem, SalaryRange, WageLevel, YearStat } from "../api/client";
import { money, moneyShort, num, pct } from "../lib/format";

// Filings per fiscal year (stacked: new hires vs others)
export function YearChart({ years }: { years: YearStat[] }) {
  const data = years.map((y) => ({
    year: `FY${y.fiscal_year}`,
    "New hires": Math.min(y.new_employment, y.filings),
    Other: Math.max(0, y.filings - y.new_employment),
  }));
  return (
    <div className="chart">
      <div style={{ height: 240 }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis dataKey="year" tickLine={false} axisLine={false} tick={{ fill: "var(--muted)", fontSize: 13 }} />
          <YAxis tickLine={false} axisLine={false} width={48} tick={{ fill: "var(--muted)", fontSize: 12 }} tickFormatter={(v: number) => num(v)} />
          <Tooltip cursor={{ fill: "var(--hover)" }} formatter={(v) => num(Number(v))} contentStyle={{ borderRadius: 10, border: "1px solid var(--line)" }} />
          <Bar dataKey="New hires" stackId="a" fill="var(--green)" radius={[0, 0, 0, 0]} />
          <Bar dataKey="Other" stackId="a" fill="var(--green-soft)" radius={[6, 6, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
      </div>
      <p className="legend">
        <span><i className="sw sw-a" /> brand-new H-1B workers</span>
        <span><i className="sw sw-b" /> renewals, extensions & transfers</span>
      </p>
    </div>
  );
}

// Horizontal bars: label, bar, count (+ optional median pay)
export function BarList({ items, showPay = true }: { items: CountItem[]; showPay?: boolean }) {
  if (!items.length) return <p className="muted">No data.</p>;
  const max = Math.max(...items.map((i) => i.filings));
  return (
    <ul className="barlist">
      {items.map((i) => (
        <li key={i.label}>
          <div className="barlist-top">
            <span className="barlist-label">{i.label}</span>
            <span className="barlist-num">
              {num(i.filings)}
              {showPay && i.median_wage ? <em> · {moneyShort(i.median_wage)}</em> : null}
            </span>
          </div>
          <div className="barlist-track">
            <div className="barlist-fill" style={{ width: `${(i.filings / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

// Salary range: 25th, 50th, 75th percentile on one line
export function SalaryBand({ s }: { s: SalaryRange }) {
  if (s.median === null) return <p className="muted">No salary data.</p>;
  return (
    <div className="band">
      <div>
        <span className="band-k">Lower (25%)</span>
        <span className="band-v">{money(s.p25)}</span>
      </div>
      <div className="band-mid">
        <span className="band-k">Typical (median)</span>
        <span className="band-v">{money(s.median)}</span>
      </div>
      <div>
        <span className="band-k">Higher (75%)</span>
        <span className="band-v">{money(s.p75)}</span>
      </div>
    </div>
  );
}

const LEVEL_HELP: Record<string, string> = {
  I: "entry",
  II: "qualified",
  III: "experienced",
  IV: "fully competent",
};

// Wage levels I–IV (matter for the weighted H-1B lottery)
export function WageLevels({ levels }: { levels: WageLevel[] }) {
  if (!levels.length) return <p className="muted">No wage-level data.</p>;
  const all = ["I", "II", "III", "IV"].map((l) => levels.find((x) => x.level === l) ?? { level: l, filings: 0, share: 0 });
  const top = Math.max(...all.map((l) => l.share), 0.01); // tallest bar fills the box
  return (
    <div className="levels">
      {all.map((l) => (
        <div key={l.level} className="level">
          <div className="level-bar">
            <div className={`level-fill lv-${l.level}`} style={{ height: `${Math.max((l.share / top) * 100, 3)}%` }} />
          </div>
          <strong>Level {l.level}</strong>
          <span>{LEVEL_HELP[l.level]}</span>
          <span className="muted">{pct(l.share)}</span>
        </div>
      ))}
    </div>
  );
}
