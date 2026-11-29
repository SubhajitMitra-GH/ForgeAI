"""Definition linter (not in the PDF; owner-approved extra).

Checks a generated agent definition with plain code, before any expensive eval run:
a broken definition is caught in a second instead of after ~20 minutes of evals.
ERROR = the agent must not be used; WARN = worth a look.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .intake import refused_answer_topics
from .schemas import AgentDefinition, Requirements
from .tools import REGISTRY

REQUIRED_SECTIONS = ["role", "scope", "grounding", "citations", "refusals", "conflicts",
                     "answer_format"]


@dataclass
class Issue:
    level: str  # ERROR or WARN
    message: str

    def __str__(self) -> str:
        return f"{self.level}: {self.message}"


def lint(defn: AgentDefinition, req: Requirements, base_dir: Path) -> list[Issue]:
    issues: list[Issue] = []
    err = lambda m: issues.append(Issue("ERROR", m))  # noqa: E731
    warn = lambda m: issues.append(Issue("WARN", m))  # noqa: E731
    sp = defn.system_prompt
    prompt_text = "\n".join(sp.values()).lower()

    for name in REQUIRED_SECTIONS:
        if not sp.get(name, "").strip():
            err(f"system prompt section '{name}' is missing or empty")

    # tools: only registry tools, each traced to a must-answer topic, csv needs a csv
    docs_dir = (base_dir / defn.documents).resolve()
    has_csv = docs_dir.is_dir() and any(p.suffix.lower() in (".csv", ".tsv")
                                        for p in docs_dir.rglob("*"))
    attached = {t.name for t in defn.tools}
    for t in defn.tools:
        if t.name not in REGISTRY:
            err(f"tool '{t.name}' is not in the registry")
        if not t.serves:
            err(f"tool '{t.name}' does not trace to any topic")
        for topic in t.serves:
            if topic not in req.must_answer_topics:
                err(f"tool '{t.name}' serves '{topic}', which is not a must-answer topic")
        if t.name == "csv_lookup" and not has_csv:
            err("csv_lookup attached but the document folder has no CSV")
    for c in req.groundability:
        if c.status == "tool" and c.tool and c.tool not in attached and c.topic in req.must_answer_topics:
            err(f"topic '{c.topic}' needs tool '{c.tool}' (guard) but it is not attached")
    # the prompt must not mention tools the agent does not have
    for name in REGISTRY:
        if name not in attached and re.search(rf"\b{name}\b", prompt_text):
            err(f"system prompt mentions tool '{name}' but it is not attached")
    if attached and "tools" not in sp:
        err("tools are attached but the prompt has no 'tools' section")

    # every refusal must reach the prompt; uncovered topics must never be must-answer
    for t in req.must_refuse_topics:
        if t.lower() not in prompt_text:
            err(f"must-refuse topic '{t}' does not appear in the system prompt")
    for c in req.groundability:
        if c.status == "not_covered" and c.topic in req.must_answer_topics:
            err(f"'{c.topic}' is not covered by the documents but is a must-answer topic")
    for t in refused_answer_topics(sp.get("scope", ""), req.must_answer_topics):
        err(f"the scope section refuses '{t}', which is a must-answer topic")

    # retrieval sanity
    r = defn.retrieval
    if not (50 <= r.chunk_words <= 1000):
        err(f"chunk_words {r.chunk_words} outside 50-1000")
    if not (0 <= r.overlap < r.chunk_words):
        err(f"overlap {r.overlap} must be >= 0 and smaller than chunk_words")
    if not (1 <= r.top_k <= 20):
        err(f"top_k {r.top_k} outside 1-20")

    # documents and contract
    if not docs_dir.is_dir():
        err(f"document folder not found: {docs_dir}")
    for f in ("answer", "citations", "refused"):
        if f not in defn.output_contract.fields:
            err(f"output contract lacks field '{f}'")
    if not defn.tools and "action" in defn.output_contract.fields:
        warn("output contract has tool fields but no tools are attached")
    for topic in req.must_answer_topics:
        words = [w for w in re.findall(r"[a-z0-9]+", topic.lower()) if len(w) > 3]
        if words and not any(w in prompt_text for w in words):
            warn(f"must-answer topic '{topic}' is not mentioned in the prompt")
    return issues
