"""First-run setup: local models or Groq's free online models. No network, no real Ollama."""

import os
import stat

import pytest

import forgeai.firstrun as F
import forgeai.llm as L


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "CONFIG", tmp_path / "config.json")
    saved = {e: os.environ.pop(e, None) for e in ("FORGE_BACKEND", "GROQ_API_KEY")}
    yield tmp_path
    for env, value in saved.items():  # save() writes os.environ: never leak into other tests
        os.environ.pop(env, None)
        if value is not None:
            os.environ[env] = value


def _answers(*xs):
    it = iter(xs)
    return lambda _prompt="": next(it)


def test_local_with_everything_installed_saves_local(monkeypatch):
    monkeypatch.setattr(F, "ollama_status", lambda: ("running", []))
    said = []
    assert F.run_setup(ask=_answers(""), say=said.append) == {"backend": "ollama"}
    assert F.configured() and L.Settings().backend == "ollama"


def test_local_downloads_missing_models_only_after_a_yes(monkeypatch):
    monkeypatch.setattr(F, "ollama_status", lambda: ("running", ["qwen3.5:4b"]))
    pulled = []
    assert F.run_setup(ask=_answers("1", "n"), say=lambda m: None, pull=pulled.append) is None
    assert pulled == [] and not F.CONFIG.exists()
    F.run_setup(ask=_answers("1", "y"), say=lambda m: None,
                pull=lambda m: pulled.append(m) or 0)
    assert pulled == ["qwen3.5:4b"] and F.CONFIG.exists()


def test_without_ollama_it_explains_how_to_install_and_saves_nothing(monkeypatch):
    monkeypatch.setattr(F, "ollama_status", lambda: ("missing", ["qwen3.5:9b"]))
    said = []
    assert F.run_setup(ask=_answers("1"), say=said.append) is None
    assert any("ollama.com/download" in s for s in said) and not F.CONFIG.exists()


def test_online_checks_the_key_then_saves_it_privately(monkeypatch):
    monkeypatch.setattr(F, "ollama_status", lambda: ("missing", []))
    monkeypatch.setattr(L.LLM, "ask", lambda self, *a, **k: None)  # the key works
    said = []
    cfg = F.run_setup(ask=_answers("2"), ask_secret=_answers("gsk_test"), say=said.append)
    assert cfg == {"backend": "groq", "groq_key": "gsk_test"}
    assert stat.S_IMODE(F.CONFIG.stat().st_mode) == 0o600
    assert any("200,000 a day" in s for s in said)  # the limits are explained
    assert not any("gsk_test" in s for s in said)  # the key is never printed
    assert L.Settings().backend == "groq" and L.Settings().groq_key == "gsk_test"


def test_a_bad_key_is_not_saved(monkeypatch):
    monkeypatch.setattr(F, "ollama_status", lambda: ("missing", []))

    def bad(self, *a, **k):
        raise L.LLMError("Groq HTTP 401")

    monkeypatch.setattr(L.LLM, "ask", bad)
    assert F.run_setup(ask=_answers("2"), ask_secret=_answers("wrong"), say=lambda m: None) is None
    assert not F.CONFIG.exists()


def test_real_environment_variables_win_over_the_saved_file():
    F.save({"backend": "groq", "groq_key": "k"})
    os.environ["FORGE_BACKEND"] = "ollama"  # the fixture cleans this up
    F.load()
    assert os.environ["FORGE_BACKEND"] == "ollama"


def test_ctrl_d_or_no_keyboard_cancels_cleanly(monkeypatch):
    monkeypatch.setattr(F, "ollama_status", lambda: ("running", []))

    def eof(_prompt=""):
        raise EOFError

    said = []
    assert F.run_setup(ask=eof, say=said.append) is None
    assert any("cancelled" in s for s in said) and not F.CONFIG.exists()
