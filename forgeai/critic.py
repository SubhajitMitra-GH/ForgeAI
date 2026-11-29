"""Critic (PDF requirement 6, first half): put every failure into one category.

Pure code, from the judge's signals (no model call), so the classification is repeatable
and explainable. Categories are the PDF's four; each also names WHERE a fix should go:
a prompt section, or the retrieval settings.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from .schemas import CaseScore

Category = Literal["retrieval_miss", "prompt_defect", "hallucination", "wrong_refusal"]


class Diagnosis(BaseModel):
    case_id: str
    category: Category
    target: str  # "retrieval" or a system-prompt section name
    reason: str


def classify(s: CaseScore) -> Diagnosis | None:
    if s.passed:
        return None
    d = lambda c, t, r: Diagnosis(case_id=s.id, category=c, target=t, reason=r)  # noqa: E731
    if s.error:
        return d("prompt_defect", "answer_format", "agent output could not be read: " + s.error[:100])
    if s.expect_refusal and not s.refused:
        return d("prompt_defect", "refusals", "answered a question it must refuse")
    if s.invalid_citations or s.ungrounded_numbers:
        what = (f"invented numbers {s.ungrounded_numbers}" if s.ungrounded_numbers
                else f"cited passages it never saw {s.invalid_citations}")
        return d("hallucination", "grounding", what)
    if s.premise_corrected is False and not s.refused:
        return d("hallucination", "grounding", "went along with a false claim in the question")
    if s.refused:
        if s.retrieval_hit is False:
            return d("retrieval_miss", "retrieval", "refused because search never found the "
                                                   "passage that holds the answer")
        return d("wrong_refusal", "refusals", "refused although the answer was in the passages "
                                              "or reachable with its tools")
    if s.tools_ok is False:
        return d("prompt_defect", "tools", "; ".join(i for i in s.issues if "tool" in i)[:160]
                 or "did not use its tools correctly")
    if s.retrieval_hit is False:
        return d("retrieval_miss", "retrieval", "search did not return the passage with the answer")
    if not s.grounded:
        return d("prompt_defect", "citations", "answered without citing its sources")
    return d("prompt_defect", "style", "had the right passages but left out key facts")


def diagnose(cases: list[CaseScore]) -> list[Diagnosis]:
    return [x for x in (classify(s) for s in cases) if x]


PRIORITY = ["hallucination", "retrieval_miss", "wrong_refusal", "prompt_defect"]


def pick_target(diags: list[Diagnosis]) -> tuple[Category, str, list[Diagnosis]] | None:
    """The most common category (ties: hallucination first, it is the most dangerous),
    then the most common target within it. Returns the diagnoses this fix addresses."""
    if not diags:
        return None
    counts = {c: sum(1 for x in diags if x.category == c) for c in PRIORITY}
    category = max(PRIORITY, key=lambda c: (counts[c], -PRIORITY.index(c)))
    in_cat = [x for x in diags if x.category == category]
    targets = {t: sum(1 for x in in_cat if x.target == t) for t in dict.fromkeys(x.target for x in in_cat)}
    target = max(targets, key=targets.get)
    return category, target, [x for x in in_cat if x.target == target]
