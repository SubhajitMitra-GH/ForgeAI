"""Pieces behind the web UI: uploads, background tests, the two-step interview."""

import json
import os
import subprocess

import pytest

import forgeai.bots as B
import forgeai.jobs as J


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "BOTS_DIR", tmp_path / "bots")
    monkeypatch.setattr(B, "DEMOS_DIR", tmp_path / "runs")
    return tmp_path


def _bot(base, name):
    d = base / name
    (d / "docs").mkdir(parents=True)
    (d / "agent.yaml").write_text(f"name: {name}\ndocuments: docs\nsystem_prompt:\n  scope: s\n"
                                  "tools: []\n")
    return d


def test_uploads_get_safe_names_and_follow_the_type_and_size_rules(dirs, monkeypatch):
    out = dirs / "docs"
    assert B.save_upload("../../etc/Leave Policy.pdf", b"%PDF", out) == "Leave_Policy.pdf"
    assert B.save_upload("Leave Policy.pdf", b"%PDF", out) == "Leave_Policy-2.pdf"
    assert B.save_upload(".hidden.txt", b"x", out) == "hidden.txt"
    with pytest.raises(ValueError, match="not a supported"):
        B.save_upload("run.sh", b"x", out)
    monkeypatch.setattr(B, "MAX_FILE_MB", 1 / 1024)
    with pytest.raises(ValueError, match="larger than"):
        B.save_upload("big.txt", b"0" * 2048, out)
    assert sorted(p.name for p in out.iterdir()) == ["Leave_Policy-2.pdf", "Leave_Policy.pdf",
                                                     "hidden.txt"]


def test_clear_test_results_keeps_the_bot(dirs):
    d = _bot(dirs / "bots", "hr")
    (d / "rounds" / "round0").mkdir(parents=True)
    for f in ("report.md", "evals.json", "iterations.md"):
        (d / f).write_text("x")
    B.clear_test_results(d)
    assert sorted(p.name for p in d.iterdir()) == ["agent.yaml", "docs"]


def test_a_stale_test_state_is_cleaned_up(dirs):
    d = _bot(dirs / "bots", "hr")
    p = subprocess.Popen(["true"])
    p.wait()  # a finished process: its id is no longer a running test
    (d / J.STATE).write_text(json.dumps({"pid": p.pid, "started": 0}))
    assert J.running(B.find("hr")) is None and not (d / J.STATE).exists()
    assert J.any_running() is None


def test_only_one_test_at_a_time_and_never_on_a_demo(dirs, monkeypatch):
    _bot(dirs / "bots", "a")
    _bot(dirs / "bots", "b")
    _bot(dirs / "runs", "demo")
    started = []

    class FakePopen:
        def __init__(self, cmd, **kw):
            started.append(cmd)
            self.pid = os.getpid()  # alive for the rest of the test

        def poll(self):
            return None

    monkeypatch.setattr(J.subprocess, "Popen", FakePopen)
    with pytest.raises(ValueError, match="demo"):
        J.start(B.find("demo"))
    J.start(B.find("a"))
    assert started[0][-3:] == ["test", "a", "--yes"] and J.running(B.find("a"))
    with pytest.raises(ValueError, match="one test at a time"):
        J.start(B.find("b"))
    J._children.clear()
