"""Budget enforcement: token/time budget per run, early stop when fix rounds stop paying."""

import json
import time

import forgeai.optimizer as opt
from forgeai.budget import Budget, markdown, round_cost, tokens_used
from forgeai.optimizer import run_loop
from forgeai.schemas import RuleFix
from tests.fakes import FakeLLM
from tests.test_optimizer import _fake_evaluate, _run_dir, cs


def _log(path, *tokens):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps({"purpose": "x", "seconds": 60, "prompt_tokens": t,
                                        "output_tokens": 0}) + "\n" for t in tokens))


def _rule():
    return lambda **kw: FakeLLM({"optimizer_rule": RuleFix(
        rule="Check the attached tools before saying a value is missing.")})


def test_tokens_are_counted_from_the_run_logs_but_not_chat_or_prompt_copies(tmp_path):
    _log(tmp_path / "llm_calls.jsonl", 100, 50)
    _log(tmp_path / "rounds" / "round0" / "llm_calls.jsonl", 1000)
    _log(tmp_path / "chat_calls.jsonl", 9999)
    _log(tmp_path / "evalgen_prompts.jsonl", 9999)
    assert tokens_used(tmp_path) == 1150
    assert round_cost(tmp_path / "rounds" / "round0") == (1000, 1.0)


def test_check_names_the_budget_that_would_be_broken(tmp_path):
    _log(tmp_path / "llm_calls.jsonl", 900)
    b = Budget(max_tokens=1000, max_minutes=10, started=time.time() - 9 * 60)
    assert "token budget" in b.check(tmp_path, 200, 0, "Fix round 1")
    assert "time budget" in b.check(tmp_path, 50, 5, "Fix round 1")
    assert b.check(tmp_path, 50, 0.5, "Fix round 1") == ""
    assert Budget(max_tokens=None, max_minutes=None).check(tmp_path, 10**9, 10**6, "x") == ""


def test_the_loop_skips_a_fix_round_that_would_break_the_token_budget(tmp_path, monkeypatch):
    run, req, evals, _ = _run_dir(tmp_path, [cs("A01", True), cs("T01", False, tools_ok=False)])
    _log(run / "rounds" / "round0" / "llm_calls.jsonl", 1000)  # one test round costs 1000
    Budget(max_tokens=1500).save(run)
    monkeypatch.setattr(opt, "evaluate", _fake_evaluate([[True, True]]))
    monkeypatch.setattr(opt, "LLM", _rule())
    assert run_loop(run, req, evals) == []
    saved = Budget.load(run)
    assert "token budget" in saved.stopped and saved.spent_tokens == 1000
    assert "Stopped early (budget)" in (run / "iterations.md").read_text()


def _two_failure_types(tmp_path):
    # a tools failure and a refusal failure: without early stopping the loop tries both
    return _run_dir(tmp_path, [cs("A01", True), cs("T01", False, tools_ok=False),
                               cs("R01", False, expect_refusal=True)])


def test_early_stop_when_fix_rounds_stop_paying(tmp_path, monkeypatch):
    run, req, evals, _ = _two_failure_types(tmp_path)
    Budget(max_tokens=None, max_minutes=None, patience=1).save(run)
    monkeypatch.setattr(opt, "evaluate", _fake_evaluate([[False, False, False]] * 3))
    monkeypatch.setattr(opt, "LLM", _rule())
    changes = run_loop(run, req, evals)
    assert len(changes) == 1 and not changes[0].kept
    assert "gained no passed case" in Budget.load(run).stopped


def test_without_a_budget_file_the_loop_behaves_as_before(tmp_path, monkeypatch):
    run, req, evals, _ = _two_failure_types(tmp_path)
    monkeypatch.setattr(opt, "evaluate", _fake_evaluate([[False, False, False]] * 3))
    monkeypatch.setattr(opt, "LLM", _rule())
    assert len(run_loop(run, req, evals)) == 2  # tools, then refusals
    assert Budget.load(run) is None


def test_the_report_section_shows_limits_use_and_why_it_stopped():
    b = Budget(max_tokens=800_000, max_minutes=150, patience=2, spent_tokens=412_345,
               spent_minutes=70, stopped="2 fix rounds in a row gained no passed case",
               skipped=["Fresh exam skipped: token budget"])
    text = "\n".join(markdown(b))
    assert "800,000" in text and "412,345" in text and "70 min" in text
    assert "gained no passed case" in text and "Fresh exam skipped" in text
