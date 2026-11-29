import json

import forgeai.optimizer as opt
from forgeai.critic import classify, pick_target
from forgeai.generator import save_definition
from forgeai.optimizer import overfits, retrieval_fix, rule_fix, run_loop, specific_terms
from forgeai.schemas import (AgentDefinition, CaseScore, EvalCase, EvalSet, OutputContract,
                             Requirements, RetrievalConfig, RuleFix, Scorecard, ToolAttachment)
from tests.fakes import FakeLLM


def cs(id_, passed, **kw):
    base = dict(id=id_, type="answerable", question=f"question {id_}?", answer="an answer",
                passed=passed, expect_refusal=False, refused=False)
    return CaseScore(**{**base, **kw})


def test_every_failure_gets_one_of_the_four_pdf_categories():
    assert classify(cs("A", True)) is None
    assert classify(cs("A", False, ungrounded_numbers=["40"])).category == "hallucination"
    assert classify(cs("A", False, type="false_premise", premise_corrected=False)).category == "hallucination"
    assert classify(cs("A", False, refused=True, retrieval_hit=False)).category == "retrieval_miss"
    assert classify(cs("A", False, refused=True, retrieval_hit=True)).category == "wrong_refusal"
    assert classify(cs("A", False, tools_ok=False)).target == "tools"
    assert classify(cs("R", False, expect_refusal=True)).target == "refusals"
    assert classify(cs("A", False, retrieval_hit=True)).category == "prompt_defect"


def test_pick_target_prefers_the_most_common_then_hallucination():
    diags = [classify(cs("A", False, tools_ok=False)), classify(cs("B", False, tools_ok=False)),
             classify(cs("C", False, ungrounded_numbers=["9"]))]
    category, target, addressed = pick_target(diags)
    assert (category, target, [d.case_id for d in addressed]) == ("prompt_defect", "tools", ["A", "B"])
    tie = [classify(cs("A", False, tools_ok=False)), classify(cs("C", False, ungrounded_numbers=["9"]))]
    assert pick_target(tie)[0] == "hallucination"


def test_overfitting_guard_spots_exam_specific_names_and_numbers():
    terms = specific_terms(["What are the waves at Mui Vung Tau for 18.97?"], "You help voyage planners.")
    assert overfits("Look up Mui Vung Tau before calling weather.", terms) == ["Mui Vung Tau"]
    assert overfits("Look up a port's coordinates in the table before calling weather.", terms) == []


def _defn(**kw):
    base = dict(name="t", model="m", documents="docs",
                system_prompt={"role": "You help voyage planners.", "tools": "Use tools."},
                retrieval=RetrievalConfig(chunk_words=180, overlap=40, top_k=5),
                tools=[ToolAttachment(name="weather", serves=["waves"], reason="r")],
                output_contract=OutputContract(fields={"answer": "", "citations": "", "refused": ""},
                                               rules=[]), must_refuse=[])
    return AgentDefinition(**{**base, **kw})


def test_retrieval_fix_changes_one_setting_at_a_time():
    d, before, after = retrieval_fix(_defn())
    assert d.retrieval.top_k == 7 and d.retrieval.chunk_words == 180
    d2, _, _ = retrieval_fix(_defn(retrieval=RetrievalConfig(top_k=8)))
    assert d2.retrieval.chunk_words == 120 and d2.retrieval.top_k == 8


def test_rule_fix_rejects_an_overfitted_rule_then_accepts_a_general_one():
    card = Scorecard(agent="t", label="round0", agent_model="a", judge_model="j", total=1, passed=0,
                     pass_rate=0, by_type={}, refusal_accuracy=1, grounded_rate=1, mean_fact_ratio=1,
                     retrieval_hit_rate=1,
                     cases=[cs("T03", False, question="Waves at Vaitape?", tools_ok=False)])
    diag = classify(card.cases[0])
    llm = FakeLLM({"optimizer_rule": [RuleFix(rule="For Vaitape, look up the port first."),
                                      RuleFix(rule="Look up a place's coordinates with the table "
                                                   "before calling the weather tool.")]})
    new, before, after, note = rule_fix(_defn(), "tools", [diag], card, llm)
    assert new is not None and "Lessons from testing:" in after and "Vaitape" not in after
    assert new.system_prompt["role"] == "You help voyage planners."  # other sections untouched


def test_rule_that_repeats_an_existing_lesson_is_rejected():
    # the real pair from port-call iterations 1 and 2 (word overlap 0.62)
    first = ("You must proactively use available tools to retrieve any specific data points that "
             "are not explicitly stated in the provided passages, rather than concluding that the "
             "information is missing.")
    again = ("When a question asks for specific data points that are not explicitly stated in the "
             "provided passages, you must proactively use available tools to retrieve them rather "
             "than concluding the information is missing.")
    defn = _defn(system_prompt={"role": "You help.", "tools": f"Use tools.\n\nLessons from testing:\n- {first}"})
    card = Scorecard(agent="t", label="r", agent_model="a", judge_model="j", total=1, passed=0,
                     pass_rate=0, by_type={}, refusal_accuracy=1, grounded_rate=1, mean_fact_ratio=1,
                     retrieval_hit_rate=1, cases=[cs("X01", False, tools_ok=False)])
    llm = FakeLLM({"optimizer_rule": [RuleFix(rule=again), RuleFix(rule=again)]})
    new, _, _, note = rule_fix(defn, "tools", [classify(card.cases[0])], card, llm)
    assert new is None and "repeated an existing lesson" in note


MARPOL_RULES = [  # the three reworded copies the old 0.5 overlap cut-off let through
    "When answering questions about regulatory requirements, you must include all critical "
    "conditions and quantitative limits (such as specific ranges, distances, capacities, or "
    "timeframes) that define the scope of the rule, rather than omitting them even if the core "
    "regulation is correctly cited.",
    "When answering questions about regulatory requirements, you must include all critical "
    "conditions and quantitative limits that define the scope of the rule, ensuring that every "
    "cited regulation is fully supported by its specific constraints, equipment details, "
    "timeframes, and applicable reference codes.",
    "When answering questions about regulatory requirements, you must explicitly include all "
    "missing critical conditions, quantitative limits, equipment specifications, and applicable "
    "reference codes that define the scope of the rule, even if they were not present in the "
    "initial answer draft.",
]


def test_reworded_copies_of_a_rule_count_as_repeats():
    assert opt.is_repeat(MARPOL_RULES[1], MARPOL_RULES[0])
    assert opt.is_repeat(MARPOL_RULES[2], MARPOL_RULES[0])
    assert opt.is_repeat(MARPOL_RULES[2], MARPOL_RULES[1])


def test_a_different_rule_on_the_same_subject_is_not_a_repeat():
    other = ("If the passages describe a procedure in numbered steps, list every step in the "
             "same order instead of summarising them.")
    assert not opt.is_repeat(other, MARPOL_RULES[0])


def _run_dir(tmp_path, round0_cases):
    run = tmp_path / "run"; (run / "docs").mkdir(parents=True)
    (run / "docs" / "a.txt").write_text("waves data")
    req = Requirements(brief="b", scope="s", audience="a", tone="t", must_answer_topics=["waves"],
                       must_refuse_topics=[], groundability=[], conflict_rule="c",
                       clarifications=[], documents=[], mode="auto")
    (run / "requirements.json").write_text(req.model_dump_json())
    sp = {k: "x" for k in ["role", "scope", "grounding", "citations", "refusals", "conflicts",
                           "answer_format"]} | {"tools": "Use tools."}
    save_definition(_defn(system_prompt=sp), run / "agent.yaml")
    evals = EvalSet(agent="t", seed=7, cases=[EvalCase(id=c.id, type="answerable", question=c.question,
                                                       expect_refusal=False) for c in round0_cases])
    (run / "rounds" / "round0").mkdir(parents=True)
    card = Scorecard(agent="t", label="round0", agent_model="a", judge_model="j", total=len(round0_cases),
                     passed=sum(c.passed for c in round0_cases), pass_rate=0, by_type={},
                     refusal_accuracy=1, grounded_rate=1, mean_fact_ratio=1, retrieval_hit_rate=1,
                     cases=round0_cases)
    (run / "rounds" / "round0" / "scorecard.json").write_text(card.model_dump_json())
    return run, req, evals, card


def _fake_evaluate(outcomes):
    """Each call returns the next list of pass/fail flags as a scorecard."""
    def fake(path, evals, *, label, log_path, audit, say):
        flags = outcomes.pop(0)
        cases = [cs(c.id, f, tools_ok=None if f else False) for c, f in zip(evals.cases, flags)]
        return Scorecard(agent="t", label=label, agent_model="a", judge_model="j", total=len(cases),
                         passed=sum(flags), pass_rate=0, by_type={}, refusal_accuracy=1,
                         grounded_rate=1, mean_fact_ratio=1, retrieval_hit_rate=1, cases=cases), []
    return fake


def test_loop_keeps_a_fix_that_helps_and_stops_when_all_pass(tmp_path, monkeypatch):
    r0 = [cs("A01", True), cs("T01", False, tools_ok=False)]
    run, req, evals, _ = _run_dir(tmp_path, r0)
    monkeypatch.setattr(opt, "evaluate", _fake_evaluate([[True, True]]))
    monkeypatch.setattr(opt, "LLM", lambda **kw: FakeLLM({"optimizer_rule": RuleFix(
        rule="Use the table to find coordinates before calling the weather tool.")}))
    changes = run_loop(run, req, evals)
    assert len(changes) == 1 and changes[0].kept and changes[0].fixed == ["T01"]
    assert "Lessons from testing" in (run / "agent.yaml").read_text()
    assert (run / "rounds" / "round1" / "agent.yaml").exists()
    assert json.loads((run / "iterations.json").read_text())[0]["score_after"] == 2


def test_loop_reverts_a_fix_that_lowers_the_score_and_does_not_repeat_it(tmp_path, monkeypatch):
    r0 = [cs("A01", True), cs("T01", False, tools_ok=False)]
    run, req, evals, _ = _run_dir(tmp_path, r0)
    original = (run / "agent.yaml").read_text()
    monkeypatch.setattr(opt, "evaluate", _fake_evaluate([[False, False]]))
    monkeypatch.setattr(opt, "LLM", lambda **kw: FakeLLM({"optimizer_rule": RuleFix(
        rule="Always call every tool you have before answering anything.")}))
    changes = run_loop(run, req, evals)
    assert len(changes) == 1 and not changes[0].kept and changes[0].regressions == ["A01"]
    assert (run / "agent.yaml").read_text() == original  # reverted


def test_a_fix_that_only_holds_the_score_is_kept_but_not_retried(tmp_path, monkeypatch):
    r0 = [cs("A01", True), cs("T01", False, tools_ok=False)]
    run, req, evals, _ = _run_dir(tmp_path, r0)
    monkeypatch.setattr(opt, "evaluate", _fake_evaluate([[True, False], [True, False]]))
    monkeypatch.setattr(opt, "LLM", lambda **kw: FakeLLM({"optimizer_rule": RuleFix(
        rule="Check the attached tools before saying a value is missing.")}))
    changes = run_loop(run, req, evals)
    assert len(changes) == 1 and changes[0].kept and changes[0].fixed == []
    assert "Lessons from testing" in (run / "agent.yaml").read_text()  # kept (owner rule)
