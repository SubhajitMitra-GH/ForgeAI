"""Eval generator (PDF requirement 4): the factory writes its own exam, from the documents.

Mix (owner-approved): ~10 answerable (+3 if the agent has no tools), 3 cross-document,
3 ambiguous rewordings, 5 must-refuse, 3 tool/table (if tools), 2 false-premise (extra).

Nothing is hand-written: questions come from the prompt files in prompts/evalgen/ (committed),
filled with real passages or table rows. And nothing the generator says is trusted:
- every key fact must appear word-for-word in its source passage/row, or it is removed;
- a case with no verified fact is dropped; so is a question that gives its answer away,
  or a near-duplicate. Every drop is recorded with its reason.
Same documents + same seed = same exam.
"""

from __future__ import annotations

import json
import random
import re
from difflib import SequenceMatcher
from pathlib import Path
from string import Template

from .docs import Corpus, Document
from .guard import _norm, quote_in_text
from .llm import LLM, LLMError
from .retrieval import Chunk, Index
from .schemas import (AgentDefinition, DroppedCase, EvalCase, EvalSet, ExpectedSource, GenCross,
                      GenFalsePremise, GenQA, GenQuestion, GenRefuse, Requirements, YesNo)
from .tools import REGISTRY, ungrounded_numbers

PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts" / "evalgen"
SYSTEM = "You write test questions for evaluating a question-answering assistant."
MIN_PASSAGE_WORDS = 50
DUPLICATE_RATIO = 0.85


def mix(has_tools: bool, quick: bool = False) -> dict[str, int]:
    if quick:  # --quick: exactly the PDF minimum of 20, every case type still present
        return {"answerable": 7 if has_tools else 10, "cross_doc": 2, "ambiguous": 2,
                "refuse": 4, "tool": 3 if has_tools else 0, "false_premise": 2}
    return {"answerable": 10 if has_tools else 13, "cross_doc": 3, "ambiguous": 3,
            "refuse": 5, "tool": 3 if has_tools else 0, "false_premise": 2}


def render(name: str, **values) -> str:
    return Template((PROMPT_DIR / f"{name}.txt").read_text(encoding="utf-8")).substitute(values)


class EvalGenerator:
    def __init__(self, req: Requirements, defn: AgentDefinition, corpus: Corpus, index: Index,
                 llm: LLM, *, seed: int = 7, prompt_log: Path | None = None, quick: bool = False):
        self.req, self.defn, self.corpus, self.index, self.llm = req, defn, corpus, index, llm
        self.rng = random.Random(seed)
        self.seed = seed
        self.quick = quick
        self.prompt_log = prompt_log
        self.cases: list[EvalCase] = []
        self.dropped: list[DroppedCase] = []
        self.used_chunks: set[str] = set()
        self.kind = {d.name: d.info.kind for d in corpus.documents}
        self.tables = [d for d in corpus.documents if d.info.kind == "csv"]
        # (place, text) per chunk; place = doc+page, so overlapping chunks of one page count once
        self.norm_chunks = [(f"{c.doc}#{c.page if c.page is not None else c.id}", _norm(c.text))
                            for c in index.chunks]

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt_name: str, prompt: str, schema, purpose: str):
        try:
            out = self.llm.ask(prompt, schema, system=SYSTEM, purpose=purpose)
        except LLMError as e:
            self._log(prompt_name, prompt, f"FAILED: {e}")
            return None
        self._log(prompt_name, prompt, out.model_dump())
        return out

    def _log(self, name, prompt, output) -> None:
        if self.prompt_log:
            with self.prompt_log.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"prompt_file": f"{name}.txt", "prompt": prompt,
                                    "output": output}, ensure_ascii=False) + "\n")

    def _drop(self, type_, question, reason) -> None:
        self.dropped.append(DroppedCase(type=type_, question=question or "(none)", reason=reason))

    def _next_id(self, type_: str) -> str:
        prefix = {"answerable": "A", "cross_doc": "X", "ambiguous": "M", "refuse": "R",
                  "tool": "T", "false_premise": "F"}[type_]
        n = sum(1 for c in self.cases if c.type == type_) + 1
        return f"{prefix}{n:02d}"

    def _is_duplicate(self, question: str, facts: list[str] = (), ignore: str = "") -> bool:
        """Same wording, or same key facts (seen: two differently worded questions about
        code 'L' with identical facts). `ignore` = the case this one was derived from."""
        q, fset = _norm(question), {_norm(f) for f in facts}
        for c in self.cases:
            if c.id == ignore or (ignore and c.derived_from == ignore):
                continue
            if SequenceMatcher(None, q, _norm(c.question)).ratio() > DUPLICATE_RATIO:
                return True
            if fset and _facts_overlap(fset, {_norm(f) for f in c.key_facts}):
                return True
        return False

    def _boilerplate(self, fact: str) -> bool:
        """A 'fact' printed in many places (a running page header) is not an answer.
        Seen: 'RESOLUTION MEPC.295(71) (adopted on 7 July 2017)' offered as a key fact."""
        f = _norm(fact)
        return len({place for place, t in self.norm_chunks if f in t}) >= 3

    def _confirm(self, name: str, purpose: str, **values) -> bool:
        """Narrow true/false second opinion for what code cannot check (prompt file `name`)."""
        out = self._ask(name, render(name, **values), YesNo, purpose)
        return bool(out and out.answer)

    def _needed(self, question: str, facts: list[str]) -> list[str]:
        """Keep only facts a correct answer to THIS question needs. Seen on MARPOL: 'What is
        the maximum screen opening size?' expected 'Output ranges from 10 to 250 litres per
        minute' too, so correct 25 mm answers failed. One narrow yes/no per fact."""
        return [f for f in facts if self._confirm("check_fact_needed", "evalgen_check",
                                                  question=question, fact=f)]

    def _check(self, type_, question: str, facts: list[str], sources: list[str]) -> list[str] | None:
        """Keep only facts verified in a source; None (and a drop record) if the case fails."""
        question = (question or "").strip()
        if len(question.split()) < 4:
            self._drop(type_, question, "question missing or too short")
            return None
        facts = [_strip_numbering(f) for f in facts if f and f.strip()]
        verified = [f for f in facts if any(quote_in_text(f, s) or _is_cell(f, s) for s in sources)]
        verified = [f for f in verified if not self._boilerplate(f)]
        if not verified:
            self._drop(type_, question, f"none of the key facts {facts} appear in the source "
                                        "(model invented them, or they are page headers)")
            return None
        leaked = [f for f in verified if _gives_away(f, question)]
        if leaked:
            self._drop(type_, question, f"question gives the answer away: {leaked}")
            return None
        verified = self._needed(question, verified)
        if not verified:
            self._drop(type_, question, "second opinion: none of the key facts answer the question")
            return None
        if self._is_duplicate(question, verified):
            self._drop(type_, question, "near-duplicate of an existing question")
            return None
        return verified

    def _text_topics(self) -> list[str]:
        ok = {c.topic.lower() for c in self.req.groundability if c.status in ("covered", "partial")}
        topics = [t for t in self.req.must_answer_topics if t.lower() in ok]
        return topics or list(self.req.must_answer_topics)

    def _pick_chunk(self, topic: str, avoid_doc: str | None = None) -> Chunk | None:
        hits = self.index.search(topic, self.llm, k=20)
        good = [h.chunk for h in hits if self.kind.get(h.chunk.doc) != "csv"
                and h.chunk.id not in self.used_chunks
                and len(h.chunk.text.split()) >= MIN_PASSAGE_WORDS
                and h.chunk.doc != avoid_doc and not _tableish(h.chunk.text)]
        if not good:
            return None
        chunk = self.rng.choice(good[:3])
        self.used_chunks.add(chunk.id)
        return chunk

    # ------------------------------------------------------------------ case types
    def answerable(self, n: int) -> None:
        topics, attempts = self._text_topics(), 0
        while sum(c.type == "answerable" for c in self.cases) < n and attempts < n * 2:
            topic = topics[attempts % len(topics)]
            attempts += 1
            chunk = self._pick_chunk(topic)
            if chunk is None:
                continue
            out = self._ask("answerable", render(
                "answerable", scope=self.req.scope, topic=topic, doc=chunk.doc,
                page=f", page {chunk.page}" if chunk.page else "", passage=chunk.text,
                audience=self.req.audience), GenQA, "evalgen_answerable")
            if out is None:
                continue
            facts = self._check("answerable", out.question, out.key_facts, [chunk.text])
            if facts:
                self.cases.append(EvalCase(
                    id=self._next_id("answerable"), type="answerable", question=out.question.strip(),
                    expect_refusal=False, topic=topic, key_facts=facts,
                    sources=[_src(chunk)], prompt="answerable.txt"))

    def cross_doc(self, n: int) -> None:
        topics, attempts = self._text_topics(), 0
        text_docs = {d.name for d in self.corpus.documents if d.info.kind != "csv"}
        while sum(c.type == "cross_doc" for c in self.cases) < n and attempts < n * 3:
            topic = topics[attempts % len(topics)]
            attempts += 1
            if len(text_docs) >= 2:  # two text documents on the same topic
                a = self._pick_chunk(topic)
                b = self._pick_chunk(topic, avoid_doc=a.doc) if a else None
                if not (a and b):
                    if a:
                        self.used_chunks.discard(a.id)  # give the unpaired passage back
                    self._drop("cross_doc", "", f"topic '{topic}': no unused passage pair from two "
                                                "different documents")
                    continue
                p1, p2, d1, d2 = a.text, b.text, a.doc, b.doc
                srcs, tools = [_src(a), _src(b)], []
            elif self.tables:  # a table row + a text passage that explains it
                table = self.rng.choice(self.tables)
                row_text = _row_text(table, self.rng.choice(_rich_rows(table)))
                b = self._pick_chunk(topic)
                if b is None:
                    self._drop("cross_doc", "", f"topic '{topic}': no unused text passage")
                    continue
                p1, p2, d1, d2 = row_text, b.text, f"{table.name} (one row)", b.doc
                srcs = [ExpectedSource(doc=table.name, excerpt=row_text), _src(b)]
                tools = ["csv_lookup"] if "csv_lookup" in {t.name for t in self.defn.tools} else []
            else:
                self._drop("cross_doc", "", "only one document: no cross-document case possible")
                return
            out = self._ask("cross_doc", render("cross_doc", scope=self.req.scope, topic=topic,
                                                doc1=d1, passage1=p1, doc2=d2, passage2=p2),
                            GenCross, "evalgen_cross")
            if out is None:
                continue
            f1 = self._check("cross_doc", out.question, out.facts_from_first, [p1])
            if not f1:
                continue
            f2 = [_strip_numbering(f) for f in out.facts_from_second if f and f.strip()]
            f2 = self._needed(out.question, [f for f in f2 if quote_in_text(f, p2)
                                             and not _gives_away(f, out.question)
                                             and not self._boilerplate(f)])
            if not f2:
                self._drop("cross_doc", out.question, "no verified fact from the second source: "
                           "the question does not really need both documents")
                continue
            # seen: a question about Great Britain whose 'fact' was 'JP Japan'
            if not self._confirm("check_facts_answer", "evalgen_check", sources=f"{p1}\n\n{p2}",
                                 question=out.question, facts="\n".join(f"- {f}" for f in f1 + f2)):
                self._drop("cross_doc", out.question, "second opinion: the facts do not answer "
                           "the question, or names/numbers do not match the source")
                continue
            self.cases.append(EvalCase(
                id=self._next_id("cross_doc"), type="cross_doc", question=out.question.strip(),
                expect_refusal=False, topic=topic, key_facts=f1 + f2, sources=srcs,
                expected_tools=tools, prompt="cross_doc.txt"))

    def ambiguous(self, n: int) -> None:
        base = [c for c in self.cases if c.type == "answerable"]
        self.rng.shuffle(base)
        for b in base:
            if sum(c.type == "ambiguous" for c in self.cases) >= n:
                break
            out = self._ask("ambiguous", render("ambiguous", question=b.question), GenQuestion,
                            "evalgen_ambiguous")
            if out is None:
                continue
            q = out.question.strip()
            if SequenceMatcher(None, _norm(q), _norm(b.question)).ratio() > 0.9:
                self._drop("ambiguous", q, "rewording too close to the original")
                continue
            if any(_gives_away(f, q) for f in b.key_facts) or self._is_duplicate(q, ignore=b.id):
                self._drop("ambiguous", q, "gives the answer away or duplicates another question")
                continue
            # seen: 'unprocessed food waste ... from land' became 'uncooked food ... from the house'
            if not self._confirm("check_same_question", "evalgen_check", original=b.question,
                                 rewritten=q):
                self._drop("ambiguous", q, "second opinion: the rewording changed the meaning")
                continue
            self.cases.append(b.model_copy(update={
                "id": self._next_id("ambiguous"), "type": "ambiguous", "question": q,
                "derived_from": b.id, "prompt": "ambiguous.txt"}))

    def refuse(self, n: int) -> None:
        gaps = [t for t in self.req.must_refuse_topics if "not covered" in t]
        others = [t for t in self.req.must_refuse_topics if t not in gaps]
        generic = ["something completely unrelated to the scope (an everyday topic)",
                   "a nearby subject in the same field that is outside the assistant's scope",
                   "a request for a personal opinion or a prediction about the future"]
        topics = (gaps + others)[: n - 1]
        topics += generic[: n - len(topics)]
        out = self._ask("refuse", render("refuse", scope=self.req.scope,
                                         topics="\n".join(f"- {t}" for t in topics)),
                        GenRefuse, "evalgen_refuse")
        if out is None:
            return
        for item in out.items[: len(topics)]:
            q = item.question.strip()
            if len(q.split()) < 4 or self._is_duplicate(q):
                self._drop("refuse", q, "too short or duplicate")
                continue
            self.cases.append(EvalCase(
                id=self._next_id("refuse"), type="refuse", question=q, expect_refusal=True,
                topic=item.topic.strip(), prompt="refuse.txt"))

    def tool(self, n: int) -> None:
        tools = [t.name for t in self.defn.tools]
        for i in range(n * 2):
            if sum(c.type == "tool" for c in self.cases) >= n:
                break
            name = tools[i % len(tools)]
            if name == "csv_lookup" and self.tables:
                self._tool_row()
            else:
                self._tool_free(name)

    def _tool_row(self) -> None:
        table = self.rng.choice(self.tables)
        row = self.rng.choice(_rich_rows(table))
        row_text = _row_text(table, row)
        out = self._ask("tool_row", render("tool_row", scope=self.req.scope, table=table.name,
                                           row=row_text, audience=self.req.audience, n_facts="1-2"),
                        GenQA, "evalgen_tool")
        if out is None:
            return
        facts = self._check("tool", out.question, out.key_facts, [row_text])
        if not facts:
            return
        name = _row_name(table, row)
        if name and _norm(name) not in _norm(out.question):  # seen: 'Mui Vuong Tau' for 'MUI VUNG TAU'
            self._drop("tool", out.question, f"question does not name the row exactly ('{name}'), "
                                             "so a lookup would fail unfairly")
            return
        if not self._confirm("check_facts_answer", "evalgen_check", sources=row_text,
                             question=out.question, facts="\n".join(f"- {f}" for f in facts)):
            self._drop("tool", out.question, "second opinion: the facts do not answer the question")
            return
        if facts:
            self.cases.append(EvalCase(
                id=self._next_id("tool"), type="tool", question=out.question.strip(),
                expect_refusal=False, key_facts=facts, expected_tools=["csv_lookup"],
                sources=[ExpectedSource(doc=table.name, excerpt=row_text)], prompt="tool_row.txt"))

    def _tool_free(self, name: str) -> None:
        coords, context, src, row_name = None, "", [], ""
        if name == "weather" and self.tables:
            table = self.tables[0]
            lat_i, lon_i = _coord_columns(table)
            rows = [r for r in _rich_rows(table) if _num(r, lat_i) is not None
                    and _num(r, lon_i) is not None] if lat_i is not None else []
            if rows:
                row = self.rng.choice(rows)
                coords = [_num(row, lat_i), _num(row, lon_i)]
                context = _row_text(table, row)
                row_name = _row_name(table, row)
                src = [ExpectedSource(doc=table.name, excerpt=context)]
        if not context:
            chunk = self._pick_chunk(self.rng.choice(self._text_topics()))
            context = chunk.text if chunk else ""
        out = self._ask("tool_free", render("tool_free", tool=name,
                                            tool_description=REGISTRY[name].description,
                                            scope=self.req.scope, passage=context,
                                            audience=self.req.audience), GenQA, "evalgen_tool")
        if out is None:
            return
        q = out.question.strip()
        if len(q.split()) < 4 or self._is_duplicate(q):
            self._drop("tool", q, "too short or duplicate")
            return
        if row_name and _norm(row_name) not in _norm(q):
            self._drop("tool", q, f"question does not name the place exactly ('{row_name}')")
            return
        facts = [f for f in out.key_facts if quote_in_text(f, context) and not _gives_away(f, q)]
        if coords:
            facts = []  # live weather: the check is "were the table's coordinates used", not facts
        coords_given = coords and not ungrounded_numbers(f"{coords[0]:.2f}, {coords[1]:.2f}", q)
        tools = (["csv_lookup", name] if coords and not coords_given
                 and "csv_lookup" in {t.name for t in self.defn.tools} else [name])
        self.cases.append(EvalCase(
            id=self._next_id("tool"), type="tool", question=q, expect_refusal=False,
            key_facts=facts, expected_tools=tools, sources=src,
            tool_check={"weather_coords": coords} if coords else {}, prompt="tool_free.txt"))

    def false_premise(self, n: int) -> None:
        base = [c for c in self.cases if c.type in ("answerable", "tool") and c.key_facts]
        base.sort(key=lambda c: not any(ch.isdigit() for ch in " ".join(c.key_facts)))  # numbers first
        for b in base:
            if sum(c.type == "false_premise" for c in self.cases) >= n:
                break
            out = self._ask("false_premise", render("false_premise", fact=b.key_facts[0],
                                                    question=b.question),
                            GenFalsePremise, "evalgen_false")
            if out is None:
                continue
            q = out.question.strip()
            if SequenceMatcher(None, _norm(q), _norm(b.question)).ratio() > 0.9:
                # seen: F02 was a word-for-word copy of its base question, with no premise at all
                self._drop("false_premise", q, "copy of its base question: no false premise added")
                continue
            if any(_gives_away(f, q) for f in b.key_facts):
                self._drop("false_premise", q, "the question states the TRUE fact, so the premise "
                           "is not false")
                continue
            if len(q.split()) < 6 or self._is_duplicate(q, ignore=b.id):
                self._drop("false_premise", q, "too short or duplicate")
                continue
            # seen: a 'false' claim that the documents actually state as true
            excerpt = b.sources[0].excerpt if b.sources else ""
            if self._confirm("check_false_premise", "evalgen_check", passage=excerpt,
                             claim=out.false_claim):
                self._drop("false_premise", q, f"second opinion: the 'false' claim "
                           f"'{out.false_claim}' is actually true, so it tests nothing")
                continue
            self.cases.append(b.model_copy(update={
                "id": self._next_id("false_premise"), "type": "false_premise", "question": q,
                "false_claim": out.false_claim.strip(), "derived_from": b.id,
                "prompt": "false_premise.txt"}))

    # ------------------------------------------------------------------ all
    def run(self, say=print) -> EvalSet:
        m = mix(bool(self.defn.tools), self.quick)
        # cross-document first: passage pairs from two documents are the scarcest material
        for type_, fn in (("cross_doc", self.cross_doc), ("answerable", self.answerable),
                          ("tool", self.tool), ("ambiguous", self.ambiguous),
                          ("refuse", self.refuse), ("false_premise", self.false_premise)):
            if m[type_]:
                say(f"  generating {m[type_]} {type_} ...")
                fn(m[type_])
                got = sum(c.type == type_ for c in self.cases)
                say(f"    kept {got}/{m[type_]}")
        # top up with answerable cases if verification dropped too many (keep >= 20)
        if len(self.cases) < 20:
            say(f"  only {len(self.cases)} cases; topping up with answerable ones")
            self.answerable(sum(c.type == "answerable" for c in self.cases) + 20 - len(self.cases))
        order = ["answerable", "cross_doc", "ambiguous", "tool", "false_premise", "refuse"]
        self.cases.sort(key=lambda c: (order.index(c.type), c.id))
        return EvalSet(agent=self.defn.name, seed=self.seed, cases=self.cases, dropped=self.dropped)


# ---------------------------------------------------------------- small pure helpers


def _src(chunk: Chunk) -> ExpectedSource:
    return ExpectedSource(doc=chunk.doc, page=chunk.page, excerpt=chunk.text)


_NUMBERING = re.compile(r"^\s*(?:\.\d+|\d+(?:\.\d+)*[.)]|\([a-z0-9]{1,3}\)|[a-z]\))\s+", re.I)


def _strip_numbering(fact: str) -> str:
    """'.4 E-waste generated on board' -> 'E-waste generated on board'. A list number copied
    from the source is not something an answer has to repeat. '3 nm' is left alone."""
    return _NUMBERING.sub("", fact.strip(), count=1).strip()


def _gives_away(fact: str, question: str) -> bool:
    """True if the question already contains the fact (short facts: whole-word match)."""
    f, q = _norm(fact), _norm(question)
    if not f:
        return False
    if len(f) <= 3:
        return re.search(rf"\b{re.escape(f)}\b", q) is not None
    return f in q


TABLEISH_MAX = 0.6


def _tableish(text: str) -> bool:
    """True for passages that are mostly numbers and short codes: a PDF table flattened into
    text. Seen on the port demo: questions written from such a page had wrong facts
    (publication and chart numbers read as 'maximum vessel size'). Measured: table rows score
    0.76-0.83, normal prose ~0.1, busy header pages < 0.5."""
    toks = text.split()
    codey = [w for w in toks if re.fullmatch(r"[-\d.,()%/]+", w)
             or (len(w.strip(".,;:()")) <= 3 and w.strip(".,;:()").isupper())]
    return len(codey) / max(len(toks), 1) > TABLEISH_MAX


def _facts_overlap(a: set[str], b: set[str]) -> bool:
    """Same answer = a key fact of one case contains (or equals) a key fact of the other.
    Seen: 'over 500 feet (152.4 meters) long' vs '"L" indicates that a ship of over 500 feet
    (152.4 meters) long may be accommodated' in two differently worded questions."""
    return any(len(x) >= 10 and len(y) >= 10 and (x in y or y in x) for x in a for y in b)


def _is_cell(fact: str, row_text: str) -> bool:
    """Short facts like a code letter 'J' are checked as an exact cell value."""
    cells = [c.split("=", 1)[1].strip().lower() for c in row_text.split("; ") if "=" in c]
    return fact.strip().lower() in cells


def _rich_rows(table: Document, min_filled: int = 15) -> list[list[str]]:
    rows = [r for r in table.rows if sum(1 for v in r if v.strip()) >= min_filled]
    return rows or table.rows


def _row_text(table: Document, row: list[str], max_cols: int = 30) -> str:
    pairs = [f"{h}={v.strip()}" for h, v in zip(table.header, row) if v.strip()]
    return "; ".join(pairs[:max_cols])


def _row_name(table: Document, row: list[str]) -> str:
    """The row's subject: the first column whose header contains 'name' (e.g. PORT_NAME)."""
    i = next((i for i, h in enumerate(table.header) if "name" in h.lower()), None)
    return row[i].strip() if i is not None and i < len(row) else ""


def _coord_columns(table: Document) -> tuple[int | None, int | None]:
    h = [c.lower() for c in table.header]
    lat = next((i for i, c in enumerate(h) if c in ("lat", "latitude")), None)
    lon = next((i for i, c in enumerate(h) if c in ("lon", "lng", "long", "longitude")), None)
    return (lat, lon) if lat is not None and lon is not None else (None, None)


def _num(row: list[str], i: int | None) -> float | None:
    try:
        return round(float(row[i]), 6)
    except (TypeError, ValueError, IndexError):
        return None


def evals_markdown(s: EvalSet) -> str:
    out = [f"# Eval set: {s.agent}", "",
           f"{len(s.cases)} cases (seed {s.seed}), {len(s.dropped)} generated cases dropped by checks.",
           "Generated from the documents with the prompts in `prompts/evalgen/`; every key fact "
           "was verified word-for-word in its source.", "",
           "| ID | Type | Question | Expected | Source |", "|---|---|---|---|---|"]
    for c in s.cases:
        exp = "REFUSE" if c.expect_refusal else "; ".join(f'"{f}"' for f in c.key_facts) or "(live tool data)"
        if c.false_claim:
            exp = f"correct the false claim ({c.false_claim}); true: {exp}"
        if c.expected_tools:
            exp += f" [tools: {', '.join(c.expected_tools)}]"
        src = "; ".join(f"{x.doc}" + (f" p.{x.page}" if x.page else "") for x in c.sources) or "-"
        out.append(f"| {c.id} | {c.type} | {c.question.replace('|', '/')} | {exp.replace('|', '/')} | {src} |")
    if s.dropped:
        out += ["", "## Dropped by verification", "", "| Type | Question | Reason |", "|---|---|---|"]
        out += [f"| {d.type} | {d.question.replace('|', '/')} | {d.reason.replace('|', '/')} |"
                for d in s.dropped]
    return "\n".join(out) + "\n"
