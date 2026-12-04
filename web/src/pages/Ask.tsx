// "Ask SponsorScout": ask a question in plain English, AI searches the data.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, type AskResult } from "../api/client";
import { money, niceName, num } from "../lib/format";
import "../styles/ask.css";

const EXAMPLES = [
  "Which companies in Texas sponsor data analysts and pay over $90K?",
  "Top 10 companies that hire the most new H-1B workers",
  "Universities in Alabama that can hire without the lottery",
  "Which companies sponsor both H-1B and green cards for software engineers in Georgia?",
  "What is the median salary for machine learning engineers in California?",
  "Which states have the most data scientist filings?",
];

type Turn = { id: number; question: string; result?: AskResult; error?: string };

export default function Ask() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns, busy]);

  async function send(question: string) {
    const q = question.trim();
    if (q.length < 3 || busy) return;
    const id = Date.now();
    setTurns((t) => [...t, { id, question: q }]);
    setText("");
    setBusy(true);
    try {
      const result = await api.ask(q);
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, result } : x)));
    } catch (e) {
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, error: (e as Error).message } : x)));
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    send(text);
  }

  return (
    <div className="ask">
      <header className="ask-head">
        <h1 className="page-title">Ask SponsorScout</h1>
        <p className="lede-sm">
          Ask in plain English. AI turns your question into a search of real H-1B and green card data, then explains the
          answer. You can always see the exact search it ran.
        </p>
      </header>

      {turns.length === 0 && (
        <section className="ask-examples" aria-label="Example questions">
          <p className="muted">Try one of these:</p>
          <div className="ex-grid">
            {EXAMPLES.map((x) => (
              <button key={x} className="ex" onClick={() => send(x)} disabled={busy}>
                {x}
              </button>
            ))}
          </div>
        </section>
      )}

      <div className="thread" aria-live="polite">
        {turns.map((t) => (
          <div key={t.id} className="turn">
            <div className="bubble me">{t.question}</div>
            {t.result && <Answer r={t.result} />}
            {t.error && (
              <div className="bubble ai ai-error">
                <strong>Sorry —</strong> {t.error}
              </div>
            )}
            {!t.result && !t.error && (
              <div className="bubble ai thinking">
                <span className="dots" aria-hidden="true">
                  <i />
                  <i />
                  <i />
                </span>
                Searching the data…
              </div>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <form className="ask-box" onSubmit={submit}>
        <label htmlFor="ask-input" className="sr-only">
          Your question
        </label>
        <input
          id="ask-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="e.g. Which companies in New York sponsor nurses?"
          maxLength={300}
          autoComplete="off"
        />
        <button className="go" type="submit" disabled={busy || text.trim().length < 3}>
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>
      <p className="muted small ask-note">
        AI can make mistakes. Numbers come straight from the database, but check the search below each answer. Not legal advice.
      </p>
    </div>
  );
}

function Answer({ r }: { r: AskResult }) {
  return (
    <div className="bubble ai">
      <p className="ai-text">{r.answer}</p>
      {r.rows.length > 0 && <ResultTable r={r} />}
      <Timings t={r.timings} />
      {r.sql && (
        <details className="sql">
          <summary>Show the search the AI ran</summary>
          <pre>
            <code>{r.sql}</code>
          </pre>
        </details>
      )}
    </div>
  );
}

function Timings({ t }: { t?: Record<string, number> }) {
  if (!t || !Object.keys(t).length) return null;
  const s = (ms?: number) => (ms === undefined ? null : `${(ms / 1000).toFixed(1)}s`);
  const parts = [
    t.ai_sql_ms !== undefined && `AI search ${s(t.ai_sql_ms)}`,
    t.database_ms !== undefined && `database ${s(t.database_ms)}`,
    t.ai_answer_ms !== undefined && `AI answer ${s(t.ai_answer_ms)}`,
  ].filter(Boolean);
  const total = Object.values(t).reduce((a, b) => a + b, 0);
  return (
    <p className="timings">
      ⏱ {s(total)} total · {parts.join(" · ")}
    </p>
  );
}

const NAME_COLS = ["company", "display_name", "name", "employer"];
const MONEY_HINT = /(wage|salary|pay)/i;

function ResultTable({ r }: { r: AskResult }) {
  const idIdx = r.columns.findIndex((c) => c === "id" || c === "employer_id");
  const nameIdx = r.columns.findIndex((c) => NAME_COLS.includes(c.toLowerCase()));
  const show = r.columns.map((c, i) => ({ c, i })).filter(({ i }) => !(i === idIdx && nameIdx >= 0));

  function cell(v: unknown, col: string, row: AskResult["rows"][number], i: number) {
    if (v === null || v === undefined) return "—";
    if (i === nameIdx && idIdx >= 0 && row[idIdx] !== null) {
      return <Link to={`/companies/${row[idIdx]}`}>{niceName(String(v))}</Link>;
    }
    if (typeof v === "number") return MONEY_HINT.test(col) ? money(v) : num(Number.isInteger(v) ? v : Math.round(v * 100) / 100);
    if (typeof v === "boolean") return v ? "Yes" : "No";
    return String(v);
  }

  return (
    <div className="table-wrap ask-table">
      <table>
        <thead>
          <tr>
            {show.map(({ c }) => (
              <th key={c} className={typeof r.rows[0]?.[r.columns.indexOf(c)] === "number" ? "r" : ""}>
                {c.replace(/_/g, " ")}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {r.rows.map((row, ri) => (
            <tr key={ri}>
              {show.map(({ c, i }) => (
                <td key={c} className={typeof row[i] === "number" ? "r" : ""}>
                  {cell(row[i], c, row, i)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {r.row_count >= 100 && <p className="muted small">Showing the first 100 rows.</p>}
    </div>
  );
}
