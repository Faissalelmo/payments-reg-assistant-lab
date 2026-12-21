"""Gemini chat (OpenAI-compatible endpoint) and embeddings, with an optional disk cache for evaluation runs."""
import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache"
GEMINI = "https://generativelanguage.googleapis.com/v1beta"
CHAT_MODEL = "gemini-3.5-flash-lite"
EMBED_MODEL, DIM = "gemini-embedding-001", 768
RETRY = (429, 500, 502, 503, 504)


class LLMError(RuntimeError):
    pass


class Pace:
    """Evaluation runs only: spaces the calls so that they stay under a per-minute quota."""

    def __init__(self, seconds):
        self.seconds, self.next, self.lock = seconds, 0.0, threading.Lock()

    def wait(self):
        with self.lock:
            now = time.monotonic()
            at = max(now, self.next)
            self.next = at + self.seconds
        time.sleep(at - now)


CHAT_PACE, EMBED_PACE = Pace(4.6), Pace(0.7)  # free tier: 15 chat calls per minute


def load_env(path=ROOT / ".env"):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.strip().partition("=")
            if sep and not name.startswith("#"):
                os.environ.setdefault(name.strip(), value.strip())


def post(url, headers, body, attempts, timeout, pace=None):
    """The answer and the time of the call that worked (waiting for the quota is not counted)."""
    last = ""
    for attempt in range(attempts):
        if attempt:
            time.sleep(min(60, 8 * 2**attempt) if attempts > 3 else 1)
        if pace:
            pace.wait()
        started = time.perf_counter()
        try:
            response = httpx.post(url, headers=headers, json=body, timeout=timeout)
        except httpx.HTTPError as exc:
            last = f"HTTP {type(exc).__name__}"
            continue
        if response.status_code == 200:
            return response.json(), time.perf_counter() - started
        last = f"HTTP {response.status_code}: {response.text[:200]}"
        if response.status_code not in RETRY:
            break
    raise LLMError(last)


@dataclass
class Gemini:
    cache: bool = False  # evaluation only: an answer is saved with the time it first took
    attempts: int = 2
    timeout: float = 25
    model: str = CHAT_MODEL
    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0

    def _cached(self, key_parts, call):
        if not self.cache:
            return call()
        key = hashlib.sha256(json.dumps(key_parts, sort_keys=True).encode()).hexdigest()[:32]
        path = CACHE / f"{key}.json"
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8"))
            return saved["value"], saved["seconds"]
        value, seconds = call()
        CACHE.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"value": value, "seconds": seconds}), encoding="utf-8")
        return value, seconds

    def chat(self, messages, tools=None):
        body = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": 2000}
        if tools:
            body["tools"] = tools
        headers = {"Authorization": f"Bearer {os.environ['GEMINI_API_KEY']}"}

        def call():
            data, seconds = post(f"{GEMINI}/openai/chat/completions", headers, body, self.attempts, self.timeout,
                                 CHAT_PACE if self.cache else None)
            return {"message": data["choices"][0]["message"], "usage": data.get("usage") or {}}, seconds

        value, seconds = self._cached([self.model, messages, tools or []], call)
        self.calls += 1
        self.seconds += seconds
        self.tokens_in += value["usage"].get("prompt_tokens", 0)
        self.tokens_out += value["usage"].get("completion_tokens", 0)
        message = value["message"]
        kept = {"role": "assistant", "content": message.get("content") or ""}
        if message.get("tool_calls"):
            kept["tool_calls"] = message["tool_calls"]  # whole: Gemini needs its thought signatures back
        return kept

    def embed(self, texts, task):
        body = {"requests": [{"model": f"models/{EMBED_MODEL}", "content": {"parts": [{"text": t}]},
                              "taskType": task, "outputDimensionality": DIM} for t in texts]}
        headers = {"x-goog-api-key": os.environ["GEMINI_API_KEY"]}

        def call():
            data, seconds = post(f"{GEMINI}/models/{EMBED_MODEL}:batchEmbedContents", headers, body, self.attempts,
                                 self.timeout, EMBED_PACE if self.cache else None)
            return [e["values"] for e in data["embeddings"]], seconds

        value, seconds = self._cached([EMBED_MODEL, DIM, task, texts], call)
        self.seconds += seconds
        return value


def parse_json(text):
    start, end = (text or "").find("{"), (text or "").rfind("}")
    try:
        value = json.loads(text[start : end + 1])
    except (ValueError, TypeError):
        raise LLMError("not JSON") from None
    if not isinstance(value, dict):
        raise LLMError("not a JSON object")
    return value
