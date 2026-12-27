"""Which model runs, for all three agents: local Ollama (default), Claude or OpenAI.

make_client() is the only place that decides. Every client has the same chat(system, user, schema)
-> LLMReply, so the agents do not know which one runs (one Java interface, three implementations).
Every client is wrapped in a Guard, which does three things around each call:
  1. masks login details and keys before a prompt leaves this machine
  2. stops the run at a set number of calls or a set cost
  3. adds up what was spent (spent() prints it; data/llm_usage.jsonl keeps it)

Prompt caching: a model does not read again what is exactly the beginning of an earlier prompt. So the
fixed instructions come first, and Agent 4 asks its questions about one page as one growing conversation
(history). Ollama does this by itself. Claude and OpenAI bill it at 5 to 10% of the input price, and
charge 25% extra to store it, so the clients mark only what is sent again.

    LLM_PROVIDER=ollama | anthropic | openai     default: ollama
    LLM_MODEL=...                                needed for openai; Claude has a default
    LLM_ALLOW_CLOUD=yes                          needed for anthropic and openai: cloud is off by default
    LLM_ALLOW_CLOUD_IMAGES=yes                   needed to send screenshots to the cloud: a login in a picture cannot be masked
    LLM_MAX_USD=2.00   LLM_MAX_CALLS=500         limits of one run in the cloud
    LLM_PRICE=2.00,10.00,0.10                    USD per 1M input,output,cached tokens, for a model not in PRICES
    SCRIPT_LLM_PROVIDER / SCRIPT_LLM_MODEL       another choice for Agent 4 only

The two cloud SDKs are optional: uv sync --extra cloud
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from rag_assistant.config import LLMSettings
from rag_assistant.llm import History, LLMClient, LLMError, LLMReply, RunStopped, turns

CLAUDE_MODEL = "claude-opus-5-6"
MAX_TOKENS = 16_000  # includes the model's own thinking, so far above the few lines we need
CLOUD = ("anthropic", "openai")
USAGE_FILE = Path("data/llm_usage.jsonl")
LOGIN_FILE = Path("automation/.env")  # the test account of Agent 4
MAX_USD, MAX_CALLS = 2.00, 500

# USD per 1M input, output and cached input tokens, standard rates, read on 2026-12-25 from the Claude model table and
# https://developers.openai.com/api/docs/pricing. Check them before you quote a cost to anyone.
PRICES = {
    "claude-opus-5-6": (4.00, 20.00, 0.20), "claude-sonnet-5-6": (2.00, 10.00, 0.10), "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "gpt-6.3-astra": (8.00, 40.00, 0.40), "gpt-6.2-sol": (2.00, 10.00, 0.10), "gpt-6.1-terra": (1.00, 5.00, 0.05),
    "gpt-6-luna": (0.10, 0.50, 0.01),
}
CACHE_WRITE = 1.25  # times the input price, both providers, at the default lifetime (Claude 5 minutes, OpenAI 30)


# ---- masking -----------------------------------------------------------------------------------------

def read_env(path: Path) -> dict[str, str]:
    """KEY=value lines of a .env file."""
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text().splitlines()
             if "=" in line and not line.lstrip().startswith("#"))
    return {k.strip(): v.strip().strip("'\"") for k, v in pairs}


def mask(text: str, secrets: dict[str, str]) -> str:
    """Replace each secret value by {{ITS_NAME}}.

    A long value is replaced anywhere. A short one ("demo") is also an ordinary word, so it is
    replaced only as a whole field value (at the end of a line, after ": ") or in quotes.
    """
    for name in sorted(secrets, key=lambda n: -len(secrets[n])):
        value, token = re.escape(secrets[name]), f"{{{{{name}}}}}"
        if len(secrets[name]) >= 8:
            text = re.sub(value, token, text)
        elif secrets[name]:
            text = re.sub(rf"(?m)(?<=: )\"?{value}\"?$", token, text)
            text = re.sub(rf"(?<=['\"]){value}(?=['\"])", token, text)
    return text


SECRET_NAME = re.compile(r"(EMAIL|PASSWORD|SECRET|TOKEN|API_KEY|DB_URL)$")


def known_secrets(login_file: Path = LOGIN_FILE) -> dict[str, str]:
    """The test accounts of every environment and every key or token in the environment variables, by name."""
    return {k: v for k, v in {**os.environ, **read_env(login_file), **other_logins(login_file)}.items() if SECRET_NAME.search(k.split(" ")[0]) and v}


def other_logins(login_file: Path = LOGIN_FILE) -> dict[str, str]:
    """The values of automation/.env.uat and the like, as "VALID_PASSWORD (uat)": hidden whichever environment is in use."""
    return {f"{k} ({f.name.removeprefix('.env.')})": v for f in sorted(login_file.parent.glob(f"{login_file.name}.*"))
            if f.name != ".env.example" for k, v in read_env(f).items()}


def without_keys(env: dict[str, str]) -> dict[str, str]:
    """The environment for a program we start (browser, Playwright): it never needs a model or GitHub key,
    or the test database."""
    return {k: v for k, v in env.items() if not re.search(r"(TOKEN|API_KEY|DB_URL)$", k)}


# ---- the cloud clients -----------------------------------------------------------------------------------

def strict(schema: Any) -> Any:
    """Both cloud APIs want additionalProperties: false on every object; Ollama does not need it."""
    if isinstance(schema, list):
        return [strict(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: strict(v) for k, v in schema.items()}
    return {**out, "additionalProperties": False} if schema.get("type") == "object" else out


def b64(image: bytes) -> str:
    return base64.b64encode(image).decode()


class ClaudeClient:
    """Claude through the official SDK. The SDK retries network errors and rate limits itself."""

    def __init__(self, model: str = CLAUDE_MODEL, sdk: Any = None):
        self.model = model
        if sdk is None:
            import anthropic
            sdk = anthropic.Anthropic()
        self.sdk = sdk

    def chat(self, system: str, user: str, schema: dict | None = None, history: History | None = None,
             images: list[bytes] | None = None) -> LLMReply:
        import anthropic

        started = time.perf_counter()
        config: dict[str, Any] = {} if "haiku-4" in self.model else {"effort": "medium"}
        if schema:
            config["format"] = {"type": "json_schema", "schema": strict(schema)}
        keep = {"type": "ephemeral"}  # stored for 5 minutes; every use starts the 5 minutes again
        request: dict[str, Any] = {"model": self.model, "max_tokens": MAX_TOKENS,
                                   "system": [{"type": "text", "text": system, "cache_control": keep}],
                                   "messages": [*turns(history), {"role": "user", "content": [
                                       *({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64(i)}}
                                         for i in images), {"type": "text", "text": user}] if images else user}]}
        if history is not None:  # a conversation: the next question starts with all of this
            request["cache_control"] = keep
        if config:
            request["output_config"] = config
        if "haiku" not in self.model:  # a declined request is answered by another Claude model
            request |= {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        try:
            r = self.sdk.beta.messages.create(**request)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError, anthropic.NotFoundError,
                anthropic.BadRequestError) as e:
            raise RunStopped(f"Claude refused the request, and trying again will not help: {e}") from e
        except TypeError as e:  # the SDK's way to say that it found no credentials
            raise RunStopped("No Claude credentials: set ANTHROPIC_API_KEY") from e
        except anthropic.AnthropicError as e:
            raise LLMError(f"Claude call failed: {e}") from e
        texts = [b.text for b in r.content if b.type == "text"]
        read, written = r.usage.cache_read_input_tokens or 0, r.usage.cache_creation_input_tokens or 0
        reply = LLMReply(text=(texts[-1] if schema else "".join(texts)) if texts else "", model=r.model,
                         prompt_tokens=r.usage.input_tokens + read + written,  # Claude counts the three apart
                         cached_tokens=read, cache_write_tokens=written, output_tokens=r.usage.output_tokens,
                         seconds=round(time.perf_counter() - started, 2))
        if r.stop_reason != "end_turn":  # refusal, max_tokens, schema_enforcement_failed: billed, but not usable
            raise LLMError(f"Claude did not finish its reply (stop_reason={r.stop_reason})", reply)
        return reply


CACHE_MARKS = re.compile(r"gpt-(5\.([6-9]|\d\d)|[6-9]|\d\d)")  # GPT-5.6 and later


class OpenAIClient:
    """OpenAI through the official SDK (Responses API)."""

    def __init__(self, model: str, sdk: Any = None):
        self.model = model
        if sdk is None:
            import openai
            try:
                sdk = openai.OpenAI()
            except openai.OpenAIError as e:
                raise ValueError("No OpenAI credentials: set OPENAI_API_KEY") from e
        self.sdk = sdk

    def chat(self, system: str, user: str, schema: dict | None = None, history: History | None = None,
             images: list[bytes] | None = None) -> LLMReply:
        import openai

        started = time.perf_counter()
        request: dict[str, Any] = {"model": self.model, "max_output_tokens": MAX_TOKENS, "store": False}
        messages = [*turns(history), {"role": "user", "content": [
            *({"type": "input_image", "image_url": f"data:image/png;base64,{b64(i)}"} for i in images),
            {"type": "input_text", "text": user}] if images else user}]
        if CACHE_MARKS.match(self.model):
            text = {"type": "input_text", "text": system, "prompt_cache_breakpoint": {"mode": "explicit"}}
            request["input"] = [{"role": "developer", "content": [text]}, *messages]
            # implicit also stores the end of the prompt: right for a conversation, wasted on a single question
            request["prompt_cache_options"] = {"mode": "explicit" if history is None else "implicit"}
        else:  # an older model caches by itself and refuses the marks
            request |= {"instructions": system, "input": messages}
        if schema:
            request["text"] = {"format": {"type": "json_schema", "name": "reply", "schema": strict(schema), "strict": True}}
        try:
            r = self.sdk.responses.create(**request)
        except (openai.AuthenticationError, openai.PermissionDeniedError, openai.NotFoundError, openai.BadRequestError) as e:
            raise RunStopped(f"OpenAI refused the request, and trying again will not help: {e}") from e
        except openai.OpenAIError as e:
            if getattr(e, "code", "") == "insufficient_quota":
                raise RunStopped(f"The OpenAI account has no credit left: {e}") from e
            raise LLMError(f"OpenAI call failed: {e}") from e
        details = r.usage.input_tokens_details if r.usage else None
        reply = LLMReply(text=r.output_text or "", model=r.model,
                         cached_tokens=getattr(details, "cached_tokens", 0) or 0,
                         cache_write_tokens=getattr(details, "cache_write_tokens", 0) or 0,
                         prompt_tokens=r.usage.input_tokens if r.usage else 0,
                         output_tokens=r.usage.output_tokens if r.usage else 0,
                         seconds=round(time.perf_counter() - started, 2))
        if r.status != "completed" or not r.output_text:  # cut off, or a refusal (then there is no output_text)
            raise LLMError(f"OpenAI gave no usable reply (status={r.status})", reply)
        return reply


# ---- the guard ----------------------------------------------------------------------------------------------

def price_of(model: str) -> tuple[float, float, float]:
    if own := os.environ.get("LLM_PRICE"):
        try:
            cost_in, cost_out, *cached = (float(x) for x in own.split(","))
            return cost_in, cost_out, cached[0] if cached else cost_in  # unknown: count it in full
        except ValueError:
            raise ValueError(f"LLM_PRICE must look like 2.00,10.00,0.10 (input,output,cached per 1M tokens), not {own!r}") from None
    if model not in PRICES:
        raise ValueError(f"No price is known for {model}, so the cost limit cannot work. "
                         "Set LLM_PRICE=<input>,<output> in USD per 1M tokens")
    return PRICES[model]


@dataclass
class Budget:
    """What one run may use and has used. All clients of a run share one."""

    max_calls: int | None = None  # None = no limit (local model)
    max_usd: float | None = None
    calls: int = 0
    tokens_in: int = 0
    tokens_cached: int = 0  # part of tokens_in
    tokens_out: int = 0
    usd: float = 0.0
    seconds: float = 0.0
    models: set[str] = field(default_factory=set)

    def check(self) -> None:
        """Before a call, so a run can pass the cost limit by one call at most."""
        if self.max_calls is not None and self.calls >= self.max_calls:
            raise RunStopped(f"Stopped at the limit of {self.max_calls} model calls (LLM_MAX_CALLS). {self.line()}")
        if self.max_usd is not None and self.usd >= self.max_usd:
            raise RunStopped(f"Stopped at the cost limit of ${self.max_usd:.2f} (LLM_MAX_USD). {self.line()}")

    def line(self) -> str:
        cost = "local, no cost" if self.max_usd is None else f"about ${self.usd:.4f} of ${self.max_usd:.2f}"
        return (f"Model use: {', '.join(sorted(self.models)) or 'none'}; {self.calls} calls, {self.tokens_in} tokens in "
                f"({self.tokens_cached} from the prompt cache), "
                f"{self.tokens_out} out, {self.seconds:.0f} s; {cost}")


class Guard:
    """Any client, with masking, limits and a running total around each call."""

    def __init__(self, llm, budget: Budget, cloud: bool, secrets: dict[str, str] | None = None, usage_file: Path = USAGE_FILE):
        self.llm, self.budget, self.cloud, self.usage_file = llm, budget, cloud, usage_file
        self.secrets, self.model = secrets or {}, llm.model
        self.settings = getattr(llm, "settings", None)
        self.price = price_of(llm.model) if cloud else (0.0, 0.0, 0.0)

    def chat(self, system: str, user: str, schema: dict | None = None, history: History | None = None,
             images: list[bytes] | None = None) -> LLMReply:
        self.budget.check()
        if self.cloud and images and os.environ.get("LLM_ALLOW_CLOUD_IMAGES", "").lower() != "yes":
            raise RunStopped("Screenshots are not sent to a cloud model: a login or name inside a picture cannot be masked. "
                             "Load the document with the local model (without --env-file .env); the text it reads is kept "
                             "and used by every model. Or set LLM_ALLOW_CLOUD_IMAGES=yes if the client agrees")
        if self.cloud:
            system, user = mask(system, self.secrets), mask(user, self.secrets)
            history = history and [(mask(q, self.secrets), mask(a, self.secrets)) for q, a in history]
        try:
            reply = self.llm.chat(system, user, schema=schema, history=history, **({"images": images} if images else {}))
        except LLMError as e:  # an unusable reply is billed too
            self.count(e.reply or LLMReply(text="", model=self.model), str(e))
            raise
        self.count(reply)
        return reply

    def count(self, reply: LLMReply, error: str = "") -> None:
        b = self.budget
        price = PRICES.get(reply.model, self.price) if self.cloud else self.price
        fresh = reply.prompt_tokens - reply.cached_tokens - reply.cache_write_tokens
        usd = (fresh * price[0] + reply.cache_write_tokens * price[0] * CACHE_WRITE + reply.cached_tokens * price[2]
               + reply.output_tokens * price[1]) / 1_000_000
        b.calls, b.usd, b.seconds = b.calls + 1, b.usd + usd, b.seconds + reply.seconds
        b.tokens_in, b.tokens_out = b.tokens_in + reply.prompt_tokens, b.tokens_out + reply.output_tokens
        b.tokens_cached += reply.cached_tokens
        b.models.add(self.model)
        if self.cloud:  # numbers only, never the prompt
            self.usage_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.usage_file, "a") as f:
                f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "model": reply.model,
                                    "tokens_in": reply.prompt_tokens, "tokens_cached": reply.cached_tokens,
                                    "tokens_written": reply.cache_write_tokens, "tokens_out": reply.output_tokens,
                                    "usd": round(usd, 6), "seconds": reply.seconds, "error": bool(error)}) + "\n")


# ---- the choice ---------------------------------------------------------------------------------------------

_run: Budget | None = None  # one per process: every command is one run


def choice(prefix: str = "") -> tuple[str, str]:
    """(provider, model) from the environment. prefix "SCRIPT_" is Agent 4's own choice, if it has one."""
    provider = (os.environ.get("LLM_PROVIDER") or "ollama").lower()
    model = os.environ.get("LLM_MODEL", "")
    if own := prefix and os.environ.get(f"{prefix}LLM_PROVIDER", "").lower():
        model = model if own == provider else ""  # a model name of another provider means nothing here
        provider = own
    model = (prefix and os.environ.get(f"{prefix}LLM_MODEL")) or model
    if provider == "ollama":
        model = model or LLMSettings.from_env().model
    return provider, model or (CLAUDE_MODEL if provider == "anthropic" else "")


def make_client(prefix: str = "", min_ctx: int = 0, timeout_s: float = 0, min_predict: int = 0) -> Guard:
    """The client every agent uses. min_ctx, min_predict and timeout_s matter for the local model only."""
    global _run
    provider, model = choice(prefix)
    if provider not in ("ollama", *CLOUD):
        raise ValueError(f"Unknown LLM_PROVIDER {provider!r}: use ollama, anthropic or openai")
    cloud = provider in CLOUD
    if cloud and os.environ.get("LLM_ALLOW_CLOUD", "").lower() != "yes":
        raise ValueError(f"{provider} is a cloud model: requirements, test cases and page text would leave this machine. "
                         "If the client agrees, set LLM_ALLOW_CLOUD=yes")
    if provider == "openai" and not model:
        raise ValueError("Set LLM_MODEL to the OpenAI model your account uses")
    limit_calls, limit_usd = os.environ.get("LLM_MAX_CALLS"), os.environ.get("LLM_MAX_USD")
    if _run is None:
        _run = Budget()
    if cloud or limit_calls:
        _run.max_calls = int(limit_calls or MAX_CALLS)
    if cloud:
        _run.max_usd = float(limit_usd or MAX_USD)
    try:
        if provider == "ollama":
            s = LLMSettings.from_env()
            llm: Any = LLMClient(replace(s, model=model, num_ctx=max(s.num_ctx, min_ctx), timeout_s=max(s.timeout_s, timeout_s),
                                         num_predict=max(s.num_predict, min_predict)))
        else:
            llm = ClaudeClient(model) if provider == "anthropic" else OpenAIClient(model)
    except ImportError as e:
        raise ValueError(f"The {provider} SDK is not installed: run  uv sync --extra cloud") from e
    return Guard(llm, _run, cloud, known_secrets() if cloud else None)


def run_budget() -> Budget:
    return _run or Budget()


def spent() -> str:
    """One line for the end of every command and report."""
    return run_budget().line()
