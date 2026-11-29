"""The single place where ForgeAI talks to a model: local (Ollama, the default) or online
(Groq's free tier, open models only; owner-requested for hosting, not in the PDF).

Every other module calls `ask()` or `embed()` from here. That gives us, in one place:
- a fixed answer shape: we pass a pydantic model, Ollama is forced to return JSON
  matching it, and we validate it again ourselves (never trust the model's output);
- a timeout on every call, and a small number of retries;
- a log line per call (model, purpose, time taken, tokens), so a run can be audited
  and so we can later enforce a token/time budget.
"""

from __future__ import annotations

import contextvars
import json
import os
import time
import urllib.error
import urllib.request
import types
import typing
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

import ollama
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """The model could not produce a valid answer after all retries."""


class RateLimited(RuntimeError):
    """The online backend's free-tier limit was hit."""


def _env(name: str, default: str) -> str:
    return os.environ.get(name) or default


# Hosted website: each visitor's own Groq key, for their requests only (never saved, never
# shared between visitors). When set, it wins over GROQ_API_KEY.
_VISITOR_KEY: contextvars.ContextVar[str] = contextvars.ContextVar("visitor_key", default="")


def use_visitor_key(key: str) -> None:
    _VISITOR_KEY.set(key)


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
# Groq free tier (checked 2026-11-28): open models only, about 8K tokens/minute and 200K
# tokens/day per model. Factory/judge and agent stay different models (self-preference bias).
GROQ_DEFAULTS = {"model": "qwen/qwen3.8-27b", "agent_model": "openai/gpt-oss-20b"}
OLLAMA_DEFAULTS = {"model": "qwen3.5:9b", "agent_model": "qwen3.5:4b"}


@dataclass
class Settings:
    # read when a Settings is made (not at import), so a saved setup choice applies
    backend: str = field(default_factory=lambda: _env("FORGE_BACKEND", "ollama"))  # or "groq"
    host: str = field(default_factory=lambda: _env("OLLAMA_HOST", "http://127.0.0.1:11434"))
    model: str = field(default_factory=lambda: _env("FORGE_MODEL", ""))  # factory: intake, guard, judge
    # the generated agents run on a smaller, ~2x faster model; this also means the judge
    # (9b) never grades its own model's answers (a defence against self-preference bias)
    agent_model: str = field(default_factory=lambda: _env("FORGE_AGENT_MODEL", ""))
    embed_model: str = field(default_factory=lambda: _env("FORGE_EMBED_MODEL", "nomic-embed-text"))
    groq_key: str = field(default_factory=lambda: _VISITOR_KEY.get() or _env("GROQ_API_KEY", ""),
                          repr=False)
    timeout_s: float = field(default_factory=lambda: float(_env("FORGE_LLM_TIMEOUT_S", "180")))
    max_retries: int = 2  # extra attempts after the first one
    num_ctx: int = 8192  # context window in tokens

    def __post_init__(self):
        if self.backend not in ("ollama", "groq"):
            raise ValueError(f"FORGE_BACKEND must be 'ollama' or 'groq', not '{self.backend}'")
        defaults = GROQ_DEFAULTS if self.backend == "groq" else OLLAMA_DEFAULTS
        self.model = self.model or defaults["model"]
        self.agent_model = self.agent_model or defaults["agent_model"]
        if self.backend == "groq" and ":" in self.model:
            # a bot built locally names an Ollama model ("qwen3.5:4b"): use the Groq one
            self.model = (GROQ_DEFAULTS["model"] if self.model == OLLAMA_DEFAULTS["model"]
                          else GROQ_DEFAULTS["agent_model"])


@dataclass
class Usage:
    """Running totals for the whole run (used for reporting and budgets)."""

    calls: int = 0
    failures: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    by_purpose: dict[str, int] = field(default_factory=dict)


class LLM:
    def __init__(self, settings: Settings | None = None, log_path: Path | None = None):
        self.s = settings or Settings()
        self.groq = self.s.backend == "groq"
        self.client = None if self.groq else ollama.Client(host=self.s.host, timeout=self.s.timeout_s)
        self.log_path = log_path
        self.usage = Usage()
        # Ollama can force the JSON shape for most models ("structured output"). Some models
        # (e.g. qwen3.5 on Ollama 0.40) refuse it; then we switch to "prompt mode": put the
        # schema in the instructions and validate the reply ourselves. Same checks either way.
        self.native_json = not self.groq  # Groq: JSON mode + our template, same checks

    @property
    def can_embed(self) -> bool:
        """Groq has no embedding model: search then uses keywords (BM25) only."""
        return not self.groq

    # ---- startup check -------------------------------------------------------
    def check_ready(self) -> None:
        """Fail loudly at start if Ollama is down or a model is missing (or no Groq key)."""
        if self.groq:
            if not self.s.groq_key:
                raise LLMError("Online mode needs a free Groq key: set GROQ_API_KEY "
                               "(get one at console.groq.com).")
            return
        try:
            installed = {m.model for m in self.client.list().models}
        except Exception as e:  # connection refused, timeout, ...
            raise LLMError(
                f"Cannot reach Ollama at {self.s.host}. Start it with `ollama serve`. ({e})"
            ) from e
        for name in (self.s.model, self.s.agent_model, self.s.embed_model):
            if name not in installed and f"{name}:latest" not in installed:
                raise LLMError(f"Model '{name}' is not installed. Run `ollama pull {name}`.")

    # ---- main entry point ----------------------------------------------------
    def ask(
        self,
        prompt: str,
        schema: type[T],
        *,
        system: str | None = None,
        purpose: str = "general",
        temperature: float = 0.0,
    ) -> T:
        """Ask the model and get back a validated `schema` object, or raise LLMError."""
        json_schema = schema.model_json_schema()
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        last_err = ""
        attempt = 0
        while attempt < 1 + self.s.max_retries:
            if last_err:  # tell the model what was wrong last time
                messages.append(
                    {"role": "user", "content": f"Your last reply was invalid: {last_err}. "
                     "Reply again with JSON that matches the schema exactly."}
                )
            t0 = time.monotonic()
            raw, resp = "", None
            try:
                if self.groq:
                    resp = self._groq_chat(_with_template(messages, schema), temperature)
                else:
                    resp = self.client.chat(
                        model=self.s.model,
                        messages=messages if self.native_json else _with_template(messages, schema),
                        format=json_schema if self.native_json else None,
                        think=False,  # no hidden "thinking" text: faster, and we only want the JSON
                        options={"temperature": temperature, "num_ctx": self.s.num_ctx},
                    )
                raw = resp.message.content or ""
                result = _parse(raw, schema)
                self._record(purpose, attempt, t0, resp, ok=True)
                return result
            except ValidationError as e:
                last_err = _short(str(e))
                messages.append({"role": "assistant", "content": raw})
            except RateLimited as e:  # waiting longer would not help: say so plainly
                self._record(purpose, attempt, t0, resp, ok=False, error=str(e))
                self.usage.failures += 1
                raise LLMError(str(e)) from e
            except ollama.ResponseError as e:
                if self.native_json and "structured output is unavailable" in str(e):
                    self.native_json = False  # switch modes; does not count as a failed attempt
                    last_err = ""
                    continue
                last_err = _short(f"ResponseError: {e}")
            except Exception as e:  # timeout, connection error
                last_err = _short(f"{type(e).__name__}: {e}")
            self._record(purpose, attempt, t0, resp, ok=False, error=last_err)
            attempt += 1

        self.usage.failures += 1
        raise LLMError(f"[{purpose}] no valid answer after {1 + self.s.max_retries} tries: {last_err}")

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Turn texts into vectors (lists of numbers) for similarity search."""
        if self.groq:
            raise LLMError("the online backend has no embedding model (search uses keywords)")
        resp = self.client.embed(model=self.s.embed_model, input=texts)
        return [list(v) for v in resp.embeddings]

    def _groq_chat(self, messages: list[dict], temperature: float):
        """One call to Groq's OpenAI-compatible API, shaped like an Ollama reply."""
        body = json.dumps({"model": self.s.model, "messages": messages,
                           "temperature": temperature,
                           "response_format": {"type": "json_object"}}).encode()
        req = urllib.request.Request(GROQ_URL, data=body, method="POST", headers={
            "Authorization": f"Bearer {self.s.groq_key}", "Content-Type": "application/json",
            "User-Agent": "ForgeAI/1.0"})
        for wait_once in (True, False):
            try:
                with urllib.request.urlopen(req, timeout=self.s.timeout_s) as r:
                    data = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    raise RuntimeError(f"Groq HTTP {e.code}: {e.read()[:200]!r}") from e
                retry = float(e.headers.get("retry-after") or 0)
                if wait_once and retry <= 30:
                    time.sleep(retry or 5)  # per-minute limit: a short wait is enough
                    continue
                raise RateLimited(
                    "Groq free-tier limit reached (about 8K tokens per minute and 200K per day "
                    f"per model); try again in {retry:.0f} s or tomorrow, or use local models"
                ) from e
        usage = data.get("usage") or {}
        return types.SimpleNamespace(
            message=types.SimpleNamespace(content=data["choices"][0]["message"].get("content")),
            prompt_eval_count=usage.get("prompt_tokens", 0),
            eval_count=usage.get("completion_tokens", 0))

    # ---- bookkeeping ---------------------------------------------------------
    def _record(self, purpose, attempt, t0, resp, *, ok, error=""):
        secs = time.monotonic() - t0
        p_tok = getattr(resp, "prompt_eval_count", 0) or 0
        o_tok = getattr(resp, "eval_count", 0) or 0
        u = self.usage
        u.calls += 1
        u.seconds += secs
        u.prompt_tokens += p_tok
        u.output_tokens += o_tok
        u.by_purpose[purpose] = u.by_purpose.get(purpose, 0) + 1
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": self.s.model,
                    "purpose": purpose, "attempt": attempt, "ok": ok,
                    "seconds": round(secs, 2), "prompt_tokens": p_tok,
                    "output_tokens": o_tok, "error": error,
                }) + "\n")


def _with_template(messages: list[dict], schema: type[BaseModel]) -> list[dict]:
    """Prompt mode: append a fill-in template to the FIRST user message.

    Small models given a raw JSON schema often echo the schema back instead of filling it,
    so we show a plain template like {"grounded": <true or false>, "reason": "<text>"}.
    """
    out = [dict(m) for m in messages]
    for m in out:
        if m["role"] == "user":
            m["content"] += ("\n\nReply with ONLY one JSON object and no other text, "
                             f"filled in like this template:\n{_template(schema)}")
            break
    return out


def _template(schema: type[BaseModel], indent: int = 0) -> str:
    """Render a pydantic model as a readable fill-in JSON template."""
    pad = "  " * (indent + 1)
    lines = []
    for name, f in schema.model_fields.items():
        hint = f.description or ""
        lines.append(f'{pad}"{name}": {_type_hint(f.annotation, indent + 1)}'
                     + (f"  // {hint}" if hint else ""))
    return "{\n" + ",\n".join(lines) + "\n" + "  " * indent + "}"


def _type_hint(ann, indent: int) -> str:
    origin, args = typing.get_origin(ann), typing.get_args(ann)
    if isinstance(ann, type) and issubclass(ann, BaseModel):
        return _template(ann, indent)
    if origin in (list, tuple):
        inner = _type_hint(args[0], indent) if args else "<value>"
        return f"[{inner}, ...]"
    if origin is typing.Literal:
        return "<one of: " + " | ".join(json.dumps(a) for a in args) + ">"
    if origin in (typing.Union, types.UnionType):
        return " or ".join(_type_hint(a, indent) for a in args if a is not type(None)) + " or null"
    return {str: '"<text>"', bool: "<true or false>", int: "<integer>",
            float: "<number>"}.get(ann, "<value>")


def _parse(raw: str, schema: type[T]) -> T:
    """JSON text -> validated object. strict=False accepts raw line breaks inside strings,
    a harmless slip small models make often (seen: 3 retries in a row on the same prompt)."""
    text = _extract_json(raw)
    try:
        data = json.loads(text, strict=False)
    except json.JSONDecodeError:
        # broken JSON: let pydantic raise its ValidationError, whose message the retry
        # loop shows to the model
        return schema.model_validate_json(text)
    return schema.model_validate(_drop_nulls(data, schema))


def _drop_nulls(data, schema: type[BaseModel]):
    """Small models write null for optional fields they do not use (seen with qwen3.5:4b on
    tool_name/tool_input). Remove those keys so the field's default applies instead."""
    if not isinstance(data, dict):
        return data
    out = {}
    for k, v in data.items():
        field = schema.model_fields.get(k)
        if v is None and field is not None and not field.is_required():
            continue
        out[k] = v
    return out


def _extract_json(text: str) -> str:
    """Take the JSON object out of a reply that may have code fences or extra words."""
    start, end = text.find("{"), text.rfind("}")
    return text[start:end + 1] if start != -1 and end > start else text


def _short(text: str, limit: int = 300) -> str:
    return text if len(text) <= limit else text[:limit] + "..."
