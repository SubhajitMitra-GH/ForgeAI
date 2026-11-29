"""Online backend (Groq free tier, open models): settings, calls, limits, keyword-only search.
No network: urlopen is replaced by a fake."""

import io
import json
import urllib.error

import pytest
from pydantic import BaseModel

import forgeai.llm as L
from forgeai.docs import Corpus
from forgeai.retrieval import Index


class Answer(BaseModel):
    answer: str


def _groq(**kw):
    return L.Settings(**{"backend": "groq", "groq_key": "test-key", "model": "",
                         "agent_model": "", **kw})


def test_groq_settings_use_open_models_and_map_local_bot_models():
    s = _groq()
    assert (s.model, s.agent_model) == (L.GROQ_DEFAULTS["model"], L.GROQ_DEFAULTS["agent_model"])
    assert s.model != s.agent_model  # the judge never grades its own model
    assert _groq(model="qwen3.5:4b").model == L.GROQ_DEFAULTS["agent_model"]  # a local bot
    assert _groq(model="qwen3.5:9b").model == L.GROQ_DEFAULTS["model"]
    local = L.Settings(backend="ollama", model="", agent_model="")
    assert (local.model, local.agent_model) == ("qwen3.5:9b", "qwen3.5:4b")
    with pytest.raises(ValueError):
        L.Settings(backend="cloud")
    assert "test-key" not in repr(s)  # the key never shows up in logs or errors


def test_groq_needs_a_key():
    with pytest.raises(L.LLMError, match="GROQ_API_KEY"):
        L.LLM(L.Settings(backend="groq", groq_key="")).check_ready()
    L.LLM(_groq()).check_ready()  # a key is enough; no Ollama needed


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _reply(content, p=100, c=10):
    return _Resp(json.dumps({"choices": [{"message": {"content": content}}],
                             "usage": {"prompt_tokens": p, "completion_tokens": c}}).encode())


def test_groq_call_is_validated_and_logged(monkeypatch, tmp_path):
    sent = []

    def fake(req, timeout):
        sent.append(json.loads(req.data))
        assert req.get_header("Authorization") == "Bearer test-key"
        return _reply('{"answer": "8 days"}')

    monkeypatch.setattr(L.urllib.request, "urlopen", fake)
    llm = L.LLM(_groq(), log_path=tmp_path / "calls.jsonl")
    assert llm.ask("q", Answer).answer == "8 days"
    assert sent[0]["response_format"] == {"type": "json_object"}
    assert sent[0]["model"] == L.GROQ_DEFAULTS["model"]
    assert "template" in sent[0]["messages"][-1]["content"]  # our fill-in template is used
    assert llm.usage.prompt_tokens == 100 and "test-key" not in (tmp_path / "calls.jsonl").read_text()


def _limit(retry):
    return urllib.error.HTTPError(L.GROQ_URL, 429, "Too Many Requests",
                                  {"retry-after": str(retry)}, io.BytesIO(b""))


def test_a_short_rate_limit_waits_once_a_long_one_says_so(monkeypatch):
    monkeypatch.setattr(L.time, "sleep", lambda s: None)
    calls = iter([_limit(2), _reply('{"answer": "ok"}')])

    def fake(req, timeout):
        x = next(calls)
        if isinstance(x, Exception):
            raise x
        return x

    monkeypatch.setattr(L.urllib.request, "urlopen", fake)
    assert L.LLM(_groq()).ask("q", Answer).answer == "ok"

    def always_limited(req, timeout):
        raise _limit(3600)

    monkeypatch.setattr(L.urllib.request, "urlopen", always_limited)
    with pytest.raises(L.LLMError, match="free-tier limit"):
        L.LLM(_groq()).ask("q", Answer)


def test_search_without_embeddings_uses_keywords_only(tmp_path):
    from forgeai.docs import Document
    from forgeai.schemas import DocInfo
    docs = [Document(info=DocInfo(name="policy.txt", kind="text"), pages=[
        "Annual leave is 24 days. Carry-over of up to 8 days expires on 31 March.",
        "Sick leave needs a doctor's note after 3 days."])]
    llm = L.LLM(_groq())
    idx = Index.build(Corpus(folder=tmp_path, documents=docs, skipped=[]), llm, cache_dir=tmp_path, chunk_words=60)
    hits = idx.search("carry-over expires", llm, k=1)
    assert "Carry-over" in hits[0].chunk.text
