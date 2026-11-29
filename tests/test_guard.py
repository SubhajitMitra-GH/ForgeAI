from forgeai.guard import key_term, quote_in_text, verify
from forgeai.retrieval import Chunk, Hit
from forgeai.schemas import Quote, TopicJudgement

PASSAGE = ("Discharge into the sea of food wastes shall only be permitted not less than "
           "12 nautical miles from the nearest land for food wastes that have not been\ntreated.")
HITS = [Hit(Chunk("c7", "rules.pdf", 4, PASSAGE), 1.0)]


def j(status, quotes=(), tool=None):
    return TopicJudgement(status=status, quotes=[Quote(chunk_id=c, quote=q) for c, q in quotes],
                          tool=tool, reason="r")


def test_quote_matching_is_exact_or_near_exact():
    assert quote_in_text("12 nautical miles from the nearest land", PASSAGE)
    assert quote_in_text("food wastes that have not been treated", PASSAGE)  # across line break
    assert quote_in_text("12 nautical miles from the nearest lands", PASSAGE)  # tiny typo
    assert not quote_in_text("3 nautical miles for sewage from ships", PASSAGE)


def test_covered_with_real_quote_is_kept():
    c = verify("food waste", j("covered", [("c7", "12 nautical miles from the nearest land")]),
               HITS, has_csv=False)
    assert c.status == "covered" and c.evidence[0].page == 4


def test_covered_with_invented_quote_is_downgraded():
    c = verify("sewage", j("covered", [("c7", "Sewage may be discharged 3 miles out")]),
               HITS, has_csv=False)
    assert c.status == "not_covered" and "unverified" in c.note


def test_quote_from_wrong_chunk_or_too_short_is_rejected():
    assert verify("x", j("covered", [("c99", "12 nautical miles from the nearest land")]),
                  HITS, False).status == "not_covered"
    assert verify("x", j("partial", [("c7", "food wastes")]), HITS, False).status == "not_covered"


IDF = {"sewage": 3.0, "discharge": 0.5, "food": 1.0, "wastes": 1.0, "grey": 2.5, "water": 1.0}


def test_key_term_is_the_rarest_specific_word_present_in_docs():
    assert key_term("sewage discharge rules", IDF) == "sewage"
    assert key_term("port fees", IDF) is None  # no topic word exists in the docs at all
    assert key_term("rules and regulations", IDF) is None  # only generic words


def test_real_quote_about_a_different_subject_is_rejected():
    # the actual failure seen on demo 1: food-waste quotes offered as proof for sewage
    c = verify("sewage discharge rules",
               j("covered", [("c7", "12 nautical miles from the nearest land")]),
               HITS, has_csv=False, idf=IDF)
    assert c.status == "not_covered" and "off-topic" in c.note


def test_suspicious_evidence_rescued_by_second_opinion():
    # "disposal" never appears, but a verified sentence about the topic was found
    idf = {**IDF, "disposal": 4.0}
    c = verify("food waste disposal", j("covered", [("c7", "12 nautical miles from the nearest land")]),
               HITS, False, idf, confirm=lambda texts: "Discharge into the sea of food wastes")
    assert c.status == "covered" and c.evidence[-1].quote == "Discharge into the sea of food wastes"


def test_suspicious_evidence_rejected_when_second_opinion_finds_nothing():
    c = verify("sewage discharge rules", j("covered", [("c7", "12 nautical miles from the nearest land")]),
               HITS, False, IDF, confirm=lambda texts: None)
    assert c.status == "not_covered"


def test_topic_word_in_passage_but_not_in_quote_is_accepted():
    # "food wastes" is in the passage, the quote itself only gives the distance
    c = verify("food wastes", j("covered", [("c7", "12 nautical miles from the nearest land")]),
               HITS, False, IDF)
    assert c.status == "covered"


def test_covered_but_model_could_not_answer_becomes_partial():
    judgement = j("covered", [("c7", "Discharge into the sea of food wastes shall only")])
    judgement.answer_from_passages = "NOT FOUND"
    assert verify("food wastes", judgement, HITS, False, IDF).status == "partial"


def test_tool_must_exist_and_csv_lookup_needs_a_csv():
    assert verify("wave height", j("tool", tool="weather"), HITS, False).status == "tool"
    assert verify("waves", j("tool", tool="satellite"), HITS, False).status == "not_covered"
    assert verify("table rows", j("tool", tool="csv_lookup"), HITS, False).status == "not_covered"
    assert verify("table rows", j("tool", tool="csv_lookup"), HITS, True).status == "tool"


def test_tool_bluff_is_rejected_unless_second_opinion_agrees():
    # the actual failure seen on demo 2: "berth availability" claimed via csv_lookup
    vocab = {"csv_lookup": "Look up rows. Table columns: PORT_NAME, CHAN_DEPTH, DRYDOCK"}
    bluff = j("tool", tool="csv_lookup")
    assert verify("Berth availability status", bluff, HITS, True, tool_text=vocab,
                  confirm_tool=lambda t: False).status == "not_covered"
    assert verify("channel depth", bluff, HITS, True, tool_text=vocab).status == "tool"  # column match
    assert verify("Berth availability status", bluff, HITS, True, tool_text=vocab,
                  confirm_tool=lambda t: True).status == "tool"  # second opinion can rescue
