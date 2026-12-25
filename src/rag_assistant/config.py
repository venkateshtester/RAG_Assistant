"""All settings in one place. Change the model here (or by environment variable), not in code.

Environment variables override the defaults, for example:
    RAG_LLM_MODEL=qwen3.5:9b uv run python -m rag_assistant.llm
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMSettings:
    base_url: str = "http://localhost:11434"
    model: str = "gemma4:e4b"
    # Ollama's default context can be too small and it cuts the prompt WITHOUT an error.
    # 8192 tokens fits our retrieved chunks; LLMClient checks we never fill it.
    num_ctx: int = 8192
    # Cap on reply length. A runaway reply (e.g. a JSON whitespace loop) then fails in seconds
    # with done_reason=length, which LLMClient turns into an error, instead of hanging.
    num_predict: int = 1024
    temperature: float = 0.0  # same input -> (nearly) same output; needed for evals
    think: bool = False  # gemma4 can "think" first; off = faster, and our tasks are short
    timeout_s: float = 120.0  # first call also loads the model (~9 s on this Mac)
    max_retries: int = 1  # retry once on a network error or timeout, then give up
    keep_alive: str = "10m"  # how long Ollama keeps the model in memory after a call

    @classmethod
    def from_env(cls) -> LLMSettings:
        """Defaults, overridden by any RAG_LLM_* environment variables that are set."""
        env = os.environ.get
        defaults = cls()
        return cls(
            base_url=env("RAG_LLM_BASE_URL", defaults.base_url),
            model=env("RAG_LLM_MODEL", defaults.model),
            num_ctx=int(env("RAG_LLM_NUM_CTX", defaults.num_ctx)),
            num_predict=int(env("RAG_LLM_NUM_PREDICT", defaults.num_predict)),
            temperature=float(env("RAG_LLM_TEMPERATURE", defaults.temperature)),
            think=env("RAG_LLM_THINK", str(defaults.think)).lower() == "true",
            timeout_s=float(env("RAG_LLM_TIMEOUT_S", defaults.timeout_s)),
            max_retries=int(env("RAG_LLM_MAX_RETRIES", defaults.max_retries)),
            keep_alive=env("RAG_LLM_KEEP_ALIVE", defaults.keep_alive),
        )


# Domain view for Agent 2 (domains/README.md): the file domains/<DOMAIN>.md. "none" switches it off.
DOMAIN = os.environ.get("RAG_DOMAIN", "ecommerce")

# Hard limit for every LangGraph graph (LangGraph's own default is about 10,000 steps).
# The longest path today is 7 nodes; reaching 15 means a routing bug, and raises GraphRecursionError.
GRAPH_LIMITS = {"recursion_limit": 15}
