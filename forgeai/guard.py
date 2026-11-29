"""Groundability guard (PDF requirement 2).

For each topic the brief asks for:
  1. search the documents for the best passages;
  2. ask the model: covered / partial / a tool can provide it / not covered, with exact quotes;
  3. VERIFY in code: every quote must really appear in the passage it cites, and any tool
     named must exist in the registry (and csv_lookup needs a CSV in the folder).
A "covered" claim with no verified quote is downgraded to "not_covered" and the note says
why. The model's opinion is a suggestion; the code check is the decision.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Callable

from .docs import Corpus
from .llm import LLM, LLMError
from .retrieval import Hit, Index
from .schemas import Evidence, RelevanceCheck, TopicCheck, TopicJudgement, ToolCheck
from .tools import REGISTRY, describe_registry

MIN_QUOTE_WORDS = 4  # "garbage" alone proves nothing
FUZZY_MIN = 0.85  # share of the quote that must match one stretch of the passage

SYSTEM = """You check whether a document collection can support one topic that an assistant \
must answer. Be strict.
First write a typical question a user would ask about the topic, then try to answer it using \
ONLY the passages (write NOT FOUND if they do not contain the answer). Then decide:
- covered: the passages directly answer such questions about THIS topic (rules, numbers, facts). \
A prohibition ("X is prohibited") is a rule and counts as covered. A table whose columns hold \
this information also counts as covered (its rows are read with csv_lookup); quote the column \
names or the table description.
- partial: the topic is only defined, mentioned, or said to be outside these documents' scope, \
and the details a user would ask about are missing.
- tool: the passages do not contain it, but one of the listed tools can provide it.
- not_covered: neither the passages nor a tool can provide it.
Information about a DIFFERENT subject does not count, even if it looks similar.
For covered or partial, copy 1-2 short quotes EXACTLY, word for word, from the passages, \
with the passage id. The quotes must mention the topic itself. Never invent a quote."""

GENERIC = set("""rule rules regulation regulations requirement requirements information info
detail details policy policies procedure procedures limit limits handling entries entry
guidance guideline guidelines question questions about and or of for the a an on in to how
what when where which who can may must should general overview specific related topic topics
data list lists type types current status conditions availability available""".split())


def check_topic(topic: str, brief: str, index: Index, corpus: Corpus, llm: LLM,
                k: int = 5) -> TopicCheck:
    hits = index.search(topic, llm, k=k)
    passages = "\n\n".join(
        f"[{h.chunk.id}] ({h.chunk.doc}{f', page {h.chunk.page}' if h.chunk.page else ''})\n"
        f"{h.chunk.text}" for h in hits)
    prompt = (f"Assistant brief: {brief}\n\nTopic to check: {topic}\n\n"
              f"Tools available:\n{describe_registry()}\n\nPassages:\n{passages}")
    try:
        judgement = llm.ask(prompt, TopicJudgement, system=SYSTEM, purpose="guard")
    except LLMError as e:
        return TopicCheck(topic=topic, status="not_covered",
                          note=f"Model failed to judge this topic ({e}); treated as not covered.")
    has_csv = any(d.info.kind == "csv" for d in corpus.documents)

    def confirm(passages_: list[str]) -> str | None:
        """Narrow yes/no second opinion, used only when the evidence looks off-topic."""
        text = "\n\n".join(passages_)
        try:
            r = llm.ask(f"Topic: {topic}\n\nPassage:\n{text}\n\nDoes this passage say anything "
                        f"about the topic itself (not just a similar subject)? If yes, copy the "
                        f"exact sentence about it.", RelevanceCheck, purpose="guard_relevance")
        except LLMError:
            return None
        if r.mentions_topic and len(r.sentence.split()) >= MIN_QUOTE_WORDS and \
                quote_in_text(r.sentence, text):
            return r.sentence.strip()
        return None

    tool_text = tool_vocabulary(corpus)

    def confirm_tool(tool: str) -> bool:
        """Narrow yes/no second opinion, used only when the tool looks unrelated."""
        try:
            r = llm.ask(f"Tool: {tool}\nWhat it can do: {tool_text[tool]}\n\nTopic: {topic}\n\n"
                        f"Can this tool, by itself, provide the information for this topic?",
                        ToolCheck, purpose="guard_tool")
        except LLMError:
            return False
        return r.can_provide

    return verify(topic, judgement, hits, has_csv, idf=index.bm25.idf, confirm=confirm,
                  tool_text=tool_text, confirm_tool=confirm_tool)


def tool_vocabulary(corpus: Corpus) -> dict[str, str]:
    """What each tool can talk about: its description, plus the CSV columns for csv_lookup."""
    vocab = {name: t.description for name, t in REGISTRY.items()}
    cols = [c for d in corpus.documents if d.info.kind == "csv" for c in (d.info.columns or [])]
    if cols:
        vocab["csv_lookup"] += " Table columns: " + ", ".join(cols)
    return vocab


def _topic_words(topic: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", topic.lower()) if w not in GENERIC and len(w) > 2]


def tool_matches_topic(topic: str, text: str) -> bool:
    """Cheap code test: does any specific topic word appear in the tool's vocabulary?"""
    tool_words = {w[:5] for w in re.findall(r"[a-z0-9]+", text.lower())}
    return any(w[:5] in tool_words for w in _topic_words(topic))


def key_term(topic: str, idf: dict[str, float]) -> str | None:
    """The most specific word of the topic that exists in the documents (highest IDF).

    'sewage discharge rules' -> 'sewage' (rarer than 'discharge'; 'rules' is generic).
    Words absent from the documents are ignored: the docs may use a synonym.
    """
    words = [w for w in re.findall(r"[a-z0-9]+", topic.lower())
             if w not in GENERIC and len(w) > 2 and w in idf]
    return max(words, key=lambda w: idf[w]) if words else None


def _mentions(term: str, text: str) -> bool:
    stem = term[:5] if len(term) > 5 else term  # plastic/plastics, discharge/discharges
    return stem in _norm(text)


def verify(topic: str, j: TopicJudgement, hits: list[Hit], has_csv: bool,
           idf: dict[str, float] | None = None,
           confirm: Callable[[list[str]], str | None] | None = None,
           tool_text: dict[str, str] | None = None,
           confirm_tool: Callable[[str], bool] | None = None) -> TopicCheck:
    """Turn the model's opinion into a checked verdict. Pure code, no model."""
    by_id = {h.chunk.id: h.chunk for h in hits}
    evidence, source_texts = [], []
    for q in j.quotes:
        chunk = by_id.get(q.chunk_id.strip("[] "))
        if chunk and len(q.quote.split()) >= MIN_QUOTE_WORDS and quote_in_text(q.quote, chunk.text):
            evidence.append(Evidence(doc=chunk.doc, page=chunk.page, quote=q.quote.strip()))
            source_texts.append(chunk.text)

    if j.status in ("covered", "partial"):
        if not evidence:
            return TopicCheck(topic=topic, status="not_covered", note=(
                f"Model said '{j.status}' but none of its quotes were found in the documents "
                f"(unverified claim, rejected). Model's reason: {j.reason}"))
        # the evidence must be ABOUT the topic. Cheap code test first: the topic's most specific
        # word should appear in the quoted passages. If it does not, that is only a suspicion:
        # a narrow yes/no second opinion (whose sentence is verified too) decides.
        term = key_term(topic, idf or {})
        if term and not any(_mentions(term, t) for t in source_texts):
            sentence = confirm(source_texts) if confirm else None
            if sentence is None:
                return TopicCheck(topic=topic, status="not_covered", evidence=evidence, note=(
                    f"Model said '{j.status}', but the quoted passages never mention '{term}' "
                    f"and a second check found nothing about the topic in them (off-topic "
                    f"evidence, rejected). Model's reason: {j.reason}"))
            evidence.append(Evidence(doc=evidence[0].doc, page=evidence[0].page, quote=sentence))
        status = j.status
        if status == "covered" and "not found" in j.answer_from_passages.lower():
            status = "partial"  # the model could not answer a real question from the passages
        note = j.reason + (f" Test question: {j.user_question} -> {j.answer_from_passages}"
                           if j.user_question else "")
        return TopicCheck(topic=topic, status=status, evidence=evidence, note=note.strip())

    if j.status == "tool":
        tool = (j.tool or "").strip()
        if tool not in REGISTRY:
            return TopicCheck(topic=topic, status="not_covered",
                              note=f"Model named tool '{tool}', which is not in the registry.")
        if tool == "csv_lookup" and not has_csv:
            return TopicCheck(topic=topic, status="not_covered",
                              note="Model chose csv_lookup but the folder has no CSV table.")
        # same pattern as quotes: cheap code test first, narrow second opinion if suspicious
        text = (tool_text or {}).get(tool, REGISTRY[tool].description)
        if not tool_matches_topic(topic, text) and not (confirm_tool and confirm_tool(tool)):
            return TopicCheck(topic=topic, status="not_covered", note=(
                f"Model said tool '{tool}' can provide this, but nothing in what that tool "
                f"offers matches the topic and a second check disagreed (rejected). "
                f"Model's reason: {j.reason}"))
        return TopicCheck(topic=topic, status="tool", tool=tool, note=j.reason)

    return TopicCheck(topic=topic, status="not_covered", note=j.reason)


def _norm(text: str) -> str:
    text = text.lower().replace("’", "'").replace("“", '"').replace("”", '"')
    text = re.sub(r"[^a-z0-9%.,;:'\"()\- ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def quote_in_text(quote: str, text: str) -> bool:
    """True if the quote appears in the text, allowing small extraction differences
    (line breaks, curly quotes, a few changed characters)."""
    q, t = _norm(quote), _norm(text)
    if not q:
        return False
    if q in t:
        return True
    m = SequenceMatcher(None, q, t, autojunk=False).find_longest_match(0, len(q), 0, len(t))
    if m.size / len(q) >= FUZZY_MIN:
        return True
    # one more chance: compare against the best window of the same length
    window = t[max(0, m.b - m.a): max(0, m.b - m.a) + len(q)]
    return SequenceMatcher(None, q, window, autojunk=False).ratio() >= FUZZY_MIN
