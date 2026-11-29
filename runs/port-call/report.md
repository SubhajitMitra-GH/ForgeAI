# ForgeAI report: port-call

**Final score on the generated exam: 21/23 (91%)**; **fresh exam (never used for tuning): 19/22 (86%)**.

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`. Mode: auto (questions answered by the model's own best guess, marked 'assumed'). Requirements not reviewed by a person.

## 1. What was asked, and what the documents cannot support

**Brief:** Our voyage planners need an assistant that helps them shortlist ports for a port call. Given a vessel's draft and a country or port name, it should find ports with enough channel and cargo-pier depth for the ship, list what services they offer (fuel, repairs, dry dock, garbage reception), and tell the planner the current wave conditions at the port. It should also explain what the World Port Index codes mean. Port fees and berth availability would be useful too. It must not give navigation advice or say a port is safe to enter; that decision belongs to the ship's master.

| Topic | Verdict | Note |
|---|---|---|
| Port depth suitability | covered | The passages directly define the depth codes and explain how to interpret channel and cargo pier depths relative to vessel draft limitations |
| Available port services | partial | The passages define the codes for services but do not contain a data table or specific list of services available at named ports, making it  |
| Current wave conditions | tool | The passages describe static port data and code meanings but do not contain real-time or current wave condition data, which must be provided |
| World Port Index codes | partial | The passages mention that codes are used and provide a list of country codes, but do not contain the specific definitions or explanations fo |
| Port fees information | not covered | The passages describe the World Port Index data columns (services, repairs, pilotage, etc.) but do not contain any information regarding por |
| Berth availability status | not covered | Model said tool 'csv_lookup' can provide this, but nothing in what that tool offers matches the topic and a second check disagreed (rejected |

**Flagged at the requirements stage, so the agent refuses them instead of guessing:** Port fees information, Berth availability status.

## 2. The generated agent (`agent.yaml`)

- **Tools:** `weather` (for: Current wave conditions), `csv_lookup` (for: Port depth suitability, Available port services, World Port Index codes)
- **Retrieval:** 180-word chunks, overlap 40, top 5 passages. Medium text collection (3732 words): ~180-word chunks (about one rule or paragraph) with 40-word overlap, 5 passages per question.
- **Prompt sections:** role, scope, grounding, citations, refusals, partly_covered, conflicts, tools, style, answer_format
- **Version:** 2; changes: v2: prompt_defect -> tools: are not explicitly stated in the provided text, you must proactively use available lookup tools to search for and retrieve those missing facts before answering.

## 3. Score per iteration

| Round | Passed | Refusals right | Grounded | Key facts | Right passage found | Change | Kept |
|---|---|---|---|---|---|---|---|
| round0 | 20/23 | 96% | 94% | 84% | 100% | baseline (as generated) | - |
| round1 | 19/23 | 96% | 100% | 78% | 100% | prompt_defect -> style | no (reverted) |
| round2 | 19/23 | 96% | 100% | 78% | 100% | wrong_refusal -> refusals | no (reverted) |
| round3 | 21/23 | 96% | 100% | 84% | 100% | prompt_defect -> tools | yes |

Details of every change (what, why, which failures, before/after): `iterations.md`.

## 4. What still fails, and why

| Case | Type | Category | Why |
|---|---|---|---|
| X03 | cross_doc | prompt_defect | expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['INDEX_NO=37860.000000'] |
| T02 | tool | wrong_refusal | set refused=true but gave a full answer (contract violation); ignored the tool result: no value from the tool output is in the answer |

**Fresh exam** (new questions, different seed, never seen by the loop): 19/22 (86%) vs tuned 21/23 (91%).

| Fresh case | Type | Category | Why |
|---|---|---|---|
| M01 | ambiguous | prompt_defect | missing facts: ['CEN302 – Lake Ontario'] |
| T01 | tool | prompt_defect | answered without citing anything |
| T03 | tool | wrong_refusal | set refused=true but gave a full answer (contract violation); ignored the tool result: no value from the tool output is in the answer |

## 5. How much to trust these numbers

- **Judge audit:** the model judge was right on 10/10 answers whose correctness we knew in advance.
- **4 passing cases needed the model judge** for at least one fact (A03, A05, X02, M02); the rest were decided by plain code.
- **The exam itself:** 23 generated cases; 12 more were generated and thrown out by the checks (reasons in `evals.md`). Facts are verified word-for-word, but a question can still be wrong while its facts are verbatim.
- **Made-up claims without numbers are not detected:** the hallucination check looks for invented numbers and citations only.
- **Groundability verdicts on borderline topics vary between runs** (seen during development); clear gaps were stable.
- **Small models, one run each:** the agent runs at temperature 0, but results can still move by a case or two between runs.

