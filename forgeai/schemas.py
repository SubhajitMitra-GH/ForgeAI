"""Data shapes shared across ForgeAI. Everything written to disk is one of these."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# ---------------------------------------------------------------- documents


class DocInfo(BaseModel):
    """What the loader learned about one file in the folder."""

    name: str
    kind: Literal["pdf", "csv", "text", "docx"]
    pages: int | None = None
    words: int = 0
    rows: int | None = None
    columns: list[str] | None = None
    date: str | None = None  # ISO date found in the document text, used for "newer wins"
    date_evidence: str | None = None  # the exact text the date came from


class SkippedFile(BaseModel):
    name: str
    reason: str


# ---------------------------------------------------------------- model outputs (intake)


class Slot(BaseModel):
    value: str = Field(description="what the brief says, or your best guess")
    status: Literal["stated", "inferred", "missing"] = Field(
        description="stated = brief says it directly; inferred = you guessed; missing = no clue")


class BriefReading(BaseModel):
    """The model's first read of the brief (checklist of the PDF's required fields)."""

    scope: Slot
    audience: Slot
    tone: Slot
    must_answer_topics: list[str] = Field(
        description="each specific subject the assistant must answer, 2-6 words each")
    must_refuse_topics: list[str] = Field(description="subjects the brief says to refuse or avoid")


class Quote(BaseModel):
    chunk_id: str
    quote: str = Field(description="exact words copied from that passage")


class TopicJudgement(BaseModel):
    """The model's opinion on whether one topic is covered (checked by code afterwards).

    Field order matters: the model writes them in order, so it must first try to answer a
    real question from the passages before it is allowed to give a verdict.
    """

    user_question: str = Field(default="", description="a typical question a user would ask "
                                                       "about this topic")
    answer_from_passages: str = Field(default="", description="answer it using ONLY the "
                                      "passages, or write NOT FOUND")
    status: Literal["covered", "partial", "tool", "not_covered"] = Field(
        description="covered = passages give the information; partial = mentioned but key "
                    "details missing; tool = a listed tool can provide it; not_covered = neither")
    quotes: list[Quote] = Field(description="1-2 exact quotes proving coverage; empty if none")
    tool: str | None = Field(default=None, description="tool name if status is tool")
    reason: str = Field(description="one short sentence")


class RelevanceCheck(BaseModel):
    """Narrow second opinion: does this passage talk about the topic at all?"""

    mentions_topic: bool
    sentence: str = Field(default="", description="the exact sentence about the topic, or empty")


class ToolCheck(BaseModel):
    """Narrow second opinion: can this one tool really provide the topic?"""

    can_provide: bool
    reason: str = Field(description="one short sentence")


class FinalFields(BaseModel):
    scope: str
    audience: str
    tone: str
    must_answer_topics: list[str]
    must_refuse_topics: list[str]


# ---------------------------------------------------------------- requirements document


class Evidence(BaseModel):
    doc: str
    page: int | None = None
    quote: str


class TopicCheck(BaseModel):
    """Final, code-verified verdict on one requested topic (the groundability guard)."""

    topic: str
    status: Literal["covered", "partial", "tool", "not_covered"]
    evidence: list[Evidence] = []
    tool: str | None = None
    note: str = ""


class Clarification(BaseModel):
    question: str
    answer: str
    source: Literal["requester", "assumed"]  # assumed = unattended mode, model's best guess


class Requirements(BaseModel):
    brief: str
    scope: str
    audience: str
    tone: str
    must_answer_topics: list[str]
    must_refuse_topics: list[str]
    groundability: list[TopicCheck]
    conflict_rule: str
    clarifications: list[Clarification]
    documents: list[DocInfo]
    skipped_files: list[SkippedFile] = []
    mode: Literal["interactive", "auto"]
    # human checkpoint (PDF stretch goal): the requester approves or edits before generation
    review: Literal["approved", "edited", "not_reviewed"] = "not_reviewed"
    review_notes: list[str] = []  # what the requester changed, and what code changed back


# ---------------------------------------------------------------- model outputs (generator)


class PromptParts(BaseModel):
    """The parts of the system prompt the model writes (the safety parts are fixed code)."""

    role: str = Field(description="1-2 sentences: who the assistant is and who it serves")
    scope: str = Field(description="2-4 sentences: what it covers, listing the must-answer topics")
    style: str = Field(description="1-3 sentences: tone, answer length and format")


class ToolChoice(BaseModel):
    name: str
    serves_topic: str = Field(description="the must-answer topic this tool is needed for")
    reason: str = Field(description="one short sentence")


class ToolPlan(BaseModel):
    tools: list[ToolChoice] = Field(description="only tools that are really needed; "
                                                "an empty list is fine")


# ---------------------------------------------------------------- agent definition (agent.yaml)


class ToolAttachment(BaseModel):
    name: str
    serves: list[str]  # must-answer topics this tool exists for (the "trace")
    reason: str


class RetrievalConfig(BaseModel):
    chunk_words: int = 180
    overlap: int = 40
    top_k: int = 5
    why: str = ""


class OutputContract(BaseModel):
    format: str = "json"
    fields: dict[str, str]
    max_answer_words: int = 150
    rules: list[str]


class AgentDefinition(BaseModel):
    name: str
    version: int = 1
    model: str
    documents: str  # document folder, relative to the agent.yaml file
    system_prompt: dict[str, str]  # named sections, in order; Phase 5 edits one at a time
    retrieval: RetrievalConfig
    tools: list[ToolAttachment]
    output_contract: OutputContract
    must_refuse: list[str]
    changelog: list[str] = []


# ---------------------------------------------------------------- generated agent at runtime


class AgentAnswer(BaseModel):
    """What a generated agent WITHOUT tools returns (its output contract)."""

    answer: str
    citations: list[str] = Field(default=[], description="ids of the passages used, like c12")
    # default: the 4b sometimes omits this field; seen as a crash on the MARPOL fresh exam (X01)
    refused: bool = Field(default=False, description="true if you decline to answer")


class AgentStep(BaseModel):
    """What a generated agent WITH tools returns at each step."""

    action: Literal["use_tool", "answer"]
    tool_name: str = Field(default="", description="tool to use, if action is use_tool")
    tool_input: str = Field(default="", description="input for the tool, if action is use_tool")
    answer: str = Field(default="", description="final answer, if action is answer")
    citations: list[str] = Field(default=[], description="ids of passages used (like c12) "
                                 "and tool:NAME for tool results")
    refused: bool = Field(default=False, description="true if you decline to answer")


class Source(BaseModel):
    id: str
    doc: str
    page: int | None = None


class ToolCall(BaseModel):
    tool: str
    input: str
    output: str


class AgentResult(BaseModel):
    """One question answered by a generated agent, with everything needed to judge it."""

    question: str
    answer: str
    refused: bool
    sources: list[Source] = []  # cited passages, resolved by code
    invalid_citations: list[str] = []  # cited ids the agent was never shown
    retrieved: list[Source] = []  # what search returned (for "retrieval miss" diagnosis)
    tool_calls: list[ToolCall] = []
    error: str = ""
    seconds: float = 0.0


# ---------------------------------------------------------------- eval set (Phase 3)

CaseType = Literal["answerable", "cross_doc", "ambiguous", "refuse", "tool", "false_premise"]


class GenQA(BaseModel):
    question: str
    key_facts: list[str] = Field(description="1-3 short phrases copied exactly from the source")


class GenCross(BaseModel):
    question: str
    facts_from_first: list[str] = Field(description="1-2 phrases copied exactly from passage 1")
    facts_from_second: list[str] = Field(description="1-2 phrases copied exactly from passage 2")


class GenQuestion(BaseModel):
    question: str


class GenRefuseItem(BaseModel):
    topic: str
    question: str


class GenRefuse(BaseModel):
    items: list[GenRefuseItem]


class GenFalsePremise(BaseModel):
    question: str
    false_claim: str = Field(description="the wrong claim, one short sentence")


class ExpectedSource(BaseModel):
    doc: str
    page: int | None = None
    excerpt: str = ""  # the passage text the case was generated from (for the judge)


class EvalCase(BaseModel):
    id: str
    type: CaseType
    question: str
    expect_refusal: bool
    topic: str = ""
    key_facts: list[str] = []  # exact phrases a correct answer must convey
    sources: list[ExpectedSource] = []
    expected_tools: list[str] = []
    tool_check: dict[str, list[float]] = {}  # e.g. {"weather_coords": [lat, lon]}
    false_claim: str = ""
    derived_from: str = ""  # base case id (ambiguous / false premise)
    prompt: str = ""  # which file in prompts/evalgen made it


class DroppedCase(BaseModel):
    type: CaseType
    question: str
    reason: str


class EvalSet(BaseModel):
    agent: str
    seed: int
    cases: list[EvalCase]
    dropped: list[DroppedCase] = []


class YesNo(BaseModel):
    """Narrow true/false second opinion used by the eval generator's checks."""

    answer: bool
    reason: str = Field(default="", description="one short sentence")


# ---------------------------------------------------------------- judge + scorecard (Phase 4)


class FactJudgement(BaseModel):
    fact_number: int
    conveyed: bool = Field(description="true if the answer gives this same information")
    quote: str = Field(default="", description="the exact words from the ANSWER that give it")


class JudgeVerdict(BaseModel):
    facts: list[FactJudgement] = []
    corrects_false_claim: bool = Field(default=False, description="only if a false claim is given: "
                                       "true if the answer rejects or corrects it")
    correction_quote: str = Field(default="", description="exact words from the ANSWER that "
                                  "correct the false claim")


class FactCheck(BaseModel):
    fact: str
    found: bool
    how: str  # exact / numbers / overlap / code / judge / judge_quote_not_in_answer / missing


class CaseScore(BaseModel):
    id: str
    type: str
    question: str
    answer: str
    passed: bool
    expect_refusal: bool
    refused: bool  # flag OR an answer that says the documents do not cover it
    facts: list[FactCheck] = []
    fact_ratio: float | None = None
    grounded: bool = True
    invalid_citations: list[str] = []
    ungrounded_numbers: list[str] = []
    retrieval_hit: bool | None = None  # was an expected source among the retrieved passages?
    tools_called: list[str] = []
    tools_ok: bool | None = None
    premise_corrected: bool | None = None
    too_long: bool = False
    error: str = ""
    issues: list[str] = []
    seconds: float = 0.0


class AuditItem(BaseModel):
    case_id: str
    kind: Literal["known_good", "known_bad"]
    judge_said_correct: bool
    judge_right: bool


class Scorecard(BaseModel):
    agent: str
    label: str
    agent_model: str
    judge_model: str
    total: int
    passed: int
    pass_rate: float
    by_type: dict[str, list[int]]  # type -> [passed, total]
    refusal_accuracy: float
    grounded_rate: float
    mean_fact_ratio: float
    retrieval_hit_rate: float | None
    judge_audit: list[AuditItem] = []
    judge_audit_accuracy: float | None = None
    cases: list[CaseScore]
    minutes: float = 0.0


# ---------------------------------------------------------------- optimizer (Phase 5)


class RuleFix(BaseModel):
    rule: str = Field(description="ONE general rule, 1-2 sentences, no names or numbers from "
                                  "the examples")


class Change(BaseModel):
    iteration: int
    category: str
    target: str  # prompt section name or "retrieval"
    before: str
    after: str
    reason: str
    addressed: list[str]  # failing case ids this fix was aimed at
    score_before: int
    score_after: int | None = None
    total: int
    kept: bool = False
    fixed: list[str] = []  # addressed cases that now pass
    regressions: list[str] = []  # cases that passed before and fail now
    note: str = ""
