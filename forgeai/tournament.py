"""Prompt tournament (PDF stretch goal): the generator proposes a second system prompt, the
exam picks the winner, and the report shows the comparison.

- Candidate A: the prompt as generated (already tested as round 0).
- Candidate B: role, scope and style written again with a different approach (direct, short
  imperative rules). Everything else is identical (safety sections, tools, retrieval, model),
  so the exam compares the prompts and nothing else.
- B takes the same exam (one extra test round, ~15-17 min on an M4 laptop). B wins only if it
  passes MORE cases; a tie keeps A (fewer changes, and one or two cases are within noise).
- If B wins, it becomes agent.yaml and its test becomes round 0 (the fix loop starts from it);
  A's round 0 is kept as rounds/tournament_a. Results: tournament.json / tournament.md + report.
"""

from __future__ import annotations

import json
from pathlib import Path

from .evaluate import evaluate
from .generator import load_definition, prompt_sections, save_definition, write_parts, _max_words
from .llm import LLM
from .schemas import EvalSet, Requirements, Scorecard

APPROACH_B = ("Write it as direct, short imperative rules (one idea per sentence), with the "
              "most important instruction first. Do not copy the wording of a typical assistant "
              "prompt.")
FILE = "tournament.json"
COMPARE = ("passed", "refusal_accuracy", "grounded_rate", "mean_fact_ratio", "retrieval_hit_rate")


def _card(d: Path) -> Scorecard:
    return Scorecard.model_validate_json((d / "scorecard.json").read_text(encoding="utf-8"))


def run_tournament(run: Path, req: Requirements, evals: EvalSet, say=print) -> dict:
    from .optimizer import _save_round_definition, _write_round

    rounds = run / "rounds"
    a_def = load_definition(run / "agent.yaml")
    a_card = _card(rounds / "round0")
    llm = LLM(log_path=run / "llm_calls.jsonl")
    say("Tournament: writing a second version of the prompt (candidate B)...")
    parts = write_parts(req, llm, APPROACH_B)
    sections = prompt_sections(req, a_def.tools, parts, _max_words(req.tone))
    b_def = a_def.model_copy(update={"system_prompt": sections,
                                     "changelog": a_def.changelog + ["tournament: candidate B won"]})
    out = rounds / "tournament_b"
    path = _save_round_definition(b_def, run, out)
    say(f"Tournament: candidate B takes the same exam ({len(evals.cases)} questions)...")
    b_card, results = evaluate(path, evals, label="tournament_b", log_path=out / "llm_calls.jsonl",
                               audit=False, say=lambda m: None)
    _write_round(out, b_card, results)

    b_wins = b_card.passed > a_card.passed
    result = {
        "rule": "B must pass more cases than A; a tie keeps A",
        "approach_b": APPROACH_B,
        "candidates": [
            {"name": "A (as generated)", "round": "tournament_a" if b_wins else "round0",
             **{k: getattr(a_card, k) for k in COMPARE}, "total": a_card.total,
             "sections": {k: a_def.system_prompt.get(k, "") for k in ("role", "scope", "style")}},
            {"name": "B (direct rules)", "round": "round0" if b_wins else "tournament_b",
             **{k: getattr(b_card, k) for k in COMPARE}, "total": b_card.total,
             "sections": {k: sections[k] for k in ("role", "scope", "style")}}],
        "winner": "B" if b_wins else "A"}
    if b_wins:  # B becomes the agent; its test becomes round 0 (keep A's judge audit)
        b_card = b_card.model_copy(update={"label": "round0", "judge_audit": a_card.judge_audit,
                                           "judge_audit_accuracy": a_card.judge_audit_accuracy})
        (out / "scorecard.json").write_text(b_card.model_dump_json(indent=2), encoding="utf-8")
        (rounds / "round0").rename(rounds / "tournament_a")
        out.rename(rounds / "round0")
        save_definition(b_def, run / "agent.yaml")
    (run / FILE).write_text(json.dumps(result, indent=2), encoding="utf-8")
    (run / "tournament.md").write_text("# Prompt tournament\n\n" + "\n".join(markdown(result))
                                       + "\n", encoding="utf-8")
    say(f"Tournament: A {a_card.passed}/{a_card.total}, B {b_card.passed}/{b_card.total}; "
        f"winner {result['winner']}.")
    return result


def _pct(x) -> str:
    return "-" if x is None else f"{x * 100:.0f}%"


def markdown(t: dict) -> list[str]:
    """The report's tournament section."""
    out = ["| Candidate | Passed | Refusals right | Grounded | Key facts | Right passage found |",
           "|---|---|---|---|---|---|"]
    for c in t["candidates"]:
        win = " **(winner)**" if c["name"].startswith(t["winner"]) else ""
        out.append(f"| {c['name']}{win} | {c['passed']}/{c['total']} | {_pct(c['refusal_accuracy'])} | "
                   f"{_pct(c['grounded_rate'])} | {_pct(c['mean_fact_ratio'])} | "
                   f"{_pct(c['retrieval_hit_rate'])} |")
    out += ["", f"Rule: {t['rule']}. Only role, scope and style differ; the safety sections, "
            "tools and search settings are the same.", ""]
    for c in t["candidates"]:
        out += [f"**{c['name']}**", "```"] + [f"{k}: {v}" for k, v in c["sections"].items()] + ["```", ""]
    return out
