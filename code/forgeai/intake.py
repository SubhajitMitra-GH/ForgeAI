"""Intake interviewer (PDF requirement 1) + groundability guard wiring (requirement 2).

Flow:
  1. the model reads the brief against a checklist of the PDF's fields (scope, audience,
     tone, must-answer, must-refuse) and marks each as stated / inferred / missing;
  2. the guard checks every must-answer topic against the documents and tools;
  3. code picks at most 5 questions: first the gaps the guard found, then checklist fields
     the brief did not state. Nothing is asked about what the brief already says;
  4. answers come from the requester (interactive) or, in --auto mode, from the model's own
     best guess, marked "assumed" so the report can say so;
  5. the model merges brief + answers into final fields, and code enforces the safety rule:
     topics the documents cannot support are always moved to must-refuse.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .docs import Corpus, conflict_rule
from .guard import check_topic
from .llm import LLM, LLMError
from .retrieval import Index
from .schemas import (BriefReading, Clarification, FinalFields, Requirements, Slot,
                      TopicCheck)

MAX_QUESTIONS = 5
MAX_TOPICS = 8  # each topic costs one guard call (~10 s); cap keeps runs bounded
MAX_BRIEF_CHARS = 4000
GAP_DEFAULT = "OK, refuse the topics the documents do not cover."
PARTIAL_DEFAULT = "OK, answer the partly covered topics only from what the documents state."
NOT_COVERED_SUFFIX = " (not covered by the documents)"

_REFUSAL = re.compile(r"\b(refus\w*|declin\w*|will not|won't|do(?:es)? not (?:answer|cover)|"
                      r"must not|avoid\w*|exclud\w*|outside)\b", re.I)
_GENERIC = {"rules", "rule", "regulations", "regulation", "requirements", "requirement",
            "limits", "entries", "information", "details", "questions", "about", "policy"}


def _names(topic: str, text: str) -> bool:
    words = [w for w in re.findall(r"[a-z0-9]+", topic.lower()) if len(w) > 3 and w not in _GENERIC]
    t = text.lower()
    return bool(words) and all(w in t for w in words)


def _clauses(text: str) -> list[str]:
    return [c for c in re.split(r"(?<=[.;])\s+|,?\s+(?=\bbut\b|\bwhile\b|\bhowever\b)", text) if c]


def refused_answer_topics(scope: str, must_answer: list[str]) -> list[str]:
    """Must-answer topics that the scope text says to refuse (a contradiction)."""
    return [t for t in must_answer
            if any(_REFUSAL.search(c) and _names(t, c) for c in _clauses(scope))]


def drop_refusals_of_answered(scope: str, must_answer: list[str]) -> str:
    """Pure code: remove scope clauses that refuse a must-answer topic. Refusals still reach
    the agent through the must-refuse list, which code builds from the guard's verdicts."""
    parts = _clauses(scope)
    keep = [c for c in parts
            if not (_REFUSAL.search(c) and any(_names(t, c) for t in must_answer))]
    if len(keep) == len(parts):
        return scope  # nothing contradicts: leave the text exactly as written
    return " ".join(keep).strip() or scope


@dataclass
class Question:
    key: str  # which field it fills: gaps / must_refuse / audience / tone / scope / must_answer
    text: str
    default: str


AskFn = Callable[[Question], str]


# ---------------------------------------------------------------- step 1: read the brief

READ_SYSTEM = """You read a request for a new question-answering assistant and fill in a \
checklist. For each of scope, audience and tone give a value and say if the brief states it \
directly (stated), if you are guessing from clues (inferred), or if there is no clue (missing). \
must_answer_topics: split the brief into specific subjects users will ask about, 2-6 words \
each, one subject per item, only what the brief asks for. must_refuse_topics: only what the \
brief says to refuse or avoid; empty if it says nothing."""


def folder_overview(corpus: Corpus, words_per_doc: int = 60) -> str:
    lines = []
    for d in corpus.documents:
        i = d.info
        size = f"{i.rows} rows; columns: {', '.join((i.columns or [])[:25])}" if i.kind == "csv" \
            else f"{i.pages or 1} page(s), {i.words} words"
        start = " ".join(" ".join(d.pages).split()[:words_per_doc]) if i.kind != "csv" else ""
        lines.append(f"- {i.name} [{i.kind}, {size}]" + (f"\n  starts: {start}..." if start else ""))
    return "\n".join(lines)


def read_brief(brief: str, corpus: Corpus, llm: LLM) -> BriefReading:
    prompt = f"Brief:\n{brief}\n\nDocument folder:\n{folder_overview(corpus)}"
    return llm.ask(prompt, BriefReading, system=READ_SYSTEM, purpose="intake_read")


# ---------------------------------------------------------------- step 3: choose questions


def plan_questions(reading: BriefReading, checks: list[TopicCheck]) -> list[Question]:
    """Pure code: at most 5 questions, most important first, none about stated fields."""
    qs: list[Question] = []
    gaps = [c.topic for c in checks if c.status == "not_covered"]
    partial = [c.topic for c in checks if c.status == "partial"]
    if gaps or partial:
        text = []
        if gaps:
            text.append("The documents do not cover: " + "; ".join(gaps) + ". The assistant "
                        "will refuse these and say they are not in the documents.")
        if partial:
            text.append("The documents only partly cover: " + "; ".join(partial) + ". The "
                        "assistant will answer only what the documents state.")
        text.append("Is that OK, or do you want to change anything? (To really cover a gap, "
                    "add documents and run again.)")
        # the default must say what really happens: "OK, refuse them." was copied into the
        # scope as "it will refuse grey water", while the partly covered topic stayed answerable
        default = " ".join(([GAP_DEFAULT] if gaps else [])
                           + ([PARTIAL_DEFAULT] if partial else []))
        qs.append(Question("gaps", " ".join(text), default))
    if not reading.must_refuse_topics:
        qs.append(Question("must_refuse", "Is there anything the assistant must refuse to "
                           "answer, besides topics outside the documents?",
                           "Anything not covered by the documents."))
    for key, label in (("audience", "Who will use this assistant?"),
                       ("tone", "What tone and answer length should it use?"),
                       ("scope", "In one sentence, what should the assistant cover?")):
        slot: Slot = getattr(reading, key)
        if slot.status != "stated":
            qs.append(Question(key, label, slot.value or "not specified"))
    if not reading.must_answer_topics:
        qs.append(Question("must_answer", "Which topics must it be able to answer?",
                           "The main topics of the documents."))
    return qs[:MAX_QUESTIONS]


def ask_cli(q: Question) -> str:
    """Interactive CLI dialogue. Empty answer (Enter) accepts the suggestion."""
    print(f"\n? {q.text}\n  [suggested: {q.default}]")
    try:
        ans = input("  > ").strip()
    except EOFError:
        ans = ""
    return ans or q.default


# ---------------------------------------------------------------- step 5: final fields

FINAL_SYSTEM = """You write the final requirements for a question-answering assistant from the \
brief, a first reading of it, and the requester's answers to clarifying questions. Answers \
override the first reading. Keep the topic names from the first reading exactly as written; \
only add or remove a topic if an answer asks for it. Do not add topics nobody asked for."""


def finalize(brief: str, reading: BriefReading, answers: list[Clarification], llm: LLM) -> FinalFields:
    qa = "\n".join(f"Q: {a.question}\nA: {a.answer}" for a in answers) or "(no questions asked)"
    prompt = (f"Brief:\n{brief}\n\nFirst reading:\n{reading.model_dump_json(indent=1)}\n\n"
              f"Clarifying questions and answers:\n{qa}")
    try:
        return llm.ask(prompt, FinalFields, system=FINAL_SYSTEM, purpose="intake_finalize")
    except LLMError:  # fall back to the first reading rather than crash
        return FinalFields(scope=reading.scope.value, audience=reading.audience.value,
                           tone=reading.tone.value, must_answer_topics=reading.must_answer_topics,
                           must_refuse_topics=reading.must_refuse_topics)


def enforce_groundability(final: FinalFields, checks: list[TopicCheck]) -> FinalFields:
    """Pure code: for every topic the guard checked, the guard's verdict decides.

    covered / partial / tool -> must answer (even if the model dropped or refused it);
    not_covered -> must refuse, listed once with a clear label (never answered).
    The model's lists only add topics the guard did not check (e.g. "legal advice").
    Seen on the demos: the merge step moved a weather-tool topic into must-refuse.
    """
    def key(t: str) -> str:
        return t.lower().removesuffix(NOT_COVERED_SUFFIX).strip()

    verdict = {key(c.topic): c for c in checks}
    answer = [c.topic for c in checks if c.status != "not_covered"]
    answer += [t for t in final.must_answer_topics if key(t) not in verdict]
    refuse = [c.topic + NOT_COVERED_SUFFIX for c in checks if c.status == "not_covered"]
    refuse += [t for t in final.must_refuse_topics if key(t) not in verdict]
    answer = _dedupe(answer)
    gaps = [c.topic for c in checks if c.status == "not_covered"]
    scope = scope_with_gaps(drop_refusals_of_answered(final.scope, answer), gaps)
    return final.model_copy(update={"must_answer_topics": answer,
                                    "must_refuse_topics": _dedupe(refuse), "scope": scope})


def scope_with_gaps(scope: str, gaps: list[str]) -> str:
    """A scope that names a topic the documents do not cover says it is refused.
    Seen on a leave-policy bot: "Employee leave policies and overtime/holiday rules" while
    overtime pay and public holidays were refused."""
    low = scope.lower()
    named = [g for g in gaps
             if any(w.rstrip("s") in low for w in re.findall(r"[a-z]{4,}", g.lower())
                    if w not in _GENERIC)]
    if not named:
        return scope
    return (scope.rstrip(". ") + ". Not covered by the documents, so refused: "
            + ", ".join(named) + ".")


# ---------------------------------------------------------------- the whole intake


@dataclass
class IntakeDraft:
    """The interview half-way: brief read, topics checked, questions chosen, not yet answered.
    Split out so a web page can show the questions as a form and finish later."""
    brief: str
    reading: BriefReading
    checks: list[TopicCheck]
    questions: list[Question]


def start_intake(brief: str, corpus: Corpus, index: Index, llm: LLM,
                 say: Callable[[str], None] = print) -> IntakeDraft:
    brief = brief.strip()[:MAX_BRIEF_CHARS]
    if not corpus.documents:
        raise ValueError("No readable documents in the folder; cannot build a grounded agent.")

    say("Reading the brief...")
    reading = read_brief(brief, corpus, llm)
    topics = _dedupe(reading.must_answer_topics)[:MAX_TOPICS]

    say(f"Checking {len(topics)} topics against the documents...")
    checks = []
    for t in topics:
        checks.append(check_topic(t, brief, index, corpus, llm))
        say(f"  {checks[-1].status:12} {t}")
    return IntakeDraft(brief, reading, checks, plan_questions(reading, checks))


def run_intake(brief: str, corpus: Corpus, index: Index, llm: LLM, *, auto: bool,
               ask: AskFn = ask_cli, say: Callable[[str], None] = print) -> Requirements:
    draft = start_intake(brief, corpus, index, llm, say=say)
    answers = []
    for q in draft.questions:
        if auto:
            answers.append(Clarification(question=q.text, answer=q.default, source="assumed"))
        else:
            answers.append(Clarification(question=q.text, answer=ask(q), source="requester"))
    return finish_intake(draft, answers, corpus, index, llm, auto=auto, say=say)


def finish_intake(draft: IntakeDraft, answers: list[Clarification], corpus: Corpus, index: Index,
                  llm: LLM, *, auto: bool, say: Callable[[str], None] = print) -> Requirements:
    brief, reading, checks = draft.brief, draft.reading, list(draft.checks)
    say("Writing requirements...")
    final = finalize(brief, reading, answers, llm)
    # topics added during finalize (e.g. from an answer) get checked too: no unchecked topic
    checked = {c.topic.lower() for c in checks}
    for t in _dedupe(final.must_answer_topics):
        if t.lower() not in checked and len(checks) < MAX_TOPICS + 3:
            checks.append(check_topic(t, brief, index, corpus, llm))
            checked.add(t.lower())
    final = enforce_groundability(final, checks)

    return Requirements(
        brief=brief, scope=final.scope, audience=final.audience, tone=final.tone,
        must_answer_topics=final.must_answer_topics, must_refuse_topics=final.must_refuse_topics,
        groundability=checks, conflict_rule=conflict_rule([d.info for d in corpus.documents]),
        clarifications=answers, documents=[d.info for d in corpus.documents],
        skipped_files=corpus.skipped, mode="auto" if auto else "interactive")


# ---------------------------------------------------------------- human checkpoint


def _key(topic: str) -> str:
    return topic.lower().removesuffix(NOT_COVERED_SUFFIX).strip()


def split_topics(text: str) -> list[str]:
    """Topics typed by a person: one per line, or separated by ';' or ','."""
    return _dedupe(re.split(r"[\n;,]+", text))


def apply_review(req: Requirements, *, scope: str, audience: str, tone: str,
                 must_answer: list[str], must_refuse: list[str],
                 check: Callable[[str], TopicCheck]) -> Requirements:
    """The requester's edits, with the safety rule kept (PDF stretch goal: human checkpoint).

    A topic the requester wants answered is checked against the documents first if the guard
    has not seen it (`check`, one model call); one the documents do not cover stays refused,
    and the note says why. Removing a topic, refusing more, or rewording is the requester's call.
    """
    notes: list[str] = []
    verdict = {_key(c.topic): c for c in req.groundability}
    checks = list(req.groundability)
    answer: list[str] = []
    refuse = _dedupe(must_refuse)
    for t in _dedupe(must_answer):
        c = verdict.get(_key(t))
        if c is None:
            c = check(t)
            checks.append(c)
            verdict[_key(t)] = c
            notes.append(f"new topic '{t}' checked against the documents: {c.status.replace('_', ' ')}")
        if c.status == "not_covered":
            refuse.append(_key(t) + NOT_COVERED_SUFFIX)
            notes.append(f"'{t}' is not in the documents, so the bot keeps refusing it")
        else:
            answer.append(t)
    answer = _dedupe(answer)
    answering = {_key(t) for t in answer}
    refuse = [t for t in _dedupe(refuse) if _key(t) not in answering]
    scope = drop_refusals_of_answered(scope.strip() or req.scope, answer)
    new = dict(scope=scope, audience=audience.strip() or req.audience,
               tone=tone.strip() or req.tone, must_answer_topics=answer,
               must_refuse_topics=refuse)
    for field, value in new.items():
        old = getattr(req, field)
        if value != old:
            label = field.replace("_topics", "").replace("_", " ")
            if isinstance(value, list):
                added = [t for t in value if t not in old]
                gone = [t for t in old if t not in value]
                notes.append(f"{label}: " + "; ".join(
                    ([f"added {', '.join(added)}"] if added else [])
                    + ([f"removed {', '.join(gone)}"] if gone else [])))
            else:
                notes.append(f"{label} changed to: {value}")
    edited = req.review == "edited" or any(getattr(req, f) != v for f, v in new.items())
    return req.model_copy(update={**new, "groundability": checks,
                                  "review": "edited" if edited else "approved",
                                  "review_notes": req.review_notes + notes})


def review_summary(r: Requirements) -> str:
    gaps = [c.topic for c in r.groundability if c.status == "not_covered"]
    partial = [c.topic for c in r.groundability
               if c.status == "partial" and c.topic in r.must_answer_topics]
    lines = [f"Scope:    {r.scope}", f"Audience: {r.audience}", f"Tone:     {r.tone}",
             f"ANSWERS:  {'; '.join(r.must_answer_topics) or '-'}",
             f"REFUSES:  {'; '.join(r.must_refuse_topics) or '-'}"]
    if partial:
        lines.append(f"Partly in the documents (answers only what they state): {'; '.join(partial)}")
    if gaps:
        lines.append(f"NOT in the documents (always refused): {'; '.join(gaps)}")
    return "\n".join(lines)


def review_cli(req: Requirements, check: Callable[[str], TopicCheck],
               ask: Callable[[str], str] = input, say: Callable[[str], None] = print
               ) -> Requirements | None:
    """Terminal checkpoint: approve, edit, or cancel (None) before the bot is built."""
    while True:
        say("\n--- Review the requirements before the bot is built ---\n" + review_summary(req))
        choice = (ask("\n[a]pprove and build, [e]dit, [c]ancel? ").strip().lower() or "a")[:1]
        if choice == "c":
            return None
        if choice == "a":
            return req.model_copy(update={"review": "edited" if req.review == "edited"
                                          else "approved"})
        if choice != "e":
            continue
        say("Press Enter to keep a value. Topics: separate with ';'.")
        edits = {}
        for field, label in (("scope", "Scope"), ("audience", "Audience"), ("tone", "Tone")):
            edits[field] = ask(f"{label} [{getattr(req, field)}]: ").strip() or getattr(req, field)
        for field, label in (("must_answer_topics", "Answers"), ("must_refuse_topics", "Refuses")):
            typed = ask(f"{label} [{'; '.join(getattr(req, field))}]: ").strip()
            edits[field] = split_topics(typed) if typed else getattr(req, field)
        before = len(req.review_notes)
        req = apply_review(req, scope=edits["scope"], audience=edits["audience"],
                           tone=edits["tone"], must_answer=edits["must_answer_topics"],
                           must_refuse=edits["must_refuse_topics"], check=check)
        for n in req.review_notes[before:]:
            say(f"  - {n}")


def _dedupe(items: list[str]) -> list[str]:
    seen, out = set(), []
    for x in (i.strip() for i in items):
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out


# ---------------------------------------------------------------- readable copy


def requirements_markdown(r: Requirements) -> str:
    icon = {"covered": "covered", "partial": "PARTIAL", "tool": "via tool",
            "not_covered": "NOT COVERED"}
    out = ["# Requirements", "", f"**Mode:** {r.mode}", "", "## Brief", "", r.brief, "",
           "## Scope", "", r.scope, "", "## Audience", "", r.audience, "", "## Tone", "", r.tone,
           "", "## Must answer", ""] + [f"- {t}" for t in r.must_answer_topics] + [
           "", "## Must refuse", ""] + [f"- {t}" for t in r.must_refuse_topics] + [
           "", "## Groundability check", "", "| Topic | Verdict | Evidence / note |", "|---|---|---|"]
    for c in r.groundability:
        ev = "; ".join(f"\"{e.quote}\" ({e.doc}{f' p.{e.page}' if e.page else ''})"
                       for e in c.evidence)
        detail = ev or (f"tool: {c.tool}. " if c.tool else "") + c.note
        out.append(f"| {c.topic} | {icon[c.status]} | {detail.replace('|', '/')} |")
    out += ["", "## When documents disagree", "", r.conflict_rule, "", "## Human checkpoint", "",
            {"approved": "Approved by the requester without changes before the agent was built.",
             "edited": "Edited and approved by the requester before the agent was built.",
             "not_reviewed": "Not reviewed (unattended mode)."}[r.review]]
    out += [f"- {n}" for n in r.review_notes]
    out += ["", "## Clarifying questions", ""]
    if not r.clarifications:
        out.append("None needed: the brief stated every required field.")
    for a in r.clarifications:
        tag = "ASSUMED (unattended mode)" if a.source == "assumed" else "requester"
        out += [f"- **Q:** {a.question}", f"  **A ({tag}):** {a.answer}"]
    out += ["", "## Documents", "", "| File | Type | Size | Date found |", "|---|---|---|---|"]
    for d in r.documents:
        size = f"{d.rows} rows x {len(d.columns or [])} cols" if d.kind == "csv" else \
            f"{d.pages or 1} p, {d.words} words"
        out.append(f"| {d.name} | {d.kind} | {size} | {d.date or '-'} |")
    if r.skipped_files:
        out += ["", "## Skipped files", ""] + [f"- {s.name}: {s.reason}" for s in r.skipped_files]
    return "\n".join(out) + "\n"
