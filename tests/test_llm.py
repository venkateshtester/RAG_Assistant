"""Tests for LLMClient. No real model: httpx.MockTransport plays the Ollama server.

The one test marked `ollama` calls the real model; it is skipped unless you run:
    uv run pytest -m ollama
"""

import json

import httpx
import pytest

from rag_assistant.config import LLMSettings
from rag_assistant.llm import FakeLLMClient, LLMClient, LLMError

SETTINGS = LLMSettings(model="test-model", num_ctx=8192, max_retries=1)


def ollama_reply(content="hello", done_reason="stop", prompt_eval_count=50) -> dict:
    """A minimal /api/chat response body, shaped like Ollama's."""
    return {
        "model": "test-model",
        "message": {"role": "assistant", "content": content},
        "done": True,
        "done_reason": done_reason,
        "prompt_eval_count": prompt_eval_count,
        "eval_count": 5,
        "load_duration": 2_000_000_000,  # nanoseconds
    }


def client_with(handler) -> LLMClient:
    """An LLMClient whose HTTP calls go to `handler` instead of the network."""
    http = httpx.Client(base_url="http://fake", transport=httpx.MockTransport(handler))
    return LLMClient(SETTINGS, http=http)


def test_request_body_carries_model_and_settings():
    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.update(json.loads(request.content))
        return httpx.Response(200, json=ollama_reply())

    schema = {"type": "object", "properties": {"junk": {"type": "boolean"}}}
    client_with(handler).chat("sys", "hi", schema=schema)

    assert sent["model"] == "test-model"
    assert sent["stream"] is False
    assert sent["options"] == {"num_ctx": 8192, "num_predict": 1024, "temperature": 0.0}
    assert sent["format"] == schema
    assert [m["role"] for m in sent["messages"]] == ["system", "user"]


def test_reply_fields_are_filled():
    reply = client_with(lambda r: httpx.Response(200, json=ollama_reply("OK"))).chat("s", "u")
    assert (reply.text, reply.prompt_tokens, reply.output_tokens) == ("OK", 50, 5)
    assert reply.load_seconds == 2.0
    assert reply.attempts == 1


def test_full_context_is_an_error_not_a_silent_cut():
    handler = lambda r: httpx.Response(200, json=ollama_reply(prompt_eval_count=8192))
    with pytest.raises(LLMError, match="context"):
        client_with(handler).chat("s", "u")


def test_cut_off_reply_is_an_error():
    handler = lambda r: httpx.Response(200, json=ollama_reply(done_reason="length"))
    with pytest.raises(LLMError, match="cut off"):
        client_with(handler).chat("s", "u")


def test_timeout_is_retried_once_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, json=ollama_reply())

    assert client_with(handler).chat("s", "u").attempts == 2


def test_gives_up_after_retries():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMError, match="after 2 attempts"):
        client_with(handler).chat("s", "u")


def test_http_error_is_not_retried():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(404, json={"error": "model not found"})

    with pytest.raises(LLMError, match="404"):
        client_with(handler).chat("s", "u")
    assert len(calls) == 1


def test_json_helper_rejects_bad_json():
    reply = client_with(lambda r: httpx.Response(200, json=ollama_reply("not json"))).chat("s", "u")
    with pytest.raises(LLMError, match="not valid JSON"):
        reply.json()


def test_fake_client_returns_replies_in_order_and_records_calls():
    fake = FakeLLMClient(replies=['{"junk": true}', "second"])
    assert fake.chat("s", "first question").json() == {"junk": True}
    assert fake.chat("s", "u").text == "second"
    assert fake.calls[0]["user"] == "first question"
    with pytest.raises(LLMError):
        fake.chat("s", "u")


@pytest.mark.ollama
def test_real_model_answers_in_json():
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}
    client = LLMClient()
    reply = client.chat("Reply in JSON.", "Say OK.", schema=schema)
    assert "answer" in reply.json()
    assert reply.prompt_tokens < client.settings.num_ctx


def test_a_conversation_is_sent_in_order_and_the_cached_part_is_counted():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={**ollama_reply(), "prompt_eval_cached_count": 40})
    llm = LLMClient(http=httpx.Client(transport=httpx.MockTransport(handler), base_url="http://x"))
    assert llm.chat("s", "q2", history=[("q1", "a1")]).cached_tokens == 40
    assert [(m["role"], m["content"]) for m in seen[0]["messages"]] == [("system", "s"), ("user", "q1"), ("assistant", "a1"), ("user", "q2")]
