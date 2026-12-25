"""The only place in the app that talks to a language model.

LLMClient      -> real calls to Ollama over HTTP (POST /api/chat)
FakeLLMClient  -> canned replies for unit tests; no network, no model

Both have the same chat() method, so any code that takes one also takes the other
(like two classes implementing the same Java interface).
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from rag_assistant.config import LLMSettings


class LLMError(Exception):
    """The model call failed or its reply cannot be trusted."""


@dataclass(frozen=True)
class LLMReply:
    """The model's answer plus the numbers we log for every call (Layer 3: observe)."""

    text: str
    model: str
    prompt_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0  # wall-clock time of the whole call, retries included
    load_seconds: float = 0.0  # part of it spent loading the model into memory
    attempts: int = 1

    def json(self) -> Any:
        """Parse the reply as JSON (use when chat() was given a schema)."""
        try:
            return json.loads(self.text)
        except json.JSONDecodeError as e:
            raise LLMError(f"Model reply is not valid JSON: {self.text[:200]!r}") from e


class LLMClient:
    """Calls a local Ollama model. Settings (model name, num_ctx, ...) come from config."""

    def __init__(self, settings: LLMSettings | None = None, http: httpx.Client | None = None):
        self.settings = settings or LLMSettings.from_env()
        # http can be swapped in tests (httpx.MockTransport) so no real server is needed.
        self._http = http or httpx.Client(
            base_url=self.settings.base_url, timeout=self.settings.timeout_s
        )

    def chat(self, system: str, user: str, schema: dict | None = None) -> LLMReply:
        """Send one system + user message and return the reply.

        schema: a JSON schema. If given, Ollama forces the reply into that shape.
        Raises LLMError if the call fails after retries, or the reply was cut off.
        """
        s = self.settings
        body: dict[str, Any] = {
            "model": s.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "think": s.think,
            "keep_alive": s.keep_alive,
            "options": {"num_ctx": s.num_ctx, "num_predict": s.num_predict, "temperature": s.temperature},
        }
        if schema is not None:
            body["format"] = schema

        started = time.perf_counter()
        data = self._post_with_retry(body)
        return self._to_reply(data, attempts=data.pop("_attempts"), started=started)

    def _post_with_retry(self, body: dict[str, Any]) -> dict[str, Any]:
        """POST /api/chat. Network errors and timeouts are retried max_retries times."""
        attempts = self.settings.max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                response = self._http.post("/api/chat", json=body)
            except (httpx.TransportError, httpx.TimeoutException) as e:
                if attempt == attempts:
                    raise LLMError(f"Ollama unreachable after {attempts} attempts: {e}") from e
                continue
            if response.status_code != 200:
                # 4xx/5xx (e.g. model not pulled) will not fix itself: do not retry.
                raise LLMError(f"Ollama returned {response.status_code}: {response.text[:200]}")
            data = response.json()
            data["_attempts"] = attempt
            return data
        raise AssertionError("unreachable")

    def _to_reply(self, data: dict[str, Any], attempts: int, started: float) -> LLMReply:
        """Turn Ollama's JSON into an LLMReply, refusing replies we cannot trust."""
        prompt_tokens = data.get("prompt_eval_count", 0)
        # Ollama silently drops the start of a prompt that does not fit in num_ctx.
        # If the prompt used the whole window, assume text was lost and fail loudly.
        if prompt_tokens >= self.settings.num_ctx:
            raise LLMError(
                f"Prompt filled the whole context ({prompt_tokens} >= num_ctx "
                f"{self.settings.num_ctx}); part of it was probably cut off."
            )
        if data.get("done_reason") == "length":
            raise LLMError("Reply was cut off before the model finished (done_reason=length).")
        return LLMReply(
            text=data["message"]["content"],
            model=data.get("model", self.settings.model),
            prompt_tokens=prompt_tokens,
            output_tokens=data.get("eval_count", 0),
            seconds=round(time.perf_counter() - started, 2),
            load_seconds=round(data.get("load_duration", 0) / 1e9, 2),  # ns -> s
            attempts=attempts,
        )


@dataclass
class FakeLLMClient:
    """Stand-in for LLMClient in unit tests.

    Give it the replies to return, in order. It records every call so a test can check
    what was sent (like a Mockito mock with thenReturn + verify).
    """

    replies: list[str]
    calls: list[dict[str, Any]] = field(default_factory=list)

    def chat(self, system: str, user: str, schema: dict | None = None) -> LLMReply:
        self.calls.append({"system": system, "user": user, "schema": schema})
        if not self.replies:
            raise LLMError("FakeLLMClient has no replies left")
        return LLMReply(text=self.replies.pop(0), model="fake")


class CachedLLM:
    """Same prompt -> same reply, across runs (G7).

    gemma at temperature 0 still gave different test cases and verdicts for identical input an
    hour apart, so statuses flipped between runs. This wrapper stores every successful reply
    under a hash of (model, system, user, schema); a rerun with unchanged input replays it.
    Any change (a note, a reviewer comment, a rule) changes the prompt, so it is asked fresh.
    It makes runs repeatable; it does not make the model more correct (the evals measure that).
    """

    def __init__(self, llm, path: Path):
        self.llm, self.path = llm, path
        self.settings = getattr(llm, "settings", None)
        self.calls = self.hits = 0
        self.cache: dict[str, dict] = {}
        if path.exists():
            for line in path.read_text().splitlines():
                if line.strip():
                    row = json.loads(line)
                    self.cache[row["key"]] = row

    def chat(self, system: str, user: str, schema: dict | None = None) -> LLMReply:
        model = getattr(self.settings, "model", "fake")
        k = hashlib.sha256(json.dumps([model, system, user, schema], sort_keys=True).encode()).hexdigest()
        self.calls += 1
        if k in self.cache:
            self.hits += 1
            return LLMReply(text=self.cache[k]["text"], model=model)
        reply = self.llm.chat(system, user, schema=schema)
        self.cache[k] = {"key": k, "text": reply.text}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a") as f:
            f.write(json.dumps(self.cache[k]) + "\n")
        return reply


if __name__ == "__main__":
    # Smoke test against the real model: uv run python -m rag_assistant.llm
    client = LLMClient()
    print(f"Calling {client.settings.model} at {client.settings.base_url} ...", file=sys.stderr)
    reply = client.chat("Answer in one word.", "What colour is the sky on a clear day?")
    print(reply)
