"""The model behind Agent 3: local Ollama (default), Claude or OpenAI.

All three have the same chat(system, user) -> LLMReply method as rag_assistant.llm.LLMClient, so
the rest of the agent does not know which one runs (one Java interface, three implementations).
The SDKs of the two cloud providers are optional: uv sync --extra cloud
"""

from __future__ import annotations

import os
import time
from dataclasses import replace
from typing import Any

from rag_assistant.config import LLMSettings
from rag_assistant.llm import LLMClient, LLMError, LLMReply

CLAUDE_MODEL = "claude-opus-5-6"
MAX_TOKENS = 16_000  # includes the model's own thinking, so far above the few lines we need


class ClaudeClient:
    """Claude through the official SDK. The SDK retries network errors and rate limits itself."""

    def __init__(self, model: str = CLAUDE_MODEL, sdk: Any = None):
        self.model = model
        if sdk is None:
            import anthropic
            sdk = anthropic.Anthropic()
        self.sdk = sdk

    def chat(self, system: str, user: str, schema: dict | None = None) -> LLMReply:
        import anthropic

        started = time.perf_counter()
        request: dict[str, Any] = {
            "model": self.model, "max_tokens": MAX_TOKENS, "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        if "haiku-4" not in self.model:
            request["output_config"] = {"effort": "medium"}
        if "haiku" not in self.model:  # a declined request is answered by another Claude model
            request |= {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            r = self.sdk.beta.messages.create(**request)
        except anthropic.AnthropicError as e:
            raise LLMError(f"Claude call failed: {e}") from e
        if r.stop_reason != "end_turn":
            raise LLMError(f"Claude did not finish its reply (stop_reason={r.stop_reason})")
        return LLMReply(text="".join(b.text for b in r.content if b.type == "text"), model=r.model,
                        prompt_tokens=r.usage.input_tokens, output_tokens=r.usage.output_tokens,
                        seconds=round(time.perf_counter() - started, 2))


class OpenAIClient:
    """OpenAI through the official SDK (Responses API)."""

    def __init__(self, model: str, sdk: Any = None):
        self.model = model
        if sdk is None:
            import openai
            sdk = openai.OpenAI()
        self.sdk = sdk

    def chat(self, system: str, user: str, schema: dict | None = None) -> LLMReply:
        import openai

        started = time.perf_counter()
        try:
            r = self.sdk.responses.create(model=self.model, instructions=system, input=user,
                                          max_output_tokens=MAX_TOKENS, store=False)
        except openai.OpenAIError as e:
            raise LLMError(f"OpenAI call failed: {e}") from e
        if r.status != "completed" or not r.output_text:
            raise LLMError(f"OpenAI did not finish its reply (status={r.status})")
        return LLMReply(text=r.output_text, model=r.model,
                        prompt_tokens=r.usage.input_tokens if r.usage else 0,
                        output_tokens=r.usage.output_tokens if r.usage else 0,
                        seconds=round(time.perf_counter() - started, 2))


def make_client(provider: str = "", model: str = ""):
    provider = (provider or os.environ.get("SCRIPT_LLM_PROVIDER") or "ollama").lower()
    model = model or os.environ.get("SCRIPT_LLM_MODEL", "")
    try:
        if provider == "ollama":
            s = LLMSettings.from_env()
            # A page snapshot is longer than the requirement rows the other agents send.
            return LLMClient(replace(s, model=model or s.model, num_ctx=max(s.num_ctx, 16_384)))
        if provider == "anthropic":
            return ClaudeClient(model or CLAUDE_MODEL)
        if provider == "openai":
            if not model:
                raise ValueError("Set SCRIPT_LLM_MODEL to the OpenAI model your account uses")
            return OpenAIClient(model)
    except ImportError as e:
        raise ValueError(f"The {provider} SDK is not installed: run  uv sync --extra cloud") from e
    raise ValueError(f"Unknown SCRIPT_LLM_PROVIDER {provider!r}: use ollama, anthropic or openai")
