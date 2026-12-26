"""One function: ask a model for JSON. Gemini models first, then Groq. Standard library only.

Keys come from the environment and travel in a header, never in a URL, log or error message.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from functools import partial
from typing import Callable

GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
GROQ = "https://api.groq.com/openai/v1/chat/completions"
# Best first. Free limits are counted per model, so the next one can help while the first is busy.
GEMINI_MODELS = "gemini-3.5-flash-lite,gemini-3.1-flash-lite"
GROQ_MODELS = "openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b"
Ask = Callable[[str, str, dict], dict]            # (system, user, json schema) -> parsed object


class LLMError(RuntimeError):
    """The model can't be used right now. The message is safe to show.
    retry_after: seconds until it is worth asking again, or None if waiting won't help this run."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


def _post(name: str, url: str, headers: dict, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "User-Agent": "twokeys/1.0", **headers})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise LLMError(f"{name} answered {e.code}",
                       _wait(e.code, e.headers.get("Retry-After"), e.read().decode("utf-8", "replace"))) from None
    except (OSError, ValueError) as e:            # timeout, no network, broken JSON
        raise LLMError(f"{name} could not be reached ({type(e).__name__})", 1) from None


def _wait(code: int, header: str | None, body: str) -> float | None:
    if code not in (429, 500, 502, 503, 504) or re.search(r"per ?day", body, re.I):
        return None                               # a bad key or a used-up day: waiting won't help
    told = re.search(r'"retryDelay":\s*"([\d.]+)s"', body)
    try:
        return float(told[1] if told else header or 3) + 1
    except ValueError:
        return 4


def _parse(name: str, text: str) -> dict:
    try:
        out = json.loads(text)
    except ValueError:
        out = None
    if not isinstance(out, dict):
        raise LLMError(f"{name} did not return valid JSON")
    return out


def ask_gemini(model: str, system: str, user: str, schema: dict) -> dict:
    data = _post("Gemini", GEMINI.format(model), {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseJsonSchema": schema}})
    parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    return _parse("Gemini", "".join(p.get("text", "") for p in parts if not p.get("thought")))


def ask_groq(model: str, system: str, user: str, schema: dict) -> dict:
    data = _post("Groq", GROQ, {"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]}, {
        "model": model, "temperature": 0, **({"reasoning_effort": "low"} if "gpt-oss" in model else {}),
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}})
    return _parse("Groq", ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "")


def available() -> list[Ask]:
    if "PYTEST_CURRENT_TEST" in os.environ:       # tests never spend quota or need a network, even with a key set
        return []
    return [partial(ask, model.strip()) for key, ask, names, default in (
                ("GEMINI_API_KEY", ask_gemini, "GEMINI_MODELS", GEMINI_MODELS), ("GROQ_API_KEY", ask_groq, "GROQ_MODELS", GROQ_MODELS))
            if os.environ.get(key) for model in (os.environ.get(names) or default).split(",") if model.strip()]


class Brain:
    """Asks the first provider that works. A busy one goes to the back of the queue; if every one is busy, wait a little.
    One that won't recover is dropped for the rest of the run."""
    PATIENCE = 45                                 # seconds of waiting allowed in one run

    def __init__(self, providers: list[Ask] | None = None):
        self.providers = list(available() if providers is None else providers)
        self.patience = self.PATIENCE

    def ask(self, system: str, user: str, schema: dict) -> dict:
        last, busy = LLMError("no AI key is set"), {}
        while self.providers:
            provider = self.providers.pop(0)
            try:
                out = provider(system, user, schema)
                self.providers.insert(0, provider)
                return out
            except LLMError as e:
                last = e
                if e.retry_after is None:
                    continue
            self.providers.append(provider)
            busy[provider] = last.retry_after
            if all(p in busy for p in self.providers):
                wait = min(busy.values())
                if wait > self.patience:
                    self.providers.clear()
                    break
                self.patience -= wait
                time.sleep(wait)
                busy.clear()
        raise last
