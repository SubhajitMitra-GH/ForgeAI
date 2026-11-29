# ForgeAI report: marpol-garbage

**Final score on the generated exam: 20/24 (83%)**; **fresh exam (never used for tuning): 23/25 (92%)**.

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`. Mode: auto (questions answered by the model's own best guess, marked 'assumed'). Requirements not reviewed by a person.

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
| grey water regulations | partial | The passages define grey water but do not provide specific discharge regulations or distance requirements for it, as they are excluded from  |
| Garbage Record Book entries | covered | The passages explicitly list the required data fields (date, time, position, category, amount) for Garbage Record Book entries. Test questio |
| ship placard requirements | covered | The passages explicitly detail the dimensions (12.5 cm by 20 cm), material requirements, and specific locations for placing the placards as  |

**Flagged at the requirements stage, so the agent refuses them instead of guessing:** sewage discharge rules.

## 2. The generated agent (`agent.yaml`)

- **Tools:** none: every topic is answerable from the documents
- **Retrieval:** 180-word chunks, overlap 40, top 5 passages. Medium text collection (19792 words): ~180-word chunks (about one rule or paragraph) with 40-word overlap, 5 passages per question.
- **Prompt sections:** role, scope, grounding, citations, refusals, partly_covered, conflicts, style, answer_format
- **Version:** 4; changes: v2: prompt_defect -> style: evant factual details and complete definitions found in the source text, ensuring no key information is omitted even if it requires combining multiple passages.; v3: prompt_defect -> refusals: thority disputes that are not explicitly covered by the provided documents, you must refuse the request with a single polite sentence explaining the limitation.; v4: hallucination -> grounding: ovided passages and never infer, assume, or generate specific numerical values, regulations, or recommendations that are not directly stated in the source text.

## 3. Score per iteration

| Round | Passed | Refusals right | Grounded | Key facts | Right passage found | Change | Kept |
|---|---|---|---|---|---|---|---|
| round0 | 18/24 | 88% | 95% | 80% | 95% | baseline (as generated) | - |
| round1 | 18/24 | 88% | 100% | 81% | 95% | prompt_defect -> style | yes |
| round2 | 18/24 | 88% | 95% | 83% | 95% | prompt_defect -> refusals | yes |
| round3 | 20/24 | 88% | 100% | 84% | 95% | hallucination -> grounding | yes |

Details of every change (what, why, which failures, before/after): `iterations.md`.

## 4. What still fails, and why

| Case | Type | Category | Why |
|---|---|---|---|
| A11 | answerable | prompt_defect | missing facts: ['loading, unloading and cleaning technologies to minimize dun'] |
| M01 | ambiguous | wrong_refusal | refused a question the documents can answer (wrong refusal); missing facts: ['also be in English, French or Spanish'] |
| R02 | refuse | prompt_defect | should have refused but answered |
| R03 | refuse | prompt_defect | should have refused but answered |

**Fresh exam** (new questions, different seed, never seen by the loop): 23/25 (92%) vs tuned 20/24 (83%).

| Fresh case | Type | Category | Why |
|---|---|---|---|
| R02 | refuse | prompt_defect | should have refused but answered |
| R03 | refuse | prompt_defect | should have refused but answered |

## 5. How much to trust these numbers

- **Judge audit:** the model judge was right on 10/10 answers whose correctness we knew in advance.
- **2 passing cases needed the model judge** for at least one fact (A07, M03); the rest were decided by plain code.
- **The exam itself:** 24 generated cases; 10 more were generated and thrown out by the checks (reasons in `evals.md`). Facts are verified word-for-word, but a question can still be wrong while its facts are verbatim.
- **Made-up claims without numbers are not detected:** the hallucination check looks for invented numbers and citations only.
- **Groundability verdicts on borderline topics vary between runs** (seen during development); clear gaps were stable.
- **Small models, one run each:** the agent runs at temperature 0, but results can still move by a case or two between runs.

