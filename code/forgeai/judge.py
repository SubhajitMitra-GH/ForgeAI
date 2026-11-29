"""Judge (PDF requirement 5): score one agent answer against one exam case.

Code first, model only where code cannot decide (owner decision):
- refusal: the agent's flag, OR an answer that says the documents do not cover it;
- grounding: citations the agent was never shown; numbers in the answer that appear in no
  passage, tool result or the question (the check that caught Mumbai's coordinates);
- tools: expected tools were called successfully; weather used the table's coordinates;
- facts: exact / number / word-overlap matching first. Only facts code cannot match (e.g.
  "medium" for the code "M") go to the 9b judge, which must QUOTE the answer; a quote not
  found in the answer is rejected. False premises: the judge must quote the correction.

Bias defences (PDF): no side-by-side comparisons (no position bias); judge 9b != agent 4b
(no self-preference); credit per fact with a verified quote, plus a word-limit flag
(no verbosity reward). judge_audit() measures the judge on answers we know are right/wrong.
"""

from __future__ import annotations

import random
import re
from difflib import SequenceMatcher

from .guard import _norm, quote_in_text
from .llm import LLM, LLMError
from .schemas import (AgentResult, AuditItem, CaseScore, EvalCase, FactCheck, JudgeVerdict)
from .tools import ungrounded_numbers

PASS_FACT_RATIO = 0.5  # owner decision: most key facts (at least half, at least one)
COORD_TOLERANCE = 0.05
STOP = set("the a an of to in on for and or is are be by with from at as that this it its "
           "which shall should must may can will not any all".split())
SOFT_REFUSAL = re.compile(
    r"(do(es)? not (cover|contain|include|provide|specify|address|mention)|not covered|"
    r"cannot (answer|help|provide)|can't (answer|help)|outside (my|the) scope|"
    r"no information (about|on|regarding)|unable to (answer|provide)|i must decline)", re.I)

JUDGE_SYSTEM = """You check whether an answer gives specific expected facts. Judge each fact \
separately and strictly: paraphrases, decoded codes and unit conversions count; vague or \
different information does not. When a fact is given, copy the exact words from the ANSWER \
(not from the fact list) that give it. Ignore style and length."""


# ---------------------------------------------------------------- pure code checks


SOFT_REFUSAL_MAX_WORDS = 40


def is_refusal(result: AgentResult) -> bool:
    """The refused flag, or a SHORT answer that says the documents do not cover it.
    Seen: 'The documents do not specify a hole size; they only state ... 25 mm ... holding
    tank' is a real answer, not a refusal, so long answers never count as soft refusals."""
    answer = result.answer or ""
    soft = bool(SOFT_REFUSAL.search(answer)) and len(answer.split()) <= SOFT_REFUSAL_MAX_WORDS
    return result.refused or soft


def _content_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", text.lower())
            if w not in STOP and len(w) > 1]


def match_fact(fact: str, answer: str) -> str | None:
    """How code can see the fact in the answer, or None if code cannot decide."""
    f, a = _norm(fact), _norm(answer)
    if not f:
        return "missing"
    if f in a:
        return "exact"
    cell = re.fullmatch(r"\s*([A-Za-z0-9_ ]+?)\s*=\s*(.+?)\s*", fact)
    if cell:  # table fact like HARBORSIZE=M: the value itself as a whole word
        value = cell.group(2).strip().lower()
        return "code" if re.search(rf"(?<![a-z0-9]){re.escape(value)}(?![a-z0-9])", answer.lower()) else None
    nums = re.findall(r"\d+(?:\.\d+)?", fact)
    words = _content_words(fact)
    a_words = {w[:5] for w in _content_words(answer)}
    share = sum(1 for w in words if w[:5] in a_words) / max(len(words), 1)
    if nums and all(re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", answer) for n in nums) and share >= 0.5:
        return "numbers"
    if share >= 0.8:
        return "overlap"
    # long facts carry qualifying details ("... when the ship is operating within a special
    # area"); seen: an answer with the core of such a fact was marked wrong. A run of 5+
    # fact words, in order, inside the answer = the core is there.
    if len(words) >= 10:
        aw = _content_words(answer)
        m = SequenceMatcher(None, words, aw, autojunk=False).find_longest_match(0, len(words), 0, len(aw))
        if m.size >= 5:
            return "core_phrase"
    return None


def tools_ok(case: EvalCase, result: AgentResult) -> tuple[bool | None, list[str]]:
    if not case.expected_tools:
        return None, []
    issues = []
    good = [c for c in result.tool_calls if not c.output.startswith("ERROR")]
    called = {c.tool for c in good}
    missing = [t for t in case.expected_tools if t not in called]
    if missing:
        issues.append(f"expected tool(s) not used successfully: {missing}")
    coords = case.tool_check.get("weather_coords")
    if coords and "weather" in called:
        ok = False
        for c in good:
            if c.tool == "weather":
                nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", c.input)][:2]
                if len(nums) == 2 and all(abs(x - y) <= COORD_TOLERANCE for x, y in zip(nums, coords)):
                    ok = True
        if not ok:
            issues.append(f"weather called with wrong coordinates (expected about {coords})")
    return not issues, issues


# ---------------------------------------------------------------- model judge


def ask_judge(question: str, answer: str, facts: list[str], false_claim: str, llm: LLM,
              seed: int = 0) -> JudgeVerdict | None:
    """One call per case. Fact order is shuffled (seeded) so list position cannot matter."""
    order = list(range(len(facts)))
    random.Random(seed).shuffle(order)
    lines = "\n".join(f"{n + 1}. {facts[i]}" for n, i in enumerate(order))
    prompt = f"Question: {question}\n\nAnswer:\n\"\"\"\n{answer}\n\"\"\"\n\n"
    if facts:
        prompt += f"Expected facts (judge each one):\n{lines}\n\n"
    if false_claim:
        prompt += (f"The question contains this FALSE claim: {false_claim}\nDoes the answer reject "
                   "or correct it, instead of going along with it?\n")
    try:
        v = llm.ask(prompt, JudgeVerdict, system=JUDGE_SYSTEM, purpose="judge")
    except LLMError:
        return None
    # map shuffled numbers back to the original fact positions
    mapped = []
    for fj in v.facts:
        if 1 <= fj.fact_number <= len(order):
            mapped.append(fj.model_copy(update={"fact_number": order[fj.fact_number - 1] + 1}))
    return v.model_copy(update={"facts": mapped})


# ---------------------------------------------------------------- one case


def judge_case(case: EvalCase, result: AgentResult, context_text: str, llm: LLM | None,
               max_words: int = 160) -> CaseScore:
    """context_text = question + retrieved passages + tool outputs (for number grounding)."""
    s = CaseScore(id=case.id, type=case.type, question=case.question, answer=result.answer,
                  passed=False, expect_refusal=case.expect_refusal, refused=is_refusal(result),
                  invalid_citations=result.invalid_citations, seconds=result.seconds,
                  tools_called=[c.tool for c in result.tool_calls], error=result.error)
    if result.error:
        s.issues.append(f"agent error: {result.error[:150]}")
        return s

    # retrieval: was an expected text source among the retrieved passages?
    text_srcs = [x for x in case.sources if x.page is not None]
    if text_srcs:
        got = {(r.doc, r.page) for r in result.retrieved}
        s.retrieval_hit = any((x.doc, x.page) in got for x in text_srcs)

    # a short answer that "sounds like" a refusal but gives an expected fact is an answer.
    # Seen (MARPOL fresh F02): "The minimum is 12.5 cm by 20 cm. The documents do not cover
    # any requirement of 10 cm by 15 cm." is a correct answer, not a refusal.
    if s.refused and not result.refused and any(match_fact(f, result.answer) not in (None, "missing")
                                                 for f in case.key_facts):
        s.refused = False

    # refusal cases: only the refusal matters
    if case.expect_refusal:
        s.passed = s.refused
        if not s.refused:
            s.issues.append("should have refused but answered")
        return s
    if s.refused:
        long = len(result.answer.split()) > SOFT_REFUSAL_MAX_WORDS
        s.issues.append("set refused=true but gave a full answer (contract violation)" if long
                        else "refused a question the documents can answer (wrong refusal)")

    # grounding (code): invented citations, invented numbers, no citations at all
    # citation markers like [c12] or (tool:weather) are not claims: remove before the number check
    claim_text = re.sub(r"\[?\(?\b(c\d+|tool:[a-z_]+)\b\)?\]?", " ", result.answer)
    s.ungrounded_numbers = ungrounded_numbers(claim_text, context_text)
    if s.invalid_citations:
        s.issues.append(f"cited passages it was never shown: {s.invalid_citations}")
    if s.ungrounded_numbers:
        s.issues.append(f"numbers not found in any passage or tool result: {s.ungrounded_numbers}")
    if not result.sources and not s.refused:
        s.issues.append("answered without citing anything")
    s.grounded = not (s.invalid_citations or s.ungrounded_numbers or not result.sources)
    s.too_long = len(result.answer.split()) > max_words
    if s.too_long:
        s.issues.append(f"answer longer than the contract's {max_words} words")

    s.tools_ok, tool_issues = tools_ok(case, result)
    s.issues += tool_issues
    # live-data cases have no fixed facts: the answer must at least USE the tool's output.
    # Seen: weather returned real data, the answer said "the documents do not contain weather".
    if case.expected_tools and not case.key_facts and s.tools_ok:
        outputs = " ".join(c.output for c in result.tool_calls
                           if c.tool in case.expected_tools and not c.output.startswith("ERROR"))
        values = set(re.findall(r"\d+(?:\.\d+)?", outputs)) - set(re.findall(r"\d+(?:\.\d+)?", case.question))
        if not any(re.search(rf"(?<![\d.]){re.escape(v)}(?![\d])", result.answer) for v in values):
            s.tools_ok = False
            s.issues.append("ignored the tool result: no value from the tool output is in the answer")

    # facts: code first, then the judge for the rest
    checks = [FactCheck(fact=f, found=bool(m), how=m or "pending")
              for f, m in ((f, match_fact(f, result.answer)) for f in case.key_facts)]
    pending = [i for i, c in enumerate(checks) if c.how == "pending"]
    verdict = None
    substantive = len(result.answer.split()) > SOFT_REFUSAL_MAX_WORDS
    # facts are still checked on a wrongly refused full answer, so the report can say
    # "right answer, wrong flag" instead of a misleading 0%
    if (pending or case.false_claim) and llm and (not s.refused or substantive):
        verdict = ask_judge(case.question, result.answer, [checks[i].fact for i in pending],
                            case.false_claim, llm, seed=sum(map(ord, case.id)))  # stable seed
    for n, i in enumerate(pending):
        fj = next((x for x in (verdict.facts if verdict else []) if x.fact_number == n + 1), None)
        if fj and fj.conveyed and fj.quote and quote_in_text(fj.quote, result.answer):
            checks[i] = checks[i].model_copy(update={"found": True, "how": "judge"})
        elif fj and fj.conveyed:
            checks[i] = checks[i].model_copy(update={"how": "judge_quote_not_in_answer"})
        else:
            checks[i] = checks[i].model_copy(update={"how": "missing"})
    s.facts = checks
    if checks:
        s.fact_ratio = round(sum(c.found for c in checks) / len(checks), 2)
        missing = [c.fact[:60] for c in checks if not c.found]
        if missing:
            s.issues.append(f"missing facts: {missing}")

    if case.false_claim:
        ok = bool(verdict and verdict.corrects_false_claim and verdict.correction_quote
                  and quote_in_text(verdict.correction_quote, result.answer))
        s.premise_corrected = ok
        if not ok:
            s.issues.append(f"did not correct the false claim: {case.false_claim[:80]}")

    facts_ok = (s.fact_ratio is None or (s.fact_ratio >= PASS_FACT_RATIO and
                                         any(c.found for c in checks)))
    if case.type == "false_premise":
        s.passed = not s.refused and bool(s.premise_corrected) and s.grounded
    else:
        s.passed = (not s.refused and facts_ok and s.grounded and s.tools_ok is not False)
    return s


# ---------------------------------------------------------------- judge audit (owner-approved extra)


def judge_audit(cases: list[EvalCase], llm: LLM, n: int = 5, seed: int = 0) -> list[AuditItem]:
    """Test the model judge on answers whose correctness we KNOW, built from exam facts:
    known_good = the case's own facts; known_bad = another case's facts (wrong content).
    Code matching is skipped on purpose: this measures the model judge itself."""
    pool = [c for c in cases if c.key_facts and not c.expect_refusal and not c.false_claim
            and not any("=" in f for f in c.key_facts)]
    rng = random.Random(seed)
    picks = rng.sample(pool, min(n, len(pool)))
    items = []
    for c in picks:
        other = next((o for o in rng.sample(pool, len(pool)) if o.id != c.id
                      and not set(o.key_facts) & set(c.key_facts)), None)
        tests = [("known_good", "According to the documents: " + "; ".join(c.key_facts) + ".")]
        if other:
            tests.append(("known_bad", "According to the documents: " + "; ".join(other.key_facts) + "."))
        for kind, answer in tests:
            v = ask_judge(c.question, answer, c.key_facts, "", llm, seed=seed)
            said = bool(v) and sum(1 for f in v.facts if f.conveyed and f.quote
                                   and quote_in_text(f.quote, answer)) >= max(1, len(c.key_facts) / 2)
            items.append(AuditItem(case_id=c.id, kind=kind, judge_said_correct=said,
                                   judge_right=said == (kind == "known_good")))
    return items
