import argparse
import json

import pytest

import forgeai.cli as cli
from forgeai.pipeline import _slug, cmd_run


def _args(tmp_path, **kw):
    (tmp_path / "demo").mkdir(exist_ok=True)
    (tmp_path / "demo" / "brief.txt").write_text("I need an assistant.")
    (tmp_path / "demo" / "docs").mkdir(exist_ok=True)
    base = dict(brief=str(tmp_path / "demo" / "brief.txt"), docs=str(tmp_path / "demo" / "docs"),
                out=str(tmp_path / "out"), auto=True, quick=False, fresh=False, max_iterations=3,
                seed=7, fresh_seed=1001, overwrite=False)
    return argparse.Namespace(**{**base, **kw})


def _fake_stages(monkeypatch, fail=None, seen=None):
    seen = seen if seen is not None else []

    def make(name):
        def fn(ns):
            seen.append((name, vars(ns)))
            if name == fail:
                return 1
            return 0
        return fn
    for n in ("intake", "generate", "evalgen", "evaluate", "optimize"):
        monkeypatch.setattr(cli, f"cmd_{n}", make(n))
    return seen


def test_full_run_writes_a_manifest(tmp_path, monkeypatch):
    seen = _fake_stages(monkeypatch)
    assert cmd_run(_args(tmp_path)) == 0
    m = json.loads((tmp_path / "out" / "run_manifest.json").read_text())
    assert [s["stage"] for s in m["stages"]] == ["intake", "generate", "evalgen", "evaluate_round0",
                                                  "optimize_and_report"]
    assert all(s["ok"] for s in m["stages"]) and m["settings"]["max_iterations"] == 3
    assert {"commit", "uncommitted_changes"} <= set(m["code"])
    assert seen[3][1]["no_audit"] is False  # full run keeps the judge audit


def test_quick_mode_settings(tmp_path, monkeypatch):
    seen = _fake_stages(monkeypatch)
    cmd_run(_args(tmp_path, quick=True))
    stage = dict((n, v) for n, v in seen)
    assert stage["evalgen"]["quick"] and stage["evaluate"]["no_audit"]
    assert stage["optimize"]["max_iterations"] == 1


def test_failed_critical_stage_stops_and_is_recorded(tmp_path, monkeypatch):
    seen = _fake_stages(monkeypatch, fail="generate")
    assert cmd_run(_args(tmp_path)) == 1
    assert [n for n, _ in seen] == ["intake", "generate"]  # nothing after a broken agent
    m = json.loads((tmp_path / "out" / "run_manifest.json").read_text())
    assert m["stages"][-1]["note"] == "linter found errors in the generated agent"


def test_noncritical_failure_is_recorded_but_run_continues(tmp_path, monkeypatch):
    seen = _fake_stages(monkeypatch, fail="evalgen")
    assert cmd_run(_args(tmp_path)) == 1
    assert [n for n, _ in seen][-1] == "optimize"


def test_existing_run_is_not_overwritten_by_accident(tmp_path, monkeypatch):
    _fake_stages(monkeypatch)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "report.md").write_text("old")
    with pytest.raises(ValueError, match="already has a run"):
        cmd_run(_args(tmp_path))
    cmd_run(_args(tmp_path, overwrite=True))
    assert any(p.name.startswith("out.prev-") for p in tmp_path.iterdir())


def test_iterations_above_pdf_maximum_are_refused(tmp_path, monkeypatch):
    _fake_stages(monkeypatch)
    with pytest.raises(ValueError, match="maximum is 3"):
        cmd_run(_args(tmp_path, max_iterations=5))


def test_run_name_from_brief_location(tmp_path):
    from pathlib import Path
    assert _slug(Path("demos/Port Call/brief.txt")) == "port-call"
    assert _slug(Path("hr_policy.txt")) == "hr-policy"
