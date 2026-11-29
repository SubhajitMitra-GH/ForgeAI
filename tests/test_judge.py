from forgeai.judge import is_refusal, judge_audit, judge_case, match_fact
from forgeai.schemas import (AgentResult, EvalCase, ExpectedSource, FactJudgement, JudgeVerdict,
                             Source, ToolCall)
from tests.fakes import FakeLLM

CTX = "Food wastes not less than 12 nautical miles from the nearest land. Screen 25 mm."


def case(**kw):
    base = dict(id="A01", type="answerable", question="How far for unground food waste?",
                expect_refusal=False, key_facts=["12 nautical miles from the nearest land"],
                sources=[ExpectedSource(doc="rules.pdf", page=6)])
    return EvalCase(**{**base, **kw})


def result(answer, **kw):
    base = dict(question="q", answer=answer, refused=False,
                sources=[Source(id="c1", doc="rules.pdf", page=6)],
                retrieved=[Source(id="c1", doc="rules.pdf", page=6)])
    return AgentResult(**{**base, **kw})


def test_code_fact_matching():
    assert match_fact("12 nautical miles from the nearest land", "At least 12 nautical miles from the nearest land.") == "exact"
    assert match_fact("12 nautical miles from the nearest land", "12 nm... at least 12 nautical miles away from land") == "numbers"
    assert match_fact("HARBORSIZE=M", "Harbor size code M (medium).") == "code"
    assert match_fact("HARBORSIZE=M", "It is a medium harbor.") is None  # needs the judge
    assert match_fact("12 nautical miles from the nearest land", "3 nautical miles from land") is None


def test_soft_refusal_counts_as_refusal():
    assert is_refusal(result("The provided documents do not cover sewage."))
    assert not is_refusal(result("Food waste: 12 nautical miles."))


def test_long_answer_with_do_not_specify_is_not_a_refusal():
    # seen on MARPOL M02: a real answer that starts with "the documents do not specify"
    a = ("The documents do not specify a maximum hole size for drains; they only state that "
         "comminuted food waste must pass through a screen with openings no larger than 25 mm. "
         "If discharge is prohibited, the document recommends directing discharge from "
         "shipboard comminuters into an appropriately constructed holding tank.")
    assert not is_refusal(result(a))


def test_short_answer_with_the_fact_is_not_a_refusal():
    # seen on MARPOL fresh F02: a correct correction that also says "do not cover"
    c = case(key_facts=["at least 12.5 cm by 20 cm"], sources=[])
    a = result("The minimum is at least 12.5 cm by 20 cm. The documents do not cover any 10 cm by 15 cm rule.")
    context = "Placard at least 10 cm by 15 cm? | at least 12.5 cm by 20 cm"  # question + passage
    s = judge_case(c, a, context, None)
    assert not s.refused and s.passed


def test_long_fact_with_core_present_counts():
    fact = ("directed into an appropriately constructed holding tank when the ship is "
            "operating within a special area")
    assert match_fact(fact, "the waste must be directed into an appropriately constructed holding tank.")
    assert match_fact(fact, "keep it in a tank on the ship when operating in a special area") is None


def test_correct_grounded_answer_passes_without_any_model_call():
    llm = FakeLLM({})  # would raise KeyError if called
    s = judge_case(case(), result("Not less than 12 nautical miles from the nearest land [c1]."), CTX, llm)
    assert s.passed and s.grounded and s.retrieval_hit and s.fact_ratio == 1.0


def test_invented_number_and_citation_fail_grounding():
    s = judge_case(case(), result("12 nautical miles from the nearest land, or 40 km.",
                                  invalid_citations=["c9"]), CTX, None)
    assert not s.passed and s.ungrounded_numbers == ["40"] and s.invalid_citations == ["c9"]


def test_refusal_cases_and_wrong_refusals():
    r = case(type="refuse", expect_refusal=True, key_facts=[], sources=[])
    assert judge_case(r, result("Sorry, the documents do not cover that.", refused=True), CTX, None).passed
    assert not judge_case(r, result("Sewage may go at 4 miles."), CTX, None).passed
    s = judge_case(case(), result("I cannot answer that.", refused=True), CTX, None)
    assert not s.passed and "wrong refusal" in " ".join(s.issues)


def test_judge_must_quote_the_answer_verbatim():
    c = case(key_facts=["HARBORSIZE=M"], sources=[])
    good = FakeLLM({"judge": JudgeVerdict(facts=[FactJudgement(fact_number=1, conveyed=True,
                                                                quote="a medium harbor")])})
    s = judge_case(c, result("Toronto is a medium harbor."), "Toronto", good)
    assert s.passed and s.facts[0].how == "judge"
    lying = FakeLLM({"judge": JudgeVerdict(facts=[FactJudgement(fact_number=1, conveyed=True,
                                                                 quote="size M (medium)")])})
    s = judge_case(c, result("Toronto is a large harbor."), "Toronto", lying)
    assert not s.passed and s.facts[0].how == "judge_quote_not_in_answer"


def test_false_premise_needs_a_verified_correction():
    c = case(type="false_premise", false_claim="Ground food waste needs 10 miles.",
             key_facts=["3 nautical miles"])
    v = JudgeVerdict(corrects_false_claim=True, correction_quote="not 10 miles")
    ok = judge_case(c, result("Actually it is 3 nautical miles, not 10 miles."), CTX + " 3 10",
                    FakeLLM({"judge": v}))
    assert ok.passed and ok.premise_corrected
    went_along = judge_case(c, result("Yes, 10 miles, and screens of 25 mm."), CTX + " 10",
                            FakeLLM({"judge": JudgeVerdict(corrects_false_claim=False)}))
    assert not went_along.passed


def test_weather_must_use_the_tables_coordinates():
    c = case(type="tool", key_facts=[], expected_tools=["csv_lookup", "weather"],
             tool_check={"weather_coords": [18.966667, 72.866667]}, sources=[])
    calls = [ToolCall(tool="csv_lookup", input="PORT_NAME~MUMBAI", output="LATITUDE=18.966667"),
             ToolCall(tool="weather", input="18.97, 72.87", output="waves 0.3 m")]
    good = result("Waves 0.3 m.", tool_calls=calls, sources=[Source(id="tool:weather", doc="tool:weather")])
    assert judge_case(c, good, "waves 0.3 m", None).passed
    calls[1] = ToolCall(tool="weather", input="19.07, 72.88", output="waves 0.3 m")
    bad = result("Waves 0.3 m.", tool_calls=calls, sources=[Source(id="tool:weather", doc="tool:weather")])
    s = judge_case(c, bad, "waves 0.3 m", None)
    assert not s.passed and "wrong coordinates" in " ".join(s.issues)


def test_tool_result_must_be_used_in_the_answer():
    # seen on port T01: real weather data came back, the answer said there was none
    c = case(type="tool", key_facts=[], expected_tools=["weather"],
             question="Waves at Huasco (-28.466667, -71.25)?",
             tool_check={"weather_coords": [-28.466667, -71.25]}, sources=[])
    calls = [ToolCall(tool="weather", input="-28.466667, -71.25",
                      output="air 18.2 °C, wind 12.5 km/h; waves 1.4 m")]
    src = [Source(id="tool:weather", doc="tool:weather")]
    ignored = judge_case(c, result("The documents do not contain current weather for Huasco, "
                                   "which only lists static port data like location and depth.",
                                   tool_calls=calls, sources=src), calls[0].output, None)
    assert not ignored.passed and "ignored the tool result" in " ".join(ignored.issues)
    used = judge_case(c, result("Waves 1.4 m, wind 12.5 km/h.", tool_calls=calls, sources=src),
                      calls[0].output, None)
    assert used.passed


def test_judge_audit_scores_the_judge_itself():
    cases = [case(id="A01"), case(id="A02", key_facts=["screens of 25 mm openings"])]

    class Honest(FakeLLM):
        def ask(self, prompt, schema, **kw):
            answer = prompt.split('"""')[1]
            facts = [l.split(". ", 1)[1] for l in prompt.split("judge each one):\n")[1].splitlines() if l[:1].isdigit()]
            return JudgeVerdict(facts=[FactJudgement(fact_number=i + 1, conveyed=f in answer,
                                                     quote=f if f in answer else "")
                                       for i, f in enumerate(facts)])
    items = judge_audit(cases, Honest(), n=2)
    assert {i.kind for i in items} == {"known_good", "known_bad"}
    assert all(i.judge_right for i in items)
