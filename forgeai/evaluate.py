"""Run an eval set against an agent and produce a scorecard.

Order matters for speed: ALL questions are answered first (agent model, 4b), then ALL
answers are judged (judge model, 9b), so Ollama swaps models once per round, not per case.
"""

from __future__ import annotations

import time
from pathlib import Path

from .agent import Agent
from .generator import load_definition
from .judge import judge_audit, judge_case
from .llm import LLM, Settings
from .schemas import AgentResult, EvalSet, Scorecard


def answer_all(agent: Agent, evals: EvalSet, say=print) -> list[AgentResult]:
    results = []
    for i, c in enumerate(evals.cases, 1):
        r = agent.ask(c.question)
        results.append(r)
        say(f"  [{i}/{len(evals.cases)}] {c.id} {r.seconds:.0f}s"
            + (" ERROR" if r.error else (" refused" if r.refused else "")))
    return results


def context_for(agent: Agent, r: AgentResult) -> str:
    """Everything the answer may legitimately take numbers from."""
    passages = [agent.index.by_id[s.id].text for s in r.retrieved if s.id in agent.index.by_id]
    tools = [c.output for c in r.tool_calls if not c.output.startswith("ERROR")]
    return "\n".join([r.question, *passages, *tools])


def score(agent: Agent, evals: EvalSet, results: list[AgentResult], judge_llm: LLM, *,
          label: str, audit: bool = True, say=print) -> Scorecard:
    max_words = agent.defn.output_contract.max_answer_words
    scores = []
    for c, r in zip(evals.cases, results):
        scores.append(judge_case(c, r, context_for(agent, r), judge_llm, max_words=max_words))
    say(f"  judged {len(scores)} answers")
    items = judge_audit(evals.cases, judge_llm) if audit else []
    by_type: dict[str, list[int]] = {}
    for s in scores:
        by_type.setdefault(s.type, [0, 0])
        by_type[s.type][0] += s.passed
        by_type[s.type][1] += 1
    answered = [s for s in scores if not s.expect_refusal and not s.error]
    with_facts = [s.fact_ratio for s in scores if s.fact_ratio is not None]
    hits = [s.retrieval_hit for s in scores if s.retrieval_hit is not None]
    n = len(scores)
    return Scorecard(
        agent=agent.defn.name, label=label, agent_model=agent.llm.s.model,
        judge_model=judge_llm.s.model, total=n, passed=sum(s.passed for s in scores),
        pass_rate=round(sum(s.passed for s in scores) / max(n, 1), 3), by_type=by_type,
        refusal_accuracy=round(sum(s.refused == s.expect_refusal for s in scores) / max(n, 1), 3),
        grounded_rate=round(sum(s.grounded for s in answered) / max(len(answered), 1), 3),
        mean_fact_ratio=round(sum(with_facts) / max(len(with_facts), 1), 3),
        retrieval_hit_rate=round(sum(hits) / len(hits), 3) if hits else None,
        judge_audit=items,
        judge_audit_accuracy=round(sum(i.judge_right for i in items) / len(items), 3) if items else None,
        cases=scores)


def evaluate(agent_path: Path, evals: EvalSet, *, label: str, log_path: Path,
             audit: bool = True, say=print) -> tuple[Scorecard, list[AgentResult]]:
    t0 = time.monotonic()
    defn = load_definition(agent_path)
    agent_llm = LLM(Settings(model=defn.model), log_path=log_path)
    agent = Agent.load(agent_path, agent_llm)
    say(f"Answering {len(evals.cases)} questions with {defn.model}...")
    results = answer_all(agent, evals, say=say)
    judge_llm = LLM(Settings(), log_path=log_path)
    say(f"Judging with {judge_llm.s.model}...")
    card = score(agent, evals, results, judge_llm, label=label, audit=audit, say=say)
    card.minutes = round((time.monotonic() - t0) / 60, 1)
    return card, results


def rejudge(agent_path: Path, evals: EvalSet, results: list[AgentResult], *, label: str,
            log_path: Path, audit: bool = True, say=print) -> Scorecard:
    """Re-score saved answers (no agent calls): used after a judge fix, so the comparison
    is the same answers under the old and new judge."""
    t0 = time.monotonic()
    defn = load_definition(agent_path)
    agent = Agent.load(agent_path, LLM(Settings(model=defn.model), log_path=log_path))
    judge_llm = LLM(Settings(), log_path=log_path)
    card = score(agent, evals, results, judge_llm, label=label, audit=audit, say=say)
    card.minutes = round((time.monotonic() - t0) / 60, 1)
    return card


def scorecard_markdown(card: Scorecard) -> str:
    pct = lambda x: "-" if x is None else f"{x * 100:.0f}%"  # noqa: E731
    out = [f"# Scorecard: {card.agent} ({card.label})", "",
           f"Agent model `{card.agent_model}`, judge model `{card.judge_model}`, {card.minutes} min.", "",
           f"**Passed {card.passed}/{card.total} ({pct(card.pass_rate)})**", "",
           "| Measure | Value |", "|---|---|",
           f"| Refusal decisions correct | {pct(card.refusal_accuracy)} |",
           f"| Answers grounded (no invented citations/numbers) | {pct(card.grounded_rate)} |",
           f"| Key facts found (average) | {pct(card.mean_fact_ratio)} |",
           f"| Expected source retrieved | {pct(card.retrieval_hit_rate)} |",
           f"| Judge audit (known right/wrong answers) | "
           + (f"{sum(i.judge_right for i in card.judge_audit)}/{len(card.judge_audit)}"
              if card.judge_audit else "-") + " |", "",
           "| Type | Passed |", "|---|---|"]
    out += [f"| {t} | {p}/{n} |" for t, (p, n) in card.by_type.items()]
    out += ["", "## Every case", "", "| ID | Pass | Refused | Facts | Grounded | Issues |",
            "|---|---|---|---|---|---|"]
    for s in card.cases:
        facts = "-" if s.fact_ratio is None else pct(s.fact_ratio)
        issues = "; ".join(s.issues).replace("|", "/")[:220] or "-"
        out.append(f"| {s.id} | {'PASS' if s.passed else 'FAIL'} | {'yes' if s.refused else 'no'} | "
                   f"{facts} | {'yes' if s.grounded else 'NO'} | {issues} |")
    if card.judge_audit:
        out += ["", "## Judge audit", "",
                "The model judge was given answers we know are right (the case's own facts) or "
                "wrong (another case's facts).", "", "| Case | Known | Judge said | Judge right |",
                "|---|---|---|---|"]
        out += [f"| {i.case_id} | {i.kind} | {'correct' if i.judge_said_correct else 'wrong'} | "
                f"{'yes' if i.judge_right else 'NO'} |" for i in card.judge_audit]
    return "\n".join(out) + "\n"
