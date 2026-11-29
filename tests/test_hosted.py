"""Hosted website: private bots per visitor, visitors' own keys, no server files or internal
links. No network, no real model."""

import os
import socket
import threading
from pathlib import Path

import pytest

import forgeai.bots as B
import forgeai.llm as L

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).resolve().parents[1] / "forgeai" / "web.py")


@pytest.fixture(autouse=True)
def reset():
    yield
    B.use_visitor_dir(None)
    L.use_visitor_key("")


def _bot(base: Path, name: str) -> None:
    d = base / name
    (d / "docs").mkdir(parents=True)
    (d / "agent.yaml").write_text(f"name: {name}\ndocuments: docs\ntools: []\n")


def test_each_visitor_sees_and_deletes_only_their_own_bots(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "DEMOS_DIR", tmp_path / "runs")
    _bot(tmp_path / "web" / "aaaa", "mine")
    _bot(tmp_path / "web" / "bbbb", "theirs")
    B.use_visitor_dir(tmp_path / "web" / "aaaa")
    assert [b.name for b in B.list_bots()] == ["mine"]
    theirs = B._read(tmp_path / "web" / "bbbb" / "theirs", "mine")
    with pytest.raises(ValueError):
        B.delete(theirs)
    assert (tmp_path / "web" / "bbbb" / "theirs").exists()


def test_hosted_refuses_server_paths(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("server file")
    B.use_visitor_dir(tmp_path / "web" / "aaaa")
    skipped = []
    assert B.collect([str(secret), str(tmp_path)], tmp_path / "out", say=skipped.append) == []
    assert len(skipped) == 2 and all("only links" in s for s in skipped)


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1"])
def test_links_to_internal_addresses_are_refused(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", (ip, 80))])
    with pytest.raises(ValueError, match="private or local"):
        B.check_public_url("http://looks-public.example/file.pdf")


def test_public_links_pass_and_odd_schemes_fail(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", ("93.184.216.34", 443))])
    B.check_public_url("https://example.org/a.pdf")
    with pytest.raises(ValueError):
        B.check_public_url("file:///etc/passwd")


def test_a_visitor_key_is_used_only_in_that_visitors_thread(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "owner")
    seen = {}

    def visitor(name, key):
        L.use_visitor_key(key)
        seen[name] = L.Settings(backend="groq").groq_key

    threads = [threading.Thread(target=visitor, args=(n, k)) for n, k in (("a", "ka"), ("b", "kb"))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert seen == {"a": "ka", "b": "kb"}
    assert L.Settings(backend="groq").groq_key == "owner"  # this thread set no visitor key


@pytest.fixture
def hosted_app(tmp_path, monkeypatch):
    monkeypatch.setenv("FORGE_HOSTED", "1")
    monkeypatch.setenv("FORGE_BACKEND", "groq")
    monkeypatch.setenv("FORGE_VISITORS_DIR", str(tmp_path / "web"))
    monkeypatch.setattr(B, "DEMOS_DIR", tmp_path / "runs")
    _bot(tmp_path / "runs", "port-call")
    return st_testing.AppTest.from_file(APP, default_timeout=30)


def test_hosted_site_asks_for_a_key_and_gives_each_visitor_a_private_link(hosted_app):
    hosted_app.run()
    assert not hosted_app.exception
    assert hosted_app.text_input(key="key-input").label == "Your free Groq key"
    vid = hosted_app.query_params["u"]
    vid = vid[0] if isinstance(vid, list) else vid
    assert len(vid) == 16 and hosted_app.session_state["vid"] == vid
    sidebar = " ".join(c.value for c in hosted_app.sidebar.caption)
    assert "token limits" in sidebar and "Install ForgeAI" in sidebar
    assert any("install.sh" in c.value for c in hosted_app.sidebar.code)


def test_a_bad_key_is_rejected_and_not_kept(hosted_app, monkeypatch):
    def bad(self, *a, **k):
        raise L.LLMError("Groq HTTP 401")

    monkeypatch.setattr(L.LLM, "ask", bad)
    hosted_app.run()
    hosted_app.text_input(key="key-input").input("wrong").run()
    assert not hosted_app.exception
    assert "groq_key" not in hosted_app.session_state
    assert any("did not work" in e.value for e in hosted_app.sidebar.error)
