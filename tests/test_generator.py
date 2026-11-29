from forgeai.docs import load_folder
from forgeai.generator import (GenerationLog, generate, load_definition, save_definition,
                               select_tools)
from forgeai.lint import lint
from forgeai.schemas import (PromptParts, Requirements, ToolCheck, ToolChoice, ToolPlan,
                             TopicCheck)
from tests.fakes import FakeLLM


def req(topics, checks, refuse=("legal advice",)):
    return Requirements(brief="b", scope="garbage rules for ships", audience="crew", tone="short",
                        must_answer_topics=list(topics), must_refuse_topics=list(refuse),
                        groundability=checks, conflict_rule="newer wins",
                        clarifications=[], documents=[], mode="auto")


PARTS = PromptParts(role="You are a ship garbage assistant.",
                    scope="You cover food waste and placards.", style="Be brief.")


def _docs(tmp_path, csv=False):
    (tmp_path / "rules.txt").write_text("Food waste 12 nautical miles. Placards are required.")
    if csv:
        (tmp_path / "ports.csv").write_text("PORT_NAME,CHAN_DEPTH\nA,J\n")
    return load_folder(tmp_path)


def test_hr_style_bot_gets_no_tools_even_if_model_proposes_weather(tmp_path):
    r = req(["food waste", "placards"], [TopicCheck(topic="food waste", status="covered")])
    llm = FakeLLM({"gen_tools": ToolPlan(tools=[ToolChoice(name="weather", serves_topic="food waste",
                                                           reason="sea state")]),
                   "gen_tool_check": ToolCheck(can_provide=False, reason="docs suffice")})
    log = GenerationLog()
    assert select_tools(r, _docs(tmp_path), llm, log) == []
    assert any(d.startswith("REJECT weather") for d in log.tool_decisions)


def test_tools_without_a_trace_or_outside_registry_are_rejected(tmp_path):
    r = req(["food waste"], [])
    llm = FakeLLM({"gen_tools": ToolPlan(tools=[
        ToolChoice(name="calculator", serves_topic="tax returns", reason="x"),
        ToolChoice(name="web_search", serves_topic="food waste", reason="x"),
        ToolChoice(name="csv_lookup", serves_topic="food waste", reason="x")])})
    log = GenerationLog()
    assert select_tools(r, _docs(tmp_path), llm, log) == []
    text = " ".join(log.tool_decisions)
    assert "no trace" in text and "not in the registry" in text and "no CSV" in text


def test_guard_required_tool_is_always_attached(tmp_path):
    r = req(["wave height", "channel depth"],
            [TopicCheck(topic="wave height", status="tool", tool="weather"),
             TopicCheck(topic="channel depth", status="covered")])
    llm = FakeLLM({"gen_tools": ToolPlan(tools=[
        ToolChoice(name="csv_lookup", serves_topic="channel depth", reason="rows")])})
    tools = select_tools(r, _docs(tmp_path, csv=True), llm, GenerationLog())
    assert {t.name: t.serves for t in tools} == {"weather": ["wave height"],
                                                 "csv_lookup": ["channel depth"]}


def test_generated_definition_passes_lint_and_roundtrips_yaml(tmp_path):
    docs = tmp_path / "docs"; docs.mkdir()
    r = req(["food waste", "placards"],
            [TopicCheck(topic="food waste", status="covered"),
             TopicCheck(topic="sewage", status="not_covered")],
            refuse=("sewage (not covered by the documents)", "legal advice"))
    llm = FakeLLM({"gen_tools": ToolPlan(tools=[]), "gen_prompt": PARTS})
    defn, _ = generate(r, _docs(docs), llm, name="t", docs_rel="docs")
    assert "sewage (not covered by the documents)" in defn.system_prompt["refusals"]
    assert "tools" not in defn.system_prompt and "action" not in defn.output_contract.fields
    assert lint(defn, r, tmp_path) == []
    save_definition(defn, tmp_path / "agent.yaml")
    assert load_definition(tmp_path / "agent.yaml") == defn
    assert "|" in (tmp_path / "agent.yaml").read_text()  # multi-line prompt kept readable


def test_lint_catches_broken_definitions(tmp_path):
    docs = tmp_path / "docs"; docs.mkdir()
    r = req(["food waste"], [TopicCheck(topic="waves", status="tool", tool="weather")],
            refuse=("legal advice",))
    llm = FakeLLM({"gen_tools": ToolPlan(tools=[]), "gen_prompt": PARTS})
    defn, _ = generate(r, _docs(docs), llm, name="t", docs_rel="docs")
    defn.system_prompt["refusals"] = "Refuse nothing."
    defn.system_prompt["scope"] += " You can also check the weather tool."
    defn.retrieval.overlap = 999
    msgs = " | ".join(str(i) for i in lint(defn, r, tmp_path))
    assert "'legal advice' does not appear" in msgs
    assert "mentions tool 'weather' but it is not attached" in msgs
    assert "overlap 999" in msgs
