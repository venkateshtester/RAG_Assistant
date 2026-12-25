"""The model behind Agent 3: the shared choice of rag_assistant.providers, or its own with SCRIPT_LLM_PROVIDER."""

from __future__ import annotations

from rag_assistant.providers import Guard, make_client as shared


def make_client() -> Guard:
    # A page snapshot is longer than the requirement rows the other agents send.
    return shared("SCRIPT_", min_ctx=16_384)
