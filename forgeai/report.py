"""Honest report (PDF requirement 7): the agent definition, the per-iteration scorecard, and
what still fails and why. Written from the run's files only, so every number in it can be
traced to an artifact in the run folder.
"""

from __future__ import annotations

import json
from pathlib import Path

from .budget import Budget
from .budget import markdown as budget_markdown
from .critic import classify
from .tournament import markdown as tournament_markdown
from .generator import load_definition
from .schemas import Change, EvalSet, Requirements, Scorecard


def _load_rounds(run: Path) -> list[Scorecard]:
    cards = []
    for d in sorted((run / "rounds").glob("round*"), key=lambda p: int(p.name[5:] or 0)):
        f = d / "scorecard.json"
        if f.exists():
            cards.append(Scorecard.model_validate_json(f.read_text(encoding="utf-8")))
    return cards


def _pct(x) -> str:
    return "-" if x is None else f"{x * 100:.0f}%"


def build_report(run: Path) -> str:
    req = Requirements.model_validate_json((run / "requirements.json").read_text(encoding="utf-8"))
    defn = load_definition(run / "agent.yaml")
    evals = EvalSet.model_validate_json((run / "evals.json").read_text(encoding="utf-8"))
    rounds = _load_rounds(run)
    changes = [Change.model_validate(c) for c in json.loads((run / "iterations.json").read_text())] \
        if (run / "iterations.json").exists() else []
    kept = {c.iteration for c in changes if c.kept}
    final = next((r for r in reversed(rounds) if r.label == "round0" or int(r.label[5:]) in kept), None)
    fresh_f = run / "rounds" / "fresh" / "scorecard.json"
    fresh = Scorecard.model_validate_json(fresh_f.read_text()) if fresh_f.exists() else None

    out = [f"# ForgeAI report: {defn.name}", ""]
    if final:
        out += [f"**Final score on the generated exam: {final.passed}/{final.total} "
                f"({_pct(final.pass_rate)})**"
                + (f"; **fresh exam (never used for tuning): {fresh.passed}/{fresh.total} "
                   f"({_pct(fresh.pass_rate)})**" if fresh else "") + ".", ""]
        out += [f"Agent model `{final.agent_model}`, judge model `{final.judge_model}`. "
                f"Mode: {req.mode} (questions answered by "
                + ("the model's own best guess, marked 'assumed'" if req.mode == "auto" else "the requester")
                + "). Requirements "
                + {"approved": "approved by the requester before the build",
                   "edited": "edited and approved by the requester before the build",
                   "not_reviewed": "not reviewed by a person"}[req.review] + ".", ""]

    # ---- requirements and gaps
    out += ["## 1. What was asked, and what the documents cannot support", "",
            f"**Brief:** {req.brief}", "",
            "| Topic | Verdict | Note |", "|---|---|---|"]
    for c in req.groundability:
        out.append(f"| {c.topic} | {c.status.replace('_', ' ')} | {c.note[:140].replace('|', '/')} |")
    gaps = [c.topic for c in req.groundability if c.status == "not_covered"]
    out += ["", ("**Flagged at the requirements stage, so the agent refuses them instead of "
                 f"guessing:** {', '.join(gaps)}." if gaps else "No gaps found between brief and documents."), ""]

    # ---- definition
    out += ["## 2. The generated agent (`agent.yaml`)", "",
            f"- **Tools:** " + (", ".join(f"`{t.name}` (for: {', '.join(t.serves)})" for t in defn.tools)
                                or "none: every topic is answerable from the documents"),
            f"- **Retrieval:** {defn.retrieval.chunk_words}-word chunks, overlap {defn.retrieval.overlap}, "
            f"top {defn.retrieval.top_k} passages. {defn.retrieval.why}",
            f"- **Prompt sections:** {', '.join(defn.system_prompt)}",
            f"- **Version:** {defn.version}" + (f"; changes: {'; '.join(defn.changelog)}" if defn.changelog else ""),
            ""]

    # ---- per-iteration scorecard
    out += ["## 3. Score per iteration", "",
            "| Round | Passed | Refusals right | Grounded | Key facts | Right passage found | Change | Kept |",
            "|---|---|---|---|---|---|---|---|"]
    for r in rounds:
        it = 0 if r.label == "round0" else int(r.label[5:])
        ch = next((c for c in changes if c.iteration == it), None)
        what = f"{ch.category} -> {ch.target}" if ch else "baseline (as generated)"
        keep = "-" if not ch else ("yes" if ch.kept else "no (reverted)")
        out.append(f"| {r.label} | {r.passed}/{r.total} | {_pct(r.refusal_accuracy)} | {_pct(r.grounded_rate)} | "
                   f"{_pct(r.mean_fact_ratio)} | {_pct(r.retrieval_hit_rate)} | {what} | {keep} |")
    untested = [c for c in changes if c.score_after is None]
    for c in untested:
        out.append(f"| iteration {c.iteration} | not run | | | | | {c.category} -> {c.target} | no: {c.note[:80]} |")
    out += ["", "Details of every change (what, why, which failures, before/after): `iterations.md`.", ""]
    if not changes:
        out += ["The loop made no change: every case passed in round 0. A perfect score is a "
                "reason for suspicion, not celebration: it may mean the generated exam is too easy "
                "for this agent. The fresh-exam check below is the counter-test.", ""]

    if (run / "tournament.json").is_file():
        t = json.loads((run / "tournament.json").read_text(encoding="utf-8"))
        out += ["## Prompt tournament", "", "Two system prompts took the same exam before the "
                "fix loop; the winner became the agent (details: `tournament.md`).", ""]
        out += tournament_markdown(t)[:len(t["candidates"]) + 4]
    budget = Budget.load(run)
    if budget:
        out += budget_markdown(budget)

    # ---- what still fails
    out += ["## 4. What still fails, and why", ""]
    if final:
        fails = [s for s in final.cases if not s.passed]
        if not fails:
            out.append("Nothing fails on the tuned exam. See section 5 for why that is not the whole story.")
        else:
            out += ["| Case | Type | Category | Why |", "|---|---|---|---|"]
            for s in fails:
                d = classify(s)
                out.append(f"| {s.id} | {s.type} | {d.category if d else '-'} | "
                           f"{'; '.join(s.issues)[:220].replace('|', '/')} |")
        out.append("")
    if fresh:
        out += [f"**Fresh exam** (new questions, different seed, never seen by the loop): "
                f"{fresh.passed}/{fresh.total} ({_pct(fresh.pass_rate)}) vs tuned "
                f"{final.passed}/{final.total} ({_pct(final.pass_rate)}).", ""]
        ffails = [s for s in fresh.cases if not s.passed]
        if ffails:
            out += ["| Fresh case | Type | Category | Why |", "|---|---|---|---|"]
            for s in ffails:
                d = classify(s)
                out.append(f"| {s.id} | {s.type} | {d.category if d else '-'} | "
                           f"{'; '.join(s.issues)[:200].replace('|', '/')} |")
            out.append("")

    # ---- how much to trust these numbers
    out += ["## 5. How much to trust these numbers", ""]
    if rounds and rounds[0].judge_audit:
        a = rounds[0].judge_audit
        wrong = [f"{i.case_id} ({i.kind})" for i in a if not i.judge_right]
        out.append(f"- **Judge audit:** the model judge was right on {sum(i.judge_right for i in a)}/{len(a)} "
                   "answers whose correctness we knew in advance" + (f"; wrong on {', '.join(wrong)}." if wrong else "."))
    if final:
        via_judge = [s.id for s in final.cases if s.passed and any(f.how == "judge" for f in s.facts)]
        out.append(f"- **{len(via_judge)} passing cases needed the model judge** for at least one fact "
                   f"({', '.join(via_judge) or 'none'}); the rest were decided by plain code.")
    out += [f"- **The exam itself:** {len(evals.cases)} generated cases; {len(evals.dropped)} more were "
            "generated and thrown out by the checks (reasons in `evals.md`). Facts are verified "
            "word-for-word, but a question can still be wrong while its facts are verbatim.",
            "- **Made-up claims without numbers are not detected:** the hallucination check looks "
            "for invented numbers and citations only.",
            "- **Groundability verdicts on borderline topics vary between runs** (seen during "
            "development); clear gaps were stable.",
            "- **Small models, one run each:** the agent runs at temperature 0, but results can "
            "still move by a case or two between runs.", ""]
    return "\n".join(out) + "\n"
