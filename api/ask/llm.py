"""Talk to Google Gemini. Kept tiny so it is easy to swap for another AI later.

Speed tips used here:
  - Writing SQL needs a little reasoning   -> GEMINI_MODEL, thinking LOW.
  - Writing the 2-4 sentence answer is easy -> GEMINI_FAST_MODEL, thinking MINIMAL.
If Google is busy (503 / 429): retry twice, then use GEMINI_BACKUP_MODEL.
All three models can be changed in .env.
"""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Protocol

log = logging.getLogger("uvicorn.error")   # shows up in the API terminal

# Errors that mean "Google is busy / over the limit right now" - worth retrying.
BUSY_SIGNS = ("503", "unavailable", "overloaded", "high demand", "429", "resource_exhausted", "rate limit")


def is_busy(err: Exception) -> bool:
    msg = str(err).lower()
    return any(s in msg for s in BUSY_SIGNS)


class LLM(Protocol):
    def json(self, prompt: str, fast: bool = False) -> dict: ...


class AINotConfigured(RuntimeError):
    pass


class AIBusy(RuntimeError):
    """Google's servers are overloaded or our free quota is used up for now."""


class GeminiLLM:
    def __init__(self, api_key: str, model: str, fast_model: str, backup_model: str = "", wait: float = 1.0):
        from google import genai           # imported here so the API starts without it
        from google.genai import types

        self._client = genai.Client(api_key=api_key)
        self._types = types
        self.model = model
        self.fast_model = fast_model
        self.backup_model = backup_model   # used when the main models are busy
        self.wait = wait                   # seconds before the first retry
        self._thinking_ok = True           # turned off if a model doesn't support thinking levels

    def _config(self, fast: bool):
        t = self._types
        kwargs = dict(response_mime_type="application/json", temperature=0.1)
        if self._thinking_ok:
            kwargs["thinking_config"] = t.ThinkingConfig(thinking_level="MINIMAL" if fast else "LOW")
        return t.GenerateContentConfig(**kwargs)

    def _call(self, model: str, prompt: str, fast: bool):
        try:
            return self._client.models.generate_content(model=model, contents=prompt, config=self._config(fast))
        except Exception as e:
            # some models don't accept thinking levels: retry once without them
            if self._thinking_ok and "thinking" in str(e).lower():
                self._thinking_ok = False
                return self._client.models.generate_content(model=model, contents=prompt, config=self._config(fast))
            raise

    def json(self, prompt: str, fast: bool = False) -> dict:
        """Ask the model. If Google is busy: retry twice (1s, 2s), then try the backup model."""
        first = self.fast_model if fast else self.model
        plan = [first, first, first]
        if self.backup_model and self.backup_model != first:
            plan.append(self.backup_model)

        last_error: Exception | None = None
        for attempt, model in enumerate(plan):
            if attempt:
                time.sleep(self.wait * min(attempt, 2))
            try:
                return parse_json(self._call(model, prompt, fast).text or "")
            except Exception as e:
                last_error = e
                if not is_busy(e):
                    raise
                log.warning("ask: %s is busy (try %d/%d): %s", model, attempt + 1, len(plan), str(e)[:120])
        raise AIBusy("Gemini is very busy right now. Please try again in a minute.") from last_error


def parse_json(text: str) -> dict:
    """Be forgiving: models sometimes wrap JSON in ``` fences, return a list, or plain text."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                data = json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                return {"text": text}
        else:
            return {"text": text}
    if isinstance(data, list) and data and isinstance(data[0], dict):
        data = data[0]
    if not isinstance(data, dict):
        return {"text": str(data)}
    return data


_llm: LLM | None = None


def get_llm() -> LLM:
    """The AI client, created once. Raises AINotConfigured if there is no key."""
    global _llm
    if _llm is None:
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not key or key.startswith("paste-"):
            raise AINotConfigured("AI chat is not set up: add GEMINI_API_KEY to the .env file.")
        _llm = GeminiLLM(
            key,
            model=os.environ.get("GEMINI_MODEL", "gemini-3.6-flash"),
            fast_model=os.environ.get("GEMINI_FAST_MODEL", "gemini-3.5-flash-lite"),
            backup_model=os.environ.get("GEMINI_BACKUP_MODEL", "gemini-2.5-flash"),
        )
    return _llm


def set_llm(llm: LLM | None) -> None:
    """For tests: plug in a fake AI."""
    global _llm
    _llm = llm
