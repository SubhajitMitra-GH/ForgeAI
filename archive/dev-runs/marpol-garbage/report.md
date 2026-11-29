# ForgeAI report: marpol-garbage

**Final score on the generated exam: 26/26 (100%)**; **fresh exam (never used for tuning): 19/26 (73%)**.

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`. Mode: auto (questions answered by the model's own best guess, marked 'assumed').

## 1. What was asked, and what the documents cannot support

**Brief:** I need an assistant for the officers and crew on our cargo ships that answers questions about what garbage can and cannot be discharged at sea under MARPOL Annex V: distances from land, special areas, food waste, cargo residues, plastics, and what goes in the Garbage Record Book and on placards. Crew often ask about sewage and grey water discharge at the same time, so it should cover those rules too. Answers should be short and practical, and say which regulation they come from. It must not give legal advice about fines, detentions or disputes with port authorities.

| Topic | Verdict | Note |
|---|---|---|
| garbage discharge distances | partial | The passages mention specific distance thresholds (e.g., >3 nm, >12 nm) for food waste but do not provide the corresponding distances for pl |
| special areas rules | covered | The passages explicitly list the special areas and provide specific distance rules for discharge outside them, covering the core of the topi |
| food waste disposal | covered | The passages explicitly define the discharge distances for both comminuted and unprocessed food waste under MARPOL Annex V. Test question: C |
| cargo residues handling | covered | The passages explicitly list the specific conditions required for discharging cargo residues in hold washing water. Test question: Under wha |
| plastics discharge limits | partial | The passages state that discharge is prohibited but do not provide specific distance limits or special area exceptions for plastics, which a |
| sewage discharge rules | not covered | The provided passages detail garbage discharge rules (food waste, plastics, cargo residues) but do not contain any information regarding sew |
| grey water discharge | not covered | The passages explicitly define grey water as not being garbage under MARPOL Annex V (c67), but do not provide the specific discharge rules o |
| Garbage Record Book entries | covered | The passages explicitly list the required data fields (date, time, position, category, amount) for Garbage Record Book entries. Test questio |
| discharge placard requirements | covered | The passages explicitly detail the dimensions, material, placement locations, and language requirements for discharge placards. Test questio |

**Flagged at the requirements stage, so the agent refuses them instead of guessing:** sewage discharge rules, grey water discharge.

## 2. The generated agent (`agent.yaml`)

- **Tools:** none: every topic is answerable from the documents
- **Retrieval:** 180-word chunks, overlap 40, top 5 passages. Medium text collection (19792 words): ~180-word chunks (about one rule or paragraph) with 40-word overlap, 5 passages per question.
- **Prompt sections:** role, scope, grounding, citations, refusals, partly_covered, conflicts, style, answer_format
- **Version:** 1

## 3. Score per iteration

| Round | Passed | Refusals right | Grounded | Key facts | Right passage found | Change | Kept |
|---|---|---|---|---|---|---|---|
| round0 | 26/26 | 100% | 100% | 84% | 95% | baseline (as generated) | - |

Details of every change (what, why, which failures, before/after): `iterations.md`.

The loop made no change: every case passed in round 0. A perfect score is a reason for suspicion, not celebration: it may mean the generated exam is too easy for this agent. The fresh-exam check below is the counter-test.

## 4. What still fails, and why

Nothing fails on the tuned exam. See section 5 for why that is not the whole story.

**Fresh exam** (new questions, different seed, never seen by the loop): 19/26 (73%) vs tuned 26/26 (100%).

| Fresh case | Type | Category | Why |
|---|---|---|---|
| A02 | answerable | retrieval_miss | missing facts: ['Ships operating primarily in special areas, Arctic waters or', 'These ships should choose between storage of either compacte'] |
| A03 | answerable | prompt_defect | missing facts: ['The type and capacity of equipment for treatment and final d', 'a measure of the time required to complete the process', 'primary means for ensuring that ultimate disposal of the gar' |
| A07 | answerable | prompt_defect | missing facts: ['.1 The Mediterranean Sea area means the Mediterranean Sea pr', 'Special area means a sea area where for recognized technical'] |
| A13 | answerable | prompt_defect | missing facts: ['.2 Solid bulk cargoes as defined in regulation VI/1-1.2 of t'] |
| X01 | cross_doc | prompt_defect | agent error: [agent_answer] no valid answer after 3 tries: 1 validation error for AgentAnswer
refused
  Field required [type=missing, input_value={'answer': "Regul |
| F02 | false_premise | wrong_refusal | refused a question the documents can answer (wrong refusal); missing facts: ['made of durable material', 'fixed in conspicuous and prominent places']; did not correct the false claim: The garbage disc |
| R02 | refuse | prompt_defect | should have refused but answered |

## 5. How much to trust these numbers

- **Judge audit:** the model judge was right on 10/10 answers whose correctness we knew in advance.
- **6 passing cases needed the model judge** for at least one fact (A06, A07, A09, X01, X02, X03); the rest were decided by plain code.
- **The exam itself:** 26 generated cases; 2 more were generated and thrown out by the checks (reasons in `evals.md`). Facts are verified word-for-word, but a question can still be wrong while its facts are verbatim.
- **Made-up claims without numbers are not detected:** the hallucination check looks for invented numbers and citations only.
- **Groundability verdicts on borderline topics vary between runs** (seen during development); clear gaps were stable.
- **Small models, one run each:** the agent runs at temperature 0, but results can still move by a case or two between runs.

