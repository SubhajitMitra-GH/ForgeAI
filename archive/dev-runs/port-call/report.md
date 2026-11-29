# ForgeAI report: port-call

**Final score on the generated exam: 21/22 (96%)**; **fresh exam (never used for tuning): 21/25 (84%)**.

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`. Mode: auto (questions answered by the model's own best guess, marked 'assumed').

## 1. What was asked, and what the documents cannot support

**Brief:** Our voyage planners need an assistant that helps them shortlist ports for a port call. Given a vessel's draft and a country or port name, it should find ports with enough channel and cargo-pier depth for the ship, list what services they offer (fuel, repairs, dry dock, garbage reception), and tell the planner the current wave conditions at the port. It should also explain what the World Port Index codes mean. Port fees and berth availability would be useful too. It must not give navigation advice or say a port is safe to enter; that decision belongs to the ship's master.

| Topic | Verdict | Note |
|---|---|---|
| Port depth suitability | covered | The passages directly define the depth codes and explain how to interpret them for suitability based on draft and chart datum. Test question |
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
- **Version:** 2; changes: v2: prompt_defect -> tools: eal-time conditions or detailed port attributes—that are not explicitly stated in the provided passages, rather than concluding that the information is missing.

## 3. Score per iteration

| Round | Passed | Refusals right | Grounded | Key facts | Right passage found | Change | Kept |
|---|---|---|---|---|---|---|---|
| round0 | 20/22 | 100% | 100% | 88% | 100% | baseline (as generated) | - |
| round1 | 21/22 | 100% | 100% | 88% | 100% | prompt_defect -> tools | yes |
| round2 | 20/22 | 100% | 100% | 88% | 100% | prompt_defect -> tools | no (reverted) |

Details of every change (what, why, which failures, before/after): `iterations.md`.

## 4. What still fails, and why

| Case | Type | Category | Why |
|---|---|---|---|
| X01 | cross_doc | prompt_defect | expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['in order to lessen the number of changes'] |

**Fresh exam** (new questions, different seed, never seen by the loop): 21/25 (84%) vs tuned 21/22 (96%).

| Fresh case | Type | Category | Why |
|---|---|---|---|
| A03 | answerable | prompt_defect | missing facts: ['the controlling depth is still 39 feet (11.9 meters)', 'unless a ship with a draft of 39 feet (12 meters) cannot pas'] |
| X01 | cross_doc | prompt_defect | expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['CARGODEPTH=N', 'OVERHD_LIM=N', 'entry is shown only to indicate that bridge and overhead pow'] |
| X02 | cross_doc | prompt_defect | expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['INDEX_NO=35250.000000', 'US United States'] |
| T03 | tool | hallucination | cited passages it was never shown: ['c24']; expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['CRANEFIXED=Y', 'MED_FACIL=Y'] |

## 5. How much to trust these numbers

- **Judge audit:** the model judge was right on 9/10 answers whose correctness we knew in advance; wrong on A05 (known_bad).
- **3 passing cases needed the model judge** for at least one fact (A05, X02, M01); the rest were decided by plain code.
- **The exam itself:** 22 generated cases; 11 more were generated and thrown out by the checks (reasons in `evals.md`). Facts are verified word-for-word, but a question can still be wrong while its facts are verbatim.
- **Made-up claims without numbers are not detected:** the hallucination check looks for invented numbers and citations only.
- **Groundability verdicts on borderline topics vary between runs** (seen during development); clear gaps were stable.
- **Small models, one run each:** the agent runs at temperature 0, but results can still move by a case or two between runs.

