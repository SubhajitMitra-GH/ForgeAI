from forgeai.agent import MAX_TOOL_CALLS, Agent
from forgeai.schemas import (AgentAnswer, AgentDefinition, AgentStep, OutputContract,
                             RetrievalConfig, ToolAttachment)
from tests.fakes import FakeLLM


def _defn(tools=()):
    return AgentDefinition(
        name="t", model="fake", documents="docs",
        system_prompt={"role": "You help.", "grounding": "Only passages."},
        retrieval=RetrievalConfig(chunk_words=100, overlap=20, top_k=2),
        tools=[ToolAttachment(name=n, serves=["x"], reason="r") for n in tools],
        output_contract=OutputContract(fields={"answer": "", "citations": "", "refused": ""},
                                       rules=[]),
        must_refuse=[])


def _agent(tmp_path, llm, tools=()):
    d = tmp_path / "docs"; d.mkdir()
    (d / "rules.txt").write_text("Food waste may be discharged 12 nautical miles from land.")
    return Agent(_defn(tools), tmp_path, llm)


def test_no_tool_agent_answers_and_flags_invented_citations(tmp_path):
    llm = FakeLLM({"agent_answer": AgentAnswer(answer="12 nautical miles.", citations=["c1", "c42"],
                                                refused=False)})
    r = _agent(tmp_path, llm).ask("How far for food waste?")
    assert r.answer == "12 nautical miles." and r.sources[0].doc == "rules.txt"
    assert r.invalid_citations == ["c42"]  # never shown to the agent
    assert r.retrieved and not r.error


def test_tool_loop_runs_only_attached_tools(tmp_path):
    llm = FakeLLM({"agent_step": [
        AgentStep(action="use_tool", tool_name="weather", tool_input="1, 2"),  # not attached
        AgentStep(action="use_tool", tool_name="calculator", tool_input="12 * 1.852"),
        AgentStep(action="answer", answer="22.2 km", citations=["c1", "tool:calculator"]),
    ]})
    r = _agent(tmp_path, llm, tools=["calculator"]).ask("12 nm in km?")
    assert [c.tool for c in r.tool_calls] == ["weather", "calculator"]
    assert "not available" in r.tool_calls[0].output
    assert r.tool_calls[1].output.endswith("= 22.224")
    assert [s.id for s in r.sources] == ["c1", "tool:calculator"]


def test_weather_with_coordinates_from_memory_is_blocked(tmp_path):
    llm = FakeLLM({"agent_step": [
        AgentStep(action="use_tool", tool_name="weather", tool_input="19.07, 72.88"),
        AgentStep(action="answer", answer="I could not find the coordinates.", refused=True),
    ]})
    r = _agent(tmp_path, llm, tools=["weather"]).ask("Waves at Mumbai?")
    assert "do not appear" in r.tool_calls[0].output  # the API was never called


def test_retrying_the_same_guess_is_still_blocked(tmp_path):
    # seen live: the 2nd identical call passed because the error message echoed the guess
    guess = AgentStep(action="use_tool", tool_name="weather", tool_input="19.07, 72.88")
    llm = FakeLLM({"agent_step": [guess, guess,
                                  AgentStep(action="answer", answer="cannot", refused=True)]})
    r = _agent(tmp_path, llm, tools=["weather"]).ask("Waves at Mumbai?")
    assert all("do not appear" in c.output for c in r.tool_calls)


def test_tool_calls_are_capped(tmp_path):
    steps = [AgentStep(action="use_tool", tool_name="calculator", tool_input="1+1")] * (MAX_TOOL_CALLS + 1)
    steps.append(AgentStep(action="answer", answer="2", citations=[]))
    llm = FakeLLM({"agent_step": list(steps)})
    r = _agent(tmp_path, llm, tools=["calculator"]).ask("1+1?")
    assert len(r.tool_calls) == MAX_TOOL_CALLS
    assert "used all your tool calls" in llm.prompts[-1][1]


def test_model_failure_becomes_an_error_result_not_a_crash(tmp_path):
    from forgeai.llm import LLMError

    class Broken(FakeLLM):
        def ask(self, *a, **k):
            raise LLMError("no valid answer")
    r = _agent(tmp_path, Broken()).ask("anything")
    assert r.error and r.answer == ""
