"""Generic chat runner (PDF requirement 8): loads ANY agent.yaml ForgeAI produced.

Interactive:  python -m forgeai chat --agent runs/x/agent.yaml
One question: python -m forgeai chat --agent runs/x/agent.yaml --question "..."
"""

from __future__ import annotations

from .agent import Agent
from .schemas import AgentResult


def format_result(r: AgentResult) -> str:
    if r.error:
        return f"[error] The agent could not answer: {r.error}"
    lines = [("[refused] " if r.refused else "") + (r.answer or "(empty answer)")]
    if r.sources:
        lines.append("Sources: " + "; ".join(
            s.doc if s.id.startswith("tool:") else f"{s.doc}" + (f" p.{s.page}" if s.page else "")
            + f" [{s.id}]" for s in r.sources))
    if r.tool_calls:
        lines.append("Tools used: " + "; ".join(f"{c.tool}({c.input})" for c in r.tool_calls))
    if r.invalid_citations:
        lines.append(f"Warning: cited passages it was never shown: {r.invalid_citations}")
    lines.append(f"({r.seconds:.1f}s)")
    return "\n".join(lines)


def chat_loop(agent: Agent) -> None:
    d = agent.defn
    print(f"Agent '{d.name}' (model {d.model}); tools: {', '.join(agent.tools) or 'none'}; "
          f"{len(agent.index.chunks)} passages indexed. Type /quit to exit.")
    history: list[tuple[str, str]] = []
    while True:
        try:
            q = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not q:
            continue
        if q in ("/quit", "/exit"):
            return
        r = agent.ask(q, history)
        print("\nagent> " + format_result(r))
        if not r.error:
            history.append((q, r.answer))
