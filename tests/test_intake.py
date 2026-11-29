from forgeai.docs import load_folder
from forgeai.intake import (MAX_QUESTIONS, Question, enforce_groundability, plan_questions,
                            run_intake)
from forgeai.retrieval import Index
from forgeai.schemas import (BriefReading, FinalFields, Quote, Slot, TopicCheck,
                             TopicJudgement)
from tests.fakes import FakeLLM


def reading(audience="stated", tone="stated", scope="stated", refuse=("legal advice",),
            topics=("food waste",)):
    return BriefReading(scope=Slot(value="garbage rules", status=scope),
                        audience=Slot(value="ship crew", status=audience),
                        tone=Slot(value="short", status=tone),
                        must_answer_topics=list(topics), must_refuse_topics=list(refuse))


def test_no_questions_when_brief_states_everything_and_no_gaps():
    assert plan_questions(reading(), [TopicCheck(topic="food waste", status="covered")]) == []


def test_gaps_come_first_and_stated_fields_are_never_asked():
    qs = plan_questions(reading(audience="inferred"),
                        [TopicCheck(topic="sewage", status="not_covered")])
    assert [q.key for q in qs] == ["gaps", "audience"]
    assert "sewage" in qs[0].text and qs[1].default == "ship crew"


def test_never_more_than_five_questions():
    qs = plan_questions(reading("missing", "missing", "missing", refuse=(), topics=()),
                        [TopicCheck(topic="x", status="not_covered")])
    assert len(qs) == MAX_QUESTIONS


def test_uncovered_topic_is_moved_to_refuse_even_if_model_keeps_it():
    final = FinalFields(scope="s", audience="a", tone="t",
                        must_answer_topics=["food waste", "Sewage"], must_refuse_topics=[])
    out = enforce_groundability(final, [TopicCheck(topic="sewage", status="not_covered"),
                                        TopicCheck(topic="food waste", status="covered")])
    assert out.must_answer_topics == ["food waste"]
    assert out.must_refuse_topics == ["sewage (not covered by the documents)"]


def test_guard_verdict_beats_the_merge_step():
    # the actual failure seen on demo 2: a weather-tool topic moved into must-refuse,
    # and gap topics listed twice
    final = FinalFields(scope="s", audience="a", tone="t",
                        must_answer_topics=["Port depth"],
                        must_refuse_topics=["Current wave conditions", "Port fees",
                                            "Port fees (not covered by the documents)",
                                            "navigation advice"])
    checks = [TopicCheck(topic="Port depth", status="covered"),
              TopicCheck(topic="Current wave conditions", status="tool", tool="weather"),
              TopicCheck(topic="Port codes", status="partial"),
              TopicCheck(topic="Port fees", status="not_covered")]
    out = enforce_groundability(final, checks)
    assert out.must_answer_topics == ["Port depth", "Current wave conditions", "Port codes"]
    assert out.must_refuse_topics == ["Port fees (not covered by the documents)",
                                      "navigation advice"]


def test_full_intake_auto_mode_marks_answers_as_assumed(tmp_path):
    (tmp_path / "rules.txt").write_text(
        "Food waste may be discharged not less than 12 nautical miles from the nearest land.")
    corpus = load_folder(tmp_path)
    covered = TopicJudgement(status="covered", reason="stated", quotes=[
        Quote(chunk_id="c1", quote="not less than 12 nautical miles from the nearest land")])
    lying = TopicJudgement(status="covered", reason="sure", quotes=[
        Quote(chunk_id="c1", quote="sewage may be discharged at 4 nautical miles")])
    llm = FakeLLM({
        "intake_read": reading(tone="inferred", topics=("food waste", "sewage")),
        "guard": [covered, lying],
        "intake_finalize": FinalFields(scope="garbage rules", audience="ship crew",
                                       tone="short", must_answer_topics=["food waste", "sewage"],
                                       must_refuse_topics=["legal advice"]),
    })
    idx = Index.build(corpus, llm)
    asked = []
    req = run_intake("brief", corpus, idx, llm, auto=True, ask=asked.append, say=lambda _: None)

    assert asked == []  # auto mode never asks a human
    assert [c.status for c in req.groundability] == ["covered", "not_covered"]
    assert "sewage" not in [t.lower() for t in req.must_answer_topics]
    assert any("sewage" in t for t in req.must_refuse_topics)
    assert req.clarifications and all(a.source == "assumed" for a in req.clarifications)
    assert req.mode == "auto"


def test_interactive_mode_uses_requester_answers(tmp_path):
    (tmp_path / "rules.txt").write_text("Food waste 12 nautical miles from the nearest land.")
    corpus = load_folder(tmp_path)
    llm = FakeLLM({
        "intake_read": reading(audience="missing", topics=("food waste",)),
        "guard": TopicJudgement(status="covered", reason="ok", quotes=[
            Quote(chunk_id="c1", quote="12 nautical miles from the nearest land")]),
        "intake_finalize": FinalFields(scope="s", audience="deck officers", tone="t",
                                       must_answer_topics=["food waste"], must_refuse_topics=[]),
    })
    answers = {"audience": "deck officers"}
    req = run_intake("brief", corpus, Index.build(corpus, llm), llm, auto=False,
                     ask=lambda q: answers[q.key], say=lambda _: None)
    assert req.clarifications[0].answer == "deck officers"
    assert req.clarifications[0].source == "requester"
    assert isinstance(Question("k", "t", "d"), Question)


# ---- a scope that refuses a must-answer topic (seen on MARPOL: grey water) ----

from forgeai.intake import drop_refusals_of_answered, refused_answer_topics  # noqa: E402

MARPOL_SCOPE = ("MARPOL Annex V regulations on garbage discharge at sea, including distances from "
                "land and plastics. The assistant will also answer questions about Garbage Record "
                "Book entries. It will refuse to answer questions about sewage discharge rules or "
                "grey water regulations.")
ANSWER = ["garbage discharge distances", "plastics discharge limits", "grey water regulations",
          "Garbage Record Book entries"]


def test_a_scope_refusing_a_must_answer_topic_is_found_and_that_clause_removed():
    assert refused_answer_topics(MARPOL_SCOPE, ANSWER) == ["grey water regulations"]
    fixed = drop_refusals_of_answered(MARPOL_SCOPE, ANSWER)
    assert "grey water" not in fixed and "Garbage Record Book" in fixed
    assert refused_answer_topics(fixed, ANSWER) == []


def test_only_the_refusing_clause_goes_and_other_refusals_stay():
    scope = "You answer about grey water, but you refuse legal advice. You refuse sewage rules."
    assert refused_answer_topics(scope, ["grey water"]) == []  # grey water is in the answer clause
    assert drop_refusals_of_answered(scope, ["grey water"]) == scope
    mixed = "You cover plastics limits; you refuse grey water rules."
    assert drop_refusals_of_answered(mixed, ["plastics limits", "grey water"]) == \
        "You cover plastics limits;"


def test_the_gap_question_suggests_what_really_happens():
    from forgeai.intake import plan_questions
    from forgeai.schemas import BriefReading, Slot, TopicCheck
    stated = Slot(value="x", status="stated")
    reading = BriefReading(scope=stated, audience=stated, tone=stated,
                           must_answer_topics=["a"], must_refuse_topics=["b"])
    q = plan_questions(reading, [TopicCheck(topic="grey water", status="partial"),
                                 TopicCheck(topic="sewage", status="not_covered")])[0]
    assert "partly covered topics only from what the documents state" in q.default
    assert "do not cover" in q.default
    only_partial = plan_questions(reading, [TopicCheck(topic="grey water", status="partial")])[0]
    assert "refuse" not in only_partial.default


def test_a_scope_that_names_an_uncovered_topic_says_it_is_refused():
    from forgeai.intake import scope_with_gaps
    gaps = ["overtime pay", "public holidays"]
    out = scope_with_gaps("Employee leave policies and overtime/holiday rules", gaps)
    assert out == ("Employee leave policies and overtime/holiday rules. Not covered by the "
                   "documents, so refused: overtime pay, public holidays.")
    assert scope_with_gaps("Employee leave policies", gaps) == "Employee leave policies"
