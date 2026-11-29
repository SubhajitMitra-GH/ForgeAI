"""Optimizer loop (PDF requirement 6): evaluate -> classify failures -> ONE targeted fix ->
re-run. At most 3 iterations; every change logged with before/after scores.

Fixes (never a full regeneration):
- retrieval_miss: one search setting changes (more passages per question, then smaller chunks);
- hallucination / wrong_refusal / prompt_defect: the 9b writes ONE general rule, appended to
  the ONE responsible prompt section, from the failing examples.
Guards (owner decisions): a rule that names specific items from the failing questions
(places, names, numbers) is rejected as overfitting to the exam; the definition must still
pass the linter; the change is kept only if the pass count does not drop. Regressions
(cases that passed before and fail after) are listed even when the change is kept.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .budget import Budget, round_cost
from .critic import Diagnosis, diagnose, pick_target
from .evaluate import evaluate
from .generator import load_definition, save_definition
from .lint import lint
from .llm import LLM, LLMError
from .schemas import (AgentDefinition, Change, EvalSet, Requirements, RuleFix, Scorecard)

MAX_ITERATIONS = 3
LESSONS_HEADER = "Lessons from testing:"

RULE_SYSTEM = """You improve one section of a question-answering assistant's instructions. \
You get the section and a few questions it failed. Write ONE general rule (1-2 sentences) \
that would prevent this kind of failure on ANY future question. Do not mention any specific \
name, place, number or question from the examples; describe the behaviour instead."""


# ---------------------------------------------------------------- overfitting guard


def specific_terms(examples: list[str], allowed_text: str) -> set[str]:
    """Names and numbers from the failing examples that the agent's prompt does not already
    use. A rule containing them is fitted to the exam, not a general fix."""
    allowed = allowed_text.lower()
    terms = set()
    for text in examples:
        for w in re.findall(r"\b[A-Z][A-Za-z]{2,}(?:\s+[A-Z][A-Za-z]{2,})*\b|\b\d+(?:\.\d+)?\b", text):
            if w.lower() not in allowed:
                terms.add(w)
    return terms


def _lessons(section: str) -> list[str]:
    if LESSONS_HEADER not in section:
        return []
    return [l[2:] for l in section.split(LESSONS_HEADER, 1)[1].splitlines() if l.startswith("- ")]


def is_repeat(rule: str, old: str) -> bool:
    """Seen on MARPOL: three reworded copies of one rule each scored 0.39-0.50 on plain
    overlap and slipped past a 0.5 cut-off. A rule counts as a repeat when most of the shorter
    rule's words are in the other one, or both open with the same six words."""
    wa, wb = set(re.findall(r"[a-z]{4,}", rule.lower())), set(re.findall(r"[a-z]{4,}", old.lower()))
    contained = len(wa & wb) / max(min(len(wa), len(wb)), 1)
    opening = lambda t: re.findall(r"[a-z]+", t.lower())[:6]  # noqa: E731
    return contained >= 0.55 or opening(rule) == opening(old)


def overfits(rule: str, terms: set[str]) -> list[str]:
    low = rule.lower()
    return sorted(t for t in terms if re.search(rf"\b{re.escape(t.lower())}\b", low))


# ---------------------------------------------------------------- one fix


def retrieval_fix(defn: AgentDefinition) -> tuple[AgentDefinition, str, str] | None:
    r = defn.retrieval
    before = f"top_k={r.top_k}, chunk_words={r.chunk_words}, overlap={r.overlap}"
    if r.top_k < 8:
        new = r.model_copy(update={"top_k": r.top_k + 2})
    elif r.chunk_words > 100:
        cw = max(100, r.chunk_words - 60)
        new = r.model_copy(update={"chunk_words": cw, "overlap": min(r.overlap, cw // 4)})
    else:
        return None
    after = f"top_k={new.top_k}, chunk_words={new.chunk_words}, overlap={new.overlap}"
    return defn.model_copy(update={"retrieval": new}), before, after


def rule_fix(defn: AgentDefinition, section: str, addressed: list[Diagnosis], card: Scorecard,
             llm: LLM) -> tuple[AgentDefinition | None, str, str, str]:
    """Returns (new definition or None, before, after, note)."""
    by_id = {s.id: s for s in card.cases}
    examples, ex_text = [], []
    for d in addressed[:3]:
        s = by_id[d.case_id]
        examples.append(f"Question: {s.question}\nAssistant's answer: {s.answer[:400]}\n"
                        f"What went wrong: {d.reason}; {'; '.join(s.issues)[:300]}")
        ex_text += [s.question, s.answer]
    current = defn.system_prompt.get(section, "")
    allowed = "\n".join(defn.system_prompt.values())
    terms = specific_terms(ex_text, allowed)
    prompt = (f"Section '{section}' currently says:\n\"\"\"\n{current or '(empty)'}\n\"\"\"\n\n"
              f"Failures:\n\n" + "\n\n".join(examples))
    feedback = ""
    for attempt in range(2):
        try:
            fix = llm.ask(prompt + feedback, RuleFix, system=RULE_SYSTEM, purpose="optimizer_rule")
        except LLMError as e:
            return None, current, current, f"rule writing failed: {e}"
        rule = " ".join(fix.rule.split())
        bad = overfits(rule, terms)
        # seen on port-call: iteration 2 re-wrote iteration 1's lesson almost word for word
        repeat = next((old for old in _lessons(current) if is_repeat(rule, old)), None)
        if repeat:
            feedback = (f"\n\nYour rule repeats an existing lesson ('{repeat[:120]}'), which did "
                        "not fix these failures. Suggest a DIFFERENT behaviour.")
            if attempt == 1:
                return None, current, current, "rejected: the new rule only repeated an existing lesson"
            continue
        if not bad and len(rule.split()) >= 5:
            if LESSONS_HEADER in current:
                after = current + f"\n- {rule}"
            else:
                after = (current + "\n\n" if current else "") + f"{LESSONS_HEADER}\n- {rule}"
            prompt_sections = dict(defn.system_prompt)
            prompt_sections[section] = after
            return defn.model_copy(update={"system_prompt": prompt_sections}), current, after, ""
        feedback = (f"\n\nYour rule '{rule}' names specific items from the examples ({bad}). "
                    "That only fits these test questions. Write a GENERAL rule instead.")
    return None, current, current, f"rejected: rule kept naming exam items {bad} (overfitting)"


# ---------------------------------------------------------------- the loop


def _save_round_definition(defn: AgentDefinition, run: Path, round_dir: Path) -> Path:
    """Each round keeps its own loadable agent.yaml (document path relative to that folder)."""
    docs_abs = (run / load_definition(run / "agent.yaml").documents).resolve()
    copy = defn.model_copy(update={"documents": os.path.relpath(docs_abs, round_dir.resolve())})
    round_dir.mkdir(parents=True, exist_ok=True)
    path = round_dir / "agent.yaml"
    save_definition(copy, path)
    return path


def _write_round(out: Path, card: Scorecard, results) -> None:
    from .evaluate import scorecard_markdown
    (out / "answers.json").write_text(
        "[\n" + ",\n".join(r.model_dump_json(indent=1) for r in results) + "\n]", encoding="utf-8")
    (out / "scorecard.json").write_text(card.model_dump_json(indent=2), encoding="utf-8")
    (out / "scorecard.md").write_text(scorecard_markdown(card), encoding="utf-8")


def run_loop(run: Path, req: Requirements, evals: EvalSet, *, max_iterations: int = MAX_ITERATIONS,
             say=print) -> list[Change]:
    base = run / "rounds" / "round0"
    best = Scorecard.model_validate_json((base / "scorecard.json").read_text(encoding="utf-8"))
    defn = load_definition(run / "agent.yaml")
    judge_llm = LLM(log_path=run / "rounds" / "optimizer_calls.jsonl")
    changes: list[Change] = []
    tried: set[tuple[str, str]] = set()  # fixes that were reverted or blocked: do not repeat
    budget = Budget.load(run)  # None: no budget (a stage run on its own, or an older run)
    last_round, no_gain = base, 0

    for i in range(1, max_iterations + 1):
        all_diags = diagnose(best.cases)
        if not all_diags:
            say(f"Iteration {i}: every case passes; stopping (no fix needed).")
            break
        diags = [d for d in all_diags if (d.category, d.target) not in tried]
        if not diags:
            say(f"Iteration {i}: every remaining failure was already tried without success; stopping.")
            break
        if budget:
            need_t, need_m = round_cost(last_round)
            reason = budget.check(run, need_t, need_m, f"Fix round {i}")
            if reason:
                budget.stopped = reason
                say(f"Iteration {i}: {reason}; stopping.")
                break
        category, target, addressed = pick_target(diags)
        tried.add((category, target))
        say(f"Iteration {i}: {len(diags)} failures; fixing {category} -> {target} "
            f"({[d.case_id for d in addressed]})")
        if target == "retrieval":
            res = retrieval_fix(defn)
            if res is None:
                say("  no retrieval setting left to change; stopping.")
                break
            candidate, before, after = res
            note = ""
        else:
            candidate, before, after, note = rule_fix(defn, target, addressed, best, judge_llm)
            if candidate is None:
                changes.append(Change(iteration=i, category=category, target=target, before=before,
                                      after=after, reason=addressed[0].reason, total=best.total,
                                      addressed=[d.case_id for d in addressed],
                                      score_before=best.passed, note=note))
                say(f"  {note}; trying the next failure type.")
                continue
        errors = [x for x in lint(candidate, req, run) if x.level == "ERROR"]
        change = Change(iteration=i, category=category, target=target, before=before, after=after,
                        reason="; ".join(dict.fromkeys(d.reason for d in addressed)),
                        addressed=[d.case_id for d in addressed], score_before=best.passed,
                        total=best.total, note=note)
        if errors:
            change.note = "reverted before testing: linter errors " + "; ".join(map(str, errors))
            changes.append(change)
            say(f"  {change.note}")
            continue
        candidate = candidate.model_copy(update={
            "version": defn.version + 1,
            "changelog": defn.changelog + [f"v{defn.version + 1}: {category} -> {target}: {after[-160:]}"]})
        out = run / "rounds" / f"round{i}"
        path = _save_round_definition(candidate, run, out)
        card, results = evaluate(path, evals, label=f"round{i}", log_path=out / "llm_calls.jsonl",
                                 audit=False, say=lambda m: None)
        _write_round(out, card, results)
        last_round = out
        before_pass = {s.id for s in best.cases if s.passed}
        after_pass = {s.id for s in card.cases if s.passed}
        change.score_after = card.passed
        change.fixed = [d for d in change.addressed if d in after_pass]
        change.regressions = sorted(before_pass - after_pass)
        change.kept = card.passed >= best.passed
        best_before = best.passed
        changes.append(change)
        say(f"  score {best.passed}/{best.total} -> {card.passed}/{card.total}; fixed {change.fixed}; "
            f"regressions {change.regressions}; {'KEPT' if change.kept else 'REVERTED'}")
        if change.kept:
            defn, best = candidate, card
            save_definition(defn, run / "agent.yaml")
            if card.passed > best_before:
                # it helped, so this failure type may be worked on again next round. A change
                # that only held the score is kept but not retried (MARPOL: three rounds of
                # near-identical style rules, none of which fixed anything).
                tried.discard((category, target))
        # early stopping: a fix round costs a full test round; stop when they stop paying
        no_gain = 0 if card.passed > best_before else no_gain + 1
        if budget and budget.patience and no_gain >= budget.patience and i < max_iterations:
            budget.stopped = (f"{no_gain} fix rounds in a row gained no passed case, so the "
                              "next one was not run")
            say(f"  {budget.stopped}; stopping.")
            break

    if budget:
        budget.save(run)
    (run / "iterations.json").write_text(
        json.dumps([c.model_dump() for c in changes], indent=2), encoding="utf-8")
    (run / "iterations.md").write_text(
        iterations_markdown(changes, best, budget.stopped if budget else ""), encoding="utf-8")
    return changes


def iterations_markdown(changes: list[Change], final: Scorecard, stopped: str = "") -> str:
    out = ["# Iteration log", ""]
    if not changes:
        out += ["No changes were made: every case passed in round 0, so the loop stopped "
                "immediately. This can also mean the exam is too easy for this agent; see the "
                "fresh-exam check in report.md.", ""]
    for c in changes:
        result = "-" if c.score_after is None else f"{c.score_after}/{c.total}"
        out += [f"## Iteration {c.iteration}: {c.category} -> {c.target} "
                f"({'KEPT' if c.kept else 'NOT KEPT'})", "",
                f"- **Why:** {c.reason}",
                f"- **Failures addressed:** {', '.join(c.addressed)}",
                f"- **Score before / after:** {c.score_before}/{c.total} -> {result}",
                f"- **Fixed:** {', '.join(c.fixed) or 'none'}",
                f"- **Regressions (passed before, fail now):** {', '.join(c.regressions) or 'none'}"]
        if c.note:
            out.append(f"- **Note:** {c.note}")
        out += ["", "**Before:**", "```", c.before, "```", "**After:**", "```", c.after, "```", ""]
    if stopped:
        out.append(f"Stopped early (budget): {stopped}.")
    out.append(f"Final: {final.passed}/{final.total} ({final.label}).")
    return "\n".join(out) + "\n"
