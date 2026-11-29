"""Prompt tournament: a second prompt takes the same exam; B must beat A, a tie keeps A."""

import json

import forgeai.tournament as T
from forgeai.generator import load_definition
from forgeai.report import build_report
from forgeai.schemas import PromptParts
from tests.fakes import FakeLLM
from tests.test_optimizer import _fake_evaluate, _run_dir, cs

B_PARTS = PromptParts(role="Answer crew questions.", scope="Cover waves only.",
                      style="Use short direct rules.")


def _setup(tmp_path, monkeypatch, b_flags):
    run, req, evals, _ = _run_dir(tmp_path, [cs("A01", True), cs("T01", False, tools_ok=False)])
    (run / "evals.json").write_text(evals.model_dump_json())
    monkeypatch.setattr(T, "LLM", lambda **kw: FakeLLM({"gen_prompt": B_PARTS}))
    monkeypatch.setattr(T, "evaluate", _fake_evaluate([b_flags]))
    return run, req, evals


def test_b_wins_only_by_passing_more_and_then_becomes_the_agent(tmp_path, monkeypatch):
    run, req, evals = _setup(tmp_path, monkeypatch, [True, True])
    result = T.run_tournament(run, req, evals, say=lambda m: None)
    assert result["winner"] == "B"
    assert load_definition(run / "agent.yaml").system_prompt["style"] == "Use short direct rules."
    round0 = json.loads((run / "rounds" / "round0" / "scorecard.json").read_text())
    assert round0["passed"] == 2 and round0["label"] == "round0"  # the fix loop starts from B
    assert (run / "rounds" / "tournament_a" / "scorecard.json").exists()  # A's test is kept
    # the safety sections are identical: only role / scope / style differ
    a = json.loads((run / "tournament.json").read_text())["candidates"][0]["sections"]
    assert set(a) == {"role", "scope", "style"}


def test_a_tie_keeps_the_original_prompt(tmp_path, monkeypatch):
    run, req, evals = _setup(tmp_path, monkeypatch, [True, False])
    before = (run / "agent.yaml").read_text()
    assert T.run_tournament(run, req, evals, say=lambda m: None)["winner"] == "A"
    assert (run / "agent.yaml").read_text() == before
    assert (run / "rounds" / "tournament_b" / "scorecard.json").exists()
    assert json.loads((run / "rounds" / "round0" / "scorecard.json").read_text())["passed"] == 1


def test_the_report_shows_the_comparison(tmp_path, monkeypatch):
    run, req, evals = _setup(tmp_path, monkeypatch, [True, True])
    T.run_tournament(run, req, evals, say=lambda m: None)
    text = build_report(run)
    assert "## Prompt tournament" in text and "B (direct rules) **(winner)**" in text
    assert "1/2" in text and "2/2" in text
