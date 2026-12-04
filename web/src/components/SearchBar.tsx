// The big search box: search a company OR a job title.
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import "../styles/search.css";

type Mode = "company" | "job";

export default function SearchBar({ initialMode = "company", big = false }: { initialMode?: Mode; big?: boolean }) {
  const [mode, setMode] = useState<Mode>(initialMode);
  const [text, setText] = useState("");
  const navigate = useNavigate();

  function submit(e: FormEvent) {
    e.preventDefault();
    const q = text.trim();
    if (!q) return;
    navigate(mode === "company" ? `/companies?q=${encodeURIComponent(q)}` : `/jobs?q=${encodeURIComponent(q)}`);
  }

  return (
    <form className={`searchbar ${big ? "big" : ""}`} onSubmit={submit} role="search">
      <div className="modes" role="tablist" aria-label="What to search">
        <button type="button" role="tab" aria-selected={mode === "company"} className={mode === "company" ? "on" : ""} onClick={() => setMode("company")}>
          Company
        </button>
        <button type="button" role="tab" aria-selected={mode === "job"} className={mode === "job" ? "on" : ""} onClick={() => setMode("job")}>
          Job title
        </button>
      </div>
      <div className="field">
        <input
          id="main-search"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={mode === "company" ? "e.g. Google, Deloitte, University of Alabama" : "e.g. Data Scientist, Software Engineer"}
          aria-label={mode === "company" ? "Company name" : "Job title"}
          autoComplete="off"
        />
        <button type="submit" className="go">
          Search
        </button>
      </div>
    </form>
  );
}
