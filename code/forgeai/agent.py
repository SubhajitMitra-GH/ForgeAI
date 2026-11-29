"""Run a generated agent: load any agent.yaml, answer questions.

One question = search the documents (settings from the definition) -> ask the model with the
definition's system prompt -> optional tool steps (only attached tools, max 3 calls) -> answer.
Code then resolves citations: ids the agent was never shown are recorded as invalid, which
the judge later treats as a red flag for hallucination.
"""

from __future__ import annotations

import time
from pathlib import Path

from .docs import load_folder
from .generator import load_definition
from .llm import LLM, LLMError
from .retrieval import Hit, Index
from .schemas import (AgentAnswer, AgentDefinition, AgentResult, AgentStep, Source, ToolCall)
from .tools import REGISTRY, run_tool, ungrounded_numbers

MAX_TOOL_CALLS = 3
HISTORY_TURNS = 3

# Added by the runner to every agent, so it also applies to agents made before it existed.
# Seen in chat: "who are u?" was searched in the documents, nothing matched, and the agent
# refused while listing its own topics as "not covered".
CONVERSATION = (
    "If the message is a greeting, thanks, or asks who you are or what you can help with, "
    "do not refuse and do not use the passages: reply in 1-2 sentences with your role and the "
    "topics in your scope (refused=false, no citations).\n"
    "When you refuse, say in one sentence that this question is outside what you can answer "
    "and name what you do cover. Do not list what the documents lack or guess what they contain: "
    "you only see a few passages, never the whole documents.")


class Agent:
    def __init__(self, defn: AgentDefinition, base_dir: Path, llm: LLM,
                 cache_dir: Path | None = None):
        self.defn = defn
        self.llm = llm
        self.corpus = load_folder((base_dir / defn.documents).resolve())
        r = defn.retrieval
        self.index = Index.build(self.corpus, llm, cache_dir=cache_dir,
                                 chunk_words=r.chunk_words, overlap=r.overlap)
        self.tools = {t.name for t in defn.tools}

    @classmethod
    def load(cls, path: str | Path, llm: LLM) -> "Agent":
        path = Path(path)
        return cls(load_definition(path), path.parent, llm, cache_dir=path.parent / "agent_index")

    def system_prompt(self) -> str:
        sections = {**self.defn.system_prompt, "conversation": CONVERSATION}
        return "\n\n".join(f"## {name.replace('_', ' ').title()}\n{text}"
                           for name, text in sections.items())

    # ------------------------------------------------------------------ answering
    def ask(self, question: str, history: list[tuple[str, str]] | None = None) -> AgentResult:
        t0 = time.monotonic()
        hits = self.index.search(question, self.llm, k=self.defn.retrieval.top_k)
        base = self._prompt(question, hits, history or [])
        calls: list[ToolCall] = []
        try:
            if not self.tools:
                reply = self.llm.ask(base, AgentAnswer, system=self.system_prompt(),
                                     purpose="agent_answer")
                return self._result(question, reply.answer, reply.refused, reply.citations,
                                    hits, calls, t0)
            for _ in range(MAX_TOOL_CALLS + 1):
                prompt = base + self._tool_log(calls)
                if len(calls) >= MAX_TOOL_CALLS:
                    prompt += "\n\nYou have used all your tool calls. Answer now (action=answer)."
                step = self.llm.ask(prompt, AgentStep, system=self.system_prompt(),
                                    purpose="agent_step")
                if step.action == "use_tool" and len(calls) < MAX_TOOL_CALLS:
                    name = step.tool_name.strip()
                    # evidence = question + passages + SUCCESSFUL tool outputs only; never the
                    # model's own earlier inputs or our error messages (they echo its guesses)
                    evidence = base + "\n" + "\n".join(
                        c.output for c in calls if not c.output.startswith("ERROR"))
                    output = self._run_checked(name, step.tool_input, evidence)
                    calls.append(ToolCall(tool=name, input=step.tool_input, output=output))
                    continue
                return self._result(question, step.answer, step.refused, step.citations,
                                    hits, calls, t0)
            raise LLMError("agent kept asking for tools after the limit")
        except LLMError as e:
            return AgentResult(question=question, answer="", refused=False, error=str(e),
                               retrieved=[_src(h) for h in hits], tool_calls=calls,
                               seconds=round(time.monotonic() - t0, 2))

    def _run_checked(self, name: str, tool_input: str, context: str) -> str:
        """Run an attached tool; refuse inputs whose facts the agent made up."""
        if name not in self.tools:
            return f"ERROR: tool '{name}' is not available to you."
        if REGISTRY[name].grounded_inputs:
            missing = ungrounded_numbers(tool_input, context)
            if missing:
                others = [t for t in self.tools if t != name]
                hint = (f"look them up first with {' or '.join(others)}" if others
                        else "you cannot get them, so say so")
                return (f"ERROR: the values {', '.join(missing)} do not appear in the question, "
                        f"the passages or earlier tool results. Do not use values from memory: "
                        f"{hint}.")
        return run_tool(name, tool_input, self.corpus)

    def _prompt(self, question: str, hits: list[Hit], history: list[tuple[str, str]]) -> str:
        parts = []
        if history:
            parts.append("Earlier in this conversation:\n" + "\n".join(
                f"User: {q}\nYou: {a}" for q, a in history[-HISTORY_TURNS:]))
        passages = "\n\n".join(
            f"[{h.chunk.id}] ({h.chunk.doc}{f', page {h.chunk.page}' if h.chunk.page else ''})\n"
            f"{h.chunk.text}" for h in hits)
        parts.append(f"Passages:\n{passages}")
        parts.append(f"Question: {question}")
        return "\n\n".join(parts)

    @staticmethod
    def _tool_log(calls: list[ToolCall]) -> str:
        if not calls:
            return ""
        return "\n\nTool results so far:\n" + "\n".join(
            f"- tool:{c.tool} (input: {c.input})\n  {c.output}" for c in calls)

    def _result(self, question, answer, refused, citations, hits, calls, t0) -> AgentResult:
        shown = {h.chunk.id: h.chunk for h in hits}
        used_tools = {c.tool for c in calls}
        sources, invalid = [], []
        for cid in dict.fromkeys(c.strip().strip("[]") for c in citations):
            if cid in shown:
                ch = shown[cid]
                sources.append(Source(id=cid, doc=ch.doc, page=ch.page))
            elif cid.startswith("tool:") and cid[5:] in used_tools:
                sources.append(Source(id=cid, doc=cid))
            elif cid:
                invalid.append(cid)
        return AgentResult(question=question, answer=answer.strip(), refused=refused,
                           sources=sources, invalid_citations=invalid,
                           retrieved=[_src(h) for h in hits], tool_calls=calls,
                           seconds=round(time.monotonic() - t0, 2))


def _src(h: Hit) -> Source:
    return Source(id=h.chunk.id, doc=h.chunk.doc, page=h.chunk.page)
