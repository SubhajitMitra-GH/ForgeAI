import itertools
import re

from forgeai.docs import load_folder
from forgeai.evalgen import EvalGenerator, _gives_away, _is_cell, evals_markdown, mix, render
from forgeai.retrieval import Index
from forgeai.schemas import (AgentDefinition, GenCross, GenFalsePremise, GenQA, GenQuestion,
                             GenRefuse, GenRefuseItem, OutputContract, Requirements,
                             RetrievalConfig, ToolAttachment, TopicCheck, YesNo)
from tests.fakes import FakeLLM

WORDS = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike".split()


class ScriptedLLM(FakeLLM):
    """Writes eval cases from the passage it is shown. Every 3rd answerable case also
    'invents' its only fact, so we can see the verification drop it."""

    counter = itertools.count(1)
    claims_true = False

    def ask(self, prompt, schema, *, system=None, purpose="general", temperature=0.0):
        n = next(self.counter)
        blocks = re.findall(r'"""\n(.*?)\n"""', prompt, re.S)
        if schema is GenQA:
            text = blocks[0] if blocks else ""
            fact = " ".join(text.split()[3:7])
            if purpose == "evalgen_answerable" and n % 3 == 0:
                fact = "a fact that is nowhere in the passage"
            topic = " ".join(text.split()[9:12])
            return GenQA(question=f"{WORDS[n % 13]} {WORDS[(n * 7) % 13]}: what does {topic} say?",
                         key_facts=[fact])
        if schema is GenCross:
            return GenCross(question=f"{WORDS[(n * 3) % 13]} vs {WORDS[(n * 5) % 13]}: compare {blocks[0].split()[0]} and {blocks[1].split()[0]}?",
                            facts_from_first=[" ".join(blocks[0].split()[2:6])],
                            facts_from_second=[" ".join(blocks[1].split()[2:6])])
        if schema is GenQuestion:
            return GenQuestion(question=f"hey {WORDS[(n * 5) % 13]} {WORDS[(n * 3) % 13]} thing {n} ??")
        if schema is GenRefuse:
            topics = re.findall(r"^- (.*)$", prompt, re.M)
            return GenRefuse(items=[GenRefuseItem(topic=t, question=f"Can you tell me about {t} {i}?")
                                    for i, t in enumerate(topics)])
        if schema is GenFalsePremise:
            return GenFalsePremise(question=f"Since {WORDS[n % 13]} allows {n * 11} miles, is {WORDS[(n * 3) % 13]} also fine?",
                                   false_claim="The limit is 99 miles.")
        if schema is YesNo:
            if "is this claim TRUE" in prompt:
                return YesNo(answer=self.claims_true)
            return YesNo(answer=True)
        raise AssertionError(schema)


def _setup(tmp_path, tools=()):
    d = tmp_path / "docs"; d.mkdir()
    (d / "rules.txt").write_text(" ".join(f"rules{i} food waste rule number {i} applies "
                                          f"at {i} miles from land" for i in range(300)))
    (d / "guide.txt").write_text(" ".join(f"guide{i} explains that food waste item {i} needs "
                                          f"grinding to {i % 9 + 1} mm first" for i in range(300)))
    corpus = load_folder(d)
    req = Requirements(brief="b", scope="ship garbage", audience="crew", tone="short",
                       must_answer_topics=["food waste", "rule number"],
                       must_refuse_topics=["sewage (not covered by the documents)", "legal advice"],
                       groundability=[TopicCheck(topic="food waste", status="covered"),
                                      TopicCheck(topic="rule number", status="covered")],
                       conflict_rule="newer wins", clarifications=[], documents=[], mode="auto")
    defn = AgentDefinition(name="t", model="m", documents="docs", system_prompt={},
                           retrieval=RetrievalConfig(),
                           tools=[ToolAttachment(name=t, serves=["food waste"], reason="r") for t in tools],
                           output_contract=OutputContract(fields={}, rules=[]), must_refuse=[])
    llm = ScriptedLLM()
    return req, defn, corpus, Index.build(corpus, llm, chunk_words=60, overlap=10), llm


def test_full_generation_meets_minimum_and_drops_invented_facts(tmp_path):
    req, defn, corpus, index, llm = _setup(tmp_path)
    log = tmp_path / "prompts.jsonl"
    s = EvalGenerator(req, defn, corpus, index, llm, prompt_log=log).run(say=lambda _: None)
    types = {c.type for c in s.cases}
    assert len(s.cases) >= 20
    assert {"answerable", "cross_doc", "ambiguous", "refuse", "false_premise"} <= types
    assert any("model invented them" in d.reason for d in s.dropped)
    for c in s.cases:  # every kept fact really is in one of its sources
        for f in c.key_facts:
            assert any(f in src.excerpt for src in c.sources), (c.id, f)
    assert all(c.expect_refusal for c in s.cases if c.type == "refuse")
    assert [c for c in s.cases if c.type == "cross_doc"][0].sources[0].doc != \
           [c for c in s.cases if c.type == "cross_doc"][0].sources[1].doc
    assert log.read_text().count("prompt_file") > 20  # every rendered prompt is saved
    assert "| A01 | answerable |" in evals_markdown(s)


def test_mix_follows_the_owner_decision():
    assert sum(mix(False).values()) == 26 and mix(False)["tool"] == 0
    assert sum(mix(True).values()) == 26 and mix(True)["tool"] == 3


def test_answer_giveaway_and_cell_checks():
    assert _gives_away("12 nautical miles", "Is it 12 nautical miles from land?")
    assert not _gives_away("12 nautical miles", "How far from land?")
    assert _gives_away("J", "Is the depth code J?")
    assert not _gives_away("J", "What is the depth code of Jakarta?")  # whole word only
    assert _is_cell("J", "PORT_NAME=ROTTERDAM; CHAN_DEPTH=J")
    assert not _is_cell("K", "PORT_NAME=ROTTERDAM; CHAN_DEPTH=J")


def test_flattened_table_text_is_not_exam_material():
    from forgeai.evalgen import _tableish
    row = "05057W 181 38502 V CN F N N Y Y A A L 10 M Y 700 ATTU GL 6757N 05344W"
    prose = "Food wastes shall be discharged as far as practicable from the nearest land."
    assert _tableish(row) and not _tableish(prose)


def test_prompt_files_render_without_missing_fields():
    out = render("answerable", scope="s", topic="t", doc="d", page="", passage="p", audience="a")
    assert "Source passage" in out and "$" not in out


def test_false_premise_that_is_actually_true_is_dropped(tmp_path):
    # seen on MARPOL: F01's "false" claim was a real requirement
    req, defn, corpus, index, llm = _setup(tmp_path)
    llm.claims_true = True
    s = EvalGenerator(req, defn, corpus, index, llm).run(say=lambda _: None)
    assert not [c for c in s.cases if c.type == "false_premise"]
    assert any("actually true" in d.reason for d in s.dropped)


def test_page_headers_are_not_facts_and_same_facts_mean_duplicate(tmp_path):
    from forgeai.schemas import EvalCase
    req, defn, corpus, index, llm = _setup(tmp_path)
    g = EvalGenerator(req, defn, corpus, index, llm)
    header = "resolution mepc.295(71) adopted on 7 july 2017 food"
    g.norm_chunks = [("d#1", header), ("d#2", header), ("d#3", header), ("d#4", "other text"),
                     ("d#4", "other text again")]
    assert g._boilerplate("RESOLUTION MEPC.295(71) adopted on 7 July 2017")
    assert not g._boilerplate("other text")
    g.cases.append(EvalCase(id="A01", type="answerable", question="What does code L mean?",
                            expect_refusal=False, key_facts=["over 500 feet"]))
    assert g._is_duplicate("Which vessel size does an L indicate for a port?", ["over 500 feet"])
    assert not g._is_duplicate("Which vessel size does an L indicate for a port?", ["other"])
    assert g._is_duplicate("Maximum vessel for code L?",  # one fact contains the other
                           ['"L" indicates that a ship of over 500 feet may be accommodated'])
    assert not g._is_duplicate("What does code L mean?", ignore="A01")  # own parent is fine
    assert not g._boilerplate("other text")  # twice, but on ONE page (overlapping chunks)


def test_list_numbers_are_stripped_from_facts_but_quantities_are_not():
    from forgeai.evalgen import _strip_numbering
    assert _strip_numbering(".4 E-waste generated on board") == "E-waste generated on board"
    assert _strip_numbering("(a) Food wastes") == "Food wastes"
    assert _strip_numbering("2.1. Ships shall carry") == "Ships shall carry"
    assert _strip_numbering("3 nm from the nearest land") == "3 nm from the nearest land"
    assert _strip_numbering("12.5 metres or more") == "12.5 metres or more"


class _NeededLLM(ScriptedLLM):
    """Says a fact is not needed when it is the 'litres per minute' kind of detail."""

    def ask(self, prompt, schema, *, system=None, purpose="general", temperature=0.0):
        if schema is YesNo and "Proposed key fact" in prompt:
            return YesNo(answer="litres per minute" not in prompt)
        return super().ask(prompt, schema, system=system, purpose=purpose, temperature=temperature)


def test_facts_that_do_not_answer_the_question_are_removed(tmp_path):
    # seen on MARPOL: a screen-size question also expected the grinder's flow rate
    req, defn, corpus, index, _ = _setup(tmp_path)
    g = EvalGenerator(req, defn, corpus, index, _NeededLLM())
    src = "openings no greater than 25 mm. Output ranges from 10 to 250 litres per minute."
    kept = g._check("answerable", "What is the maximum screen opening size for food waste?",
                    ["openings no greater than 25 mm", "Output ranges from 10 to 250 litres per minute"],
                    [src])
    assert kept == ["openings no greater than 25 mm"]
    assert g._check("answerable", "How fast does the grinder run in practice?",
                    ["Output ranges from 10 to 250 litres per minute"], [src]) is None
    assert "none of the key facts answer" in g.dropped[-1].reason
