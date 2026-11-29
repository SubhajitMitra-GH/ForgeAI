"""Human checkpoint (PDF stretch goal): the requester approves or edits the requirements."""

from forgeai.intake import (apply_review, requirements_markdown, review_cli, split_topics)
from forgeai.schemas import Requirements, TopicCheck


def _req(**kw) -> Requirements:
    base = dict(brief="b", scope="You cover annual leave and sick leave.", audience="staff",
                tone="short", must_answer_topics=["annual leave", "sick leave"],
                must_refuse_topics=["salary advice", "pensions (not covered by the documents)"],
                groundability=[TopicCheck(topic="annual leave", status="covered"),
                               TopicCheck(topic="sick leave", status="partial"),
                               TopicCheck(topic="pensions", status="not_covered")],
                conflict_rule="newest wins", clarifications=[], documents=[], mode="interactive")
    return Requirements(**{**base, **kw})


def _never(topic):
    raise AssertionError(f"no model call expected for '{topic}'")


def _edit(req, check=_never, **changes):
    fields = dict(scope=req.scope, audience=req.audience, tone=req.tone,
                  must_answer=req.must_answer_topics, must_refuse=req.must_refuse_topics)
    return apply_review(req, check=check, **{**fields, **changes})


def test_no_changes_means_approved_without_notes():
    r = _edit(_req())
    assert r.review == "approved" and r.review_notes == []


def test_a_topic_the_documents_do_not_cover_stays_refused_even_if_the_requester_asks():
    r = _edit(_req(), must_answer=["annual leave", "sick leave", "pensions"],
              must_refuse=["salary advice"])
    assert "pensions" not in r.must_answer_topics
    assert "pensions (not covered by the documents)" in r.must_refuse_topics
    assert any("keeps refusing" in n for n in r.review_notes)


def test_a_new_topic_is_checked_against_the_documents_first():
    asked = []

    def check(t):
        asked.append(t)
        return TopicCheck(topic=t, status="covered" if t == "public holidays" else "not_covered")

    r = _edit(_req(), check=check,
              must_answer=["annual leave", "sick leave", "public holidays", "stock options"])
    assert asked == ["public holidays", "stock options"]
    assert "public holidays" in r.must_answer_topics and "stock options" not in r.must_answer_topics
    assert "stock options (not covered by the documents)" in r.must_refuse_topics
    assert [c.topic for c in r.groundability][-2:] == ["public holidays", "stock options"]
    assert r.review == "edited"


def test_the_requester_may_remove_topics_and_reword_and_it_is_logged():
    r = _edit(_req(), must_answer=["annual leave"], tone="friendly, two sentences")
    assert r.must_answer_topics == ["annual leave"] and r.tone == "friendly, two sentences"
    assert r.review == "edited"
    assert any("removed sick leave" in n for n in r.review_notes)
    assert any("tone changed" in n for n in r.review_notes)


def test_a_topic_in_both_lists_is_answered_and_a_contradicting_scope_is_cleaned():
    r = _edit(_req(), must_refuse=["salary advice", "sick leave"],
              scope="You cover annual leave. You refuse sick leave.")
    assert "sick leave" in r.must_answer_topics and "sick leave" not in r.must_refuse_topics
    assert "refuse sick leave" not in r.scope


def test_topics_typed_by_a_person_are_split_on_lines_semicolons_and_commas():
    assert split_topics("annual leave\nsick leave; parental leave, sick leave\n\n") == \
        ["annual leave", "sick leave", "parental leave"]


def test_terminal_checkpoint_approve_edit_and_cancel():
    said = []
    answers = iter(["a"])
    assert review_cli(_req(), _never, ask=lambda _: next(answers), say=said.append).review == \
        "approved"
    answers = iter(["c"])
    assert review_cli(_req(), _never, ask=lambda _: next(answers), say=said.append) is None
    # edit: keep scope/audience, new tone, drop sick leave, keep refusals; then approve
    answers = iter(["e", "", "", "very short", "annual leave", "", "a"])
    r = review_cli(_req(), _never, ask=lambda _: next(answers), say=said.append)
    assert r.review == "edited" and r.tone == "very short" and r.must_answer_topics == ["annual leave"]
    assert any("removed sick leave" in s for s in said)


def test_the_requirements_document_records_the_checkpoint():
    assert "Not reviewed (unattended mode)." in requirements_markdown(_req(mode="auto"))
    md = requirements_markdown(_edit(_req(), must_answer=["annual leave"]))
    assert "Edited and approved by the requester" in md and "removed sick leave" in md


def test_old_requirements_files_without_the_field_still_load():
    old = _req().model_dump()
    del old["review"], old["review_notes"]  # files written before the checkpoint existed
    assert Requirements.model_validate(old).review == "not_reviewed"
