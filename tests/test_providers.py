"""The model layer of all three agents: choice, JSON format, masking, budget. No real model is called:
the real Claude and OpenAI SDKs talk to a small web server in this file."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from rag_assistant import providers
from rag_assistant.answer import ANSWER_SCHEMA
from rag_assistant.llm import CachedLLM, FakeLLMClient, LLMClient, LLMError, LLMReply, RunStopped
from rag_assistant.providers import Budget, Guard, choice, make_client, mask, strict
from rag_assistant.query_plan import schema as plan_schema

ANSWER = {"answer": "yes", "status": "answered"}


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_ALLOW_CLOUD", "LLM_MAX_USD", "LLM_MAX_CALLS", "LLM_PRICE",
                 "SCRIPT_LLM_PROVIDER", "SCRIPT_LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(providers, "_run", None)
    monkeypatch.setattr(Guard.__init__, "__defaults__", (None, tmp_path / "usage.jsonl"))
    login = tmp_path / ".env"
    login.write_text("VALID_EMAIL=user@shop.test\nVALID_PASSWORD=demo\nBASE_URL=https://shop.test\n")
    monkeypatch.setattr(providers.known_secrets, "__defaults__", (login,))


@pytest.fixture
def cloud(monkeypatch):
    """Both APIs, on this machine. `server.reply` changes parts of the answer, `server.seen` holds the requests."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.server.seen.append(body)
            text = json.dumps(ANSWER)
            if "messages" in self.path:
                out = {"id": "m", "type": "message", "role": "assistant", "model": body["model"], "stop_reason": "end_turn",
                       "stop_sequence": None, "content": [{"type": "text", "text": text}],
                       "usage": {"input_tokens": 1_000_000, "output_tokens": 100_000}}
            else:
                out = {"id": "r", "object": "response", "created_at": 0, "model": body["model"], "status": "completed",
                       "output": [{"id": "o", "type": "message", "role": "assistant", "status": "completed",
                                   "content": [{"type": "output_text", "text": text, "annotations": []}]}],
                       "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
                       "usage": {"input_tokens": 1_000_000, "output_tokens": 100_000, "total_tokens": 1_100_000,
                                 "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}}}
            data = json.dumps({**out, **self.server.reply}).encode()
            self.send_response(self.server.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_): pass

    pytest.importorskip("anthropic"), pytest.importorskip("openai")
    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.seen, server.reply, server.status = [], {}, 200
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    for name, value in {"ANTHROPIC_BASE_URL": url, "ANTHROPIC_API_KEY": "key-for-claude", "OPENAI_BASE_URL": f"{url}/v1",
                        "OPENAI_API_KEY": "key-for-openai", "LLM_ALLOW_CLOUD": "yes"}.items():
        monkeypatch.setenv(name, value)
    yield server
    server.shutdown()


def use(monkeypatch, provider, model=""):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    if model:
        monkeypatch.setenv("LLM_MODEL", model)
    return make_client()


CHOICES = [("anthropic", ""), ("openai", "gpt-6.2-sol")]


# ---- the choice -----------------------------------------------------------------------------------------

def test_the_local_model_is_the_default():
    llm = make_client()
    assert isinstance(llm.llm, LLMClient) and not llm.cloud and llm.budget.max_usd is None


def test_cloud_is_off_until_the_client_switches_it_on(monkeypatch):
    with pytest.raises(ValueError, match="LLM_ALLOW_CLOUD=yes"):
        use(monkeypatch, "anthropic")
    with pytest.raises(ValueError, match="Unknown"):
        use(monkeypatch, "other")


def test_agent_3_can_have_its_own_model(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_MODEL", "gpt-6.2-sol")
    assert choice("SCRIPT_") == ("openai", "gpt-6.2-sol")
    monkeypatch.setenv("SCRIPT_LLM_PROVIDER", "anthropic")
    assert choice("SCRIPT_") == ("anthropic", "claude-opus-5-6")  # the OpenAI model name does not leak in
    assert choice() == ("openai", "gpt-6.2-sol")


def test_a_model_without_a_price_needs_one(monkeypatch, cloud):
    with pytest.raises(ValueError, match="LLM_PRICE"):
        use(monkeypatch, "openai", "gpt-new")
    monkeypatch.setenv("LLM_PRICE", "1,2")
    assert make_client().price == (1.0, 2.0, 1.0)  # no cached price given: counted in full
    monkeypatch.setenv("LLM_PRICE", "1,2,0.1")
    assert make_client().price == (1.0, 2.0, 0.1)


# ---- the request ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("provider, model", CHOICES)
def test_the_json_format_reaches_both_providers(monkeypatch, cloud, provider, model):
    reply = use(monkeypatch, provider, model).chat("s", "u", schema=ANSWER_SCHEMA)
    assert reply.json() == ANSWER
    body = cloud.seen[0]
    sent = body["output_config"]["format"] if provider == "anthropic" else body["text"]["format"]
    assert sent["type"] == "json_schema" and sent["schema"]["additionalProperties"] is False
    assert "additionalProperties" not in ANSWER_SCHEMA  # the shared schema is not changed


def test_every_object_in_a_schema_is_closed():
    closed = strict({"type": "object", "properties": {"a": {"anyOf": [{"type": "object", "properties": {}}, {"type": "null"}]}}})
    assert closed["properties"]["a"]["anyOf"][0]["additionalProperties"] is False
    assert strict(plan_schema(["Cart"]))["properties"]["section"] == plan_schema(["Cart"])["properties"]["section"]


@pytest.mark.parametrize("provider, model", CHOICES)
def test_login_details_and_keys_never_leave(monkeypatch, cloud, provider, model):
    use(monkeypatch, provider, model).chat("key-for-claude", 'user@shop.test logs in with "demo" in the demo shop')
    sent = json.dumps(cloud.seen[0])
    assert "user@shop.test" not in sent and "key-for-claude" not in sent and '\\"demo\\"' not in sent
    assert "{{VALID_EMAIL}}" in sent and "in the demo shop" in sent  # an ordinary word stays


def test_mask_leaves_text_without_secrets_alone():
    assert mask("Open the demo shop", {"P": "demo", "EMPTY": ""}) == "Open the demo shop"


@pytest.mark.parametrize("provider, model, part, status", [
    ("anthropic", "", {"stop_reason": "schema_enforcement_failed"}, 200), ("anthropic", "", {"stop_reason": "refusal", "content": []}, 200),
    ("openai", "gpt-6.2-sol", {"status": "incomplete"}, 200),
    ("openai", "gpt-6.2-sol", {"output": [{"id": "o", "type": "message", "role": "assistant", "status": "completed",
                                           "content": [{"type": "refusal", "refusal": "no"}]}]}, 200)])
def test_an_unusable_reply_is_an_error_and_is_still_paid(monkeypatch, cloud, provider, model, part, status):
    cloud.reply = part
    llm = use(monkeypatch, provider, model)
    with pytest.raises(LLMError):
        llm.chat("s", "u")
    assert llm.budget.calls == 1 and llm.budget.usd > 0


@pytest.mark.parametrize("provider, model", CHOICES)
def test_a_wrong_key_stops_the_run_at_once(monkeypatch, cloud, provider, model):
    cloud.status, cloud.reply = 401, {"error": {"type": "authentication_error", "message": "bad key"}, "type": "error"}
    with pytest.raises(RunStopped):
        use(monkeypatch, provider, model).chat("s", "u")
    assert len(cloud.seen) == 1


def test_programs_we_start_get_no_keys():
    env = {"ANTHROPIC_API_KEY": "a", "GITHUB_TOKEN": "b", "VALID_PASSWORD": "c", "PATH": "d"}
    assert providers.without_keys(env) == {"VALID_PASSWORD": "c", "PATH": "d"}


# ---- prompt caching ------------------------------------------------------------------------------------------

TALK = [("page and question 1", "reply 1")]


def test_claude_keeps_the_instructions_and_a_conversation(monkeypatch, cloud):
    monkeypatch.setenv("LLM_MAX_USD", "50")
    llm = use(monkeypatch, "anthropic")
    llm.chat("rules", "one question")
    llm.chat("rules", "question 2", history=TALK)
    single, talk = cloud.seen
    assert single["system"][0]["cache_control"] == talk["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in single and talk["cache_control"] == {"type": "ephemeral"}  # a single question is not stored
    assert [m["content"] for m in talk["messages"]] == ["page and question 1", "reply 1", "question 2"]


def test_openai_stores_only_what_is_sent_again(monkeypatch, cloud):
    monkeypatch.setenv("LLM_MAX_USD", "50")
    llm = use(monkeypatch, "openai", "gpt-6.2-sol")
    llm.chat("rules", "one question")
    llm.chat("rules", "question 2", history=TALK)
    single, talk = cloud.seen
    assert single["input"][0]["content"][0]["prompt_cache_breakpoint"] == {"mode": "explicit"}
    assert single["prompt_cache_options"] == {"mode": "explicit"} and talk["prompt_cache_options"] == {"mode": "implicit"}
    assert [m["content"] for m in talk["input"][1:]] == ["page and question 1", "reply 1", "question 2"]
    monkeypatch.setenv("LLM_PRICE", "1,2")
    use(monkeypatch, "openai", "gpt-5.5").chat("rules", "q")  # an older model refuses the marks
    assert cloud.seen[2]["instructions"] == "rules" and "prompt_cache_options" not in cloud.seen[2]


def test_cached_tokens_are_counted_and_cost_less(monkeypatch, cloud):
    """100k new + 100k stored + 800k from the cache, 0 out."""
    cloud.reply = {"usage": {"input_tokens": 100_000, "cache_creation_input_tokens": 100_000, "cache_read_input_tokens": 800_000,
                             "output_tokens": 0}}
    llm = use(monkeypatch, "anthropic")
    reply = llm.chat("s", "u")
    assert (reply.prompt_tokens, reply.cached_tokens, reply.cache_write_tokens) == (1_000_000, 800_000, 100_000)
    assert llm.budget.usd == pytest.approx(0.4 + 0.5 + 0.16)  # without the cache: 4.00
    assert "1000000 tokens in (800000 from the prompt cache)" in providers.spent()
    cloud.reply = {"usage": {"input_tokens": 1_000_000, "output_tokens": 0, "total_tokens": 1_000_000,
                             "input_tokens_details": {"cached_tokens": 800_000, "cache_write_tokens": 100_000},
                             "output_tokens_details": {"reasoning_tokens": 0}}}
    before = llm.budget.usd
    use(monkeypatch, "openai", "gpt-6.2-sol").chat("s", "u")
    assert llm.budget.usd - before == pytest.approx(0.2 + 0.25 + 0.08)


def test_a_conversation_is_masked_too(monkeypatch, cloud):
    use(monkeypatch, "anthropic").chat("s", "u", history=[("user@shop.test", "ok")])
    assert "user@shop.test" not in json.dumps(cloud.seen[0])


def test_a_saved_reply_belongs_to_its_conversation(tmp_path):
    llm = CachedLLM(Local(["a", "b"]), tmp_path / "c.jsonl")
    assert [llm.chat("s", "u").text, llm.chat("s", "u", history=TALK).text, llm.chat("s", "u").text] == ["a", "b", "a"]


# ---- the budget ---------------------------------------------------------------------------------------------

def test_the_cost_limit_stops_the_next_call(monkeypatch, cloud, tmp_path):
    """1M in and 100k out on Opus 5.6 = 4 + 2 = $6, over the $5 limit after one call."""
    monkeypatch.setenv("LLM_MAX_USD", "5")
    llm = use(monkeypatch, "anthropic")
    llm.chat("s", "u")
    assert llm.budget.usd == pytest.approx(6.0) and "about $6.0000 of $5.00" in providers.spent()
    with pytest.raises(RunStopped, match="LLM_MAX_USD"):
        make_client().chat("s", "u")  # a second client of the same run shares the budget
    assert len(cloud.seen) == 1
    line = json.loads((tmp_path / "usage.jsonl").read_text())
    assert line["usd"] == 6.0 and set(line) == {"at", "model", "tokens_in", "tokens_cached", "tokens_written", "tokens_out", "usd", "seconds", "error"}


class Local(FakeLLMClient):
    model = "fake"


def test_the_call_limit_also_works_locally():
    llm = Guard(Local(["a", "b"]), Budget(max_calls=1), cloud=False)
    llm.chat("s", "u")
    with pytest.raises(RunStopped, match="LLM_MAX_CALLS"):
        llm.chat("s", "u")


def test_replayed_replies_are_free_and_never_shared_between_models(tmp_path):
    """So a run that hit its limit goes on where it stopped."""
    def client(name, replies, calls):
        fake = Local(replies)
        fake.model = name
        return CachedLLM(Guard(fake, Budget(max_calls=calls), cloud=False), tmp_path / "c.jsonl")
    first = client("claude", ["one", "two"], 1)
    first.chat("s", "1")
    with pytest.raises(RunStopped):
        first.chat("s", "2")
    again = client("claude", ["two"], 1)
    assert [again.chat("s", "1").text, again.chat("s", "2").text] == ["one", "two"]
    assert client("gpt", ["other"], 1).chat("s", "1").text == "other"


def test_the_local_reply_shape_is_unchanged():
    assert Guard(Local(["x"]), Budget(), cloud=False).chat("s", "u") == LLMReply(text="x", model="fake")


def test_every_eval_script_can_still_import_what_it_needs():
    """Two evals were broken for a day because nothing ran them after a function was removed."""
    import ast
    import importlib
    from pathlib import Path
    for script in Path("evals").glob("*.py"):
        for node in ast.walk(ast.parse(script.read_text())):
            if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in ("rag_assistant", "testcase_agent", "script_agent"):
                module = importlib.import_module(node.module)
                missing = [a.name for a in node.names if not hasattr(module, a.name)]
                assert not missing, f"{script.name}: {node.module} has no {missing}"
