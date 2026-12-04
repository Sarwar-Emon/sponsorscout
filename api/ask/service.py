"""
Ask SponsorScout: question -> AI writes SQL -> safety check -> run read-only -> AI explains.
"""

from __future__ import annotations

import json
import logging
import time
from collections import defaultdict, deque
from decimal import Decimal

from psycopg.rows import tuple_row

from api import db
from api.ask.llm import AIBusy, get_llm
from api.ask.prompts import answer_prompt, sql_prompt
from api.ask.sql_guard import UnsafeSQL, check_sql

log = logging.getLogger("uvicorn.error")   # shows up in the API terminal

TIMEOUT_MS = 4000          # stop any query after 4 seconds
ROWS_FOR_SUMMARY = 15      # how many rows the AI sees when writing the answer


class AskError(Exception):
    """A problem we can explain to the user."""


def _plain(v):
    if isinstance(v, Decimal):
        return float(v)
    return v


def _pick_text(data: dict, key: str) -> str:
    """Get data[key]; also accept 'Answer', 'query', plain text... models vary a little."""
    for k, v in data.items():
        if k.lower() == key and isinstance(v, str) and v.strip():
            return v.strip()
    if key == "sql":
        for k in ("query", "sql_query"):
            if isinstance(data.get(k), str) and data[k].strip():
                return data[k].strip()
        return ""
    for k in ("text", "response", "summary"):
        if isinstance(data.get(k), str) and data[k].strip():
            return data[k].strip()
    strings = [v for v in data.values() if isinstance(v, str) and len(v) > 20]
    return strings[0].strip() if strings else ""


def run_readonly(sql: str) -> tuple[list[str], list[list]]:
    with db.connection() as conn:
        with conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute(f"SET LOCAL statement_timeout = {TIMEOUT_MS}")
            cur = conn.cursor(row_factory=tuple_row)
            cur.execute(sql)
            columns = [d.name for d in cur.description] if cur.description else []
            rows = [[_plain(v) for v in r] for r in cur.fetchall()]
    return columns, rows


def ask(question: str) -> dict:
    llm = get_llm()
    q = question.strip()
    t0 = time.perf_counter()
    timings: dict[str, int] = {}

    def lap(name: str) -> None:
        nonlocal t0
        now = time.perf_counter()
        timings[name] = int((now - t0) * 1000)
        t0 = now

    try:
        plan = llm.json(sql_prompt(q))
    except AIBusy as e:
        raise AskError(str(e))
    except Exception as e:
        log.warning("ask: AI (SQL step) failed: %r", e)
        raise AskError("The AI service didn't answer. Please try again in a moment.")
    lap("ai_sql_ms")
    raw_sql = _pick_text(plan, "sql")
    note = str(plan.get("note") or "").strip()
    if not raw_sql:
        return {"question": q, "answer": note or "I can only answer questions about H-1B and green card sponsorship data.",
                "sql": None, "columns": [], "rows": [], "row_count": 0, "timings": timings}

    try:
        safe_sql = check_sql(raw_sql)
    except UnsafeSQL as e:
        raise AskError(f"I couldn't run that safely: {e} Try asking in a simpler way.")

    try:
        columns, rows = run_readonly(safe_sql)
    except Exception as e:
        msg = str(e).lower()
        if "statement timeout" in msg or "canceling statement" in msg:
            raise AskError("That question took too long to answer. Try something more specific.")
        raise AskError("The AI wrote a query that didn't work. Try asking in a different way.")
    lap("database_ms")

    if not rows:
        answer = "Nothing in the data matched that. Try a shorter job title, another state, or fewer conditions."
    else:
        try:
            out = llm.json(answer_prompt(q, raw_sql, columns, json.dumps(rows[:ROWS_FOR_SUMMARY], default=str), len(rows)),
                           fast=True)
            answer = _pick_text(out, "answer")
            if not answer:
                log.warning("ask: AI answer had no text: %r", out)
                answer = f"Found {len(rows)} result(s). See the table below."
        except Exception as e:
            log.warning("ask: AI (answer step) failed: %r", e)
            answer = f"Found {len(rows)} result(s). See the table below."
        lap("ai_answer_ms")

    return {"question": q, "answer": answer, "sql": raw_sql, "columns": columns, "rows": rows,
            "row_count": len(rows), "timings": timings}


# ---------------------------------------------------------------------------
# Simple rate limit, so strangers can't use up your Gemini quota.
class RateLimiter:
    def __init__(self, per_hour: int = 30):
        self.per_hour = per_hour
        self.hits: dict[str, deque] = defaultdict(deque)

    def allow(self, who: str) -> bool:
        now = time.time()
        q = self.hits[who]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= self.per_hour:
            return False
        q.append(now)
        return True
