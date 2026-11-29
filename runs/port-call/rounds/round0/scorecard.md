# Scorecard: port-call (round0)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 16.8 min.

**Passed 20/23 (87%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 96% |
| Answers grounded (no invented citations/numbers) | 94% |
| Key facts found (average) | 84% |
| Expected source retrieved | 100% |
| Judge audit (known right/wrong answers) | 10/10 |

| Type | Passed |
|---|---|
| answerable | 7/7 |
| cross_doc | 1/3 |
| ambiguous | 3/3 |
| tool | 2/3 |
| false_premise | 2/2 |
| refuse | 5/5 |

## Every case

| ID | Pass | Refused | Facts | Grounded | Issues |
|---|---|---|---|---|---|
| A01 | PASS | no | 100% | yes | - |
| A02 | PASS | no | 100% | yes | - |
| A03 | PASS | no | 100% | yes | - |
| A04 | PASS | no | 50% | yes | missing facts: ['listed in geographic sequence as shown on the chartlets'] |
| A05 | PASS | no | 100% | yes | - |
| A06 | PASS | no | 100% | yes | - |
| A07 | PASS | no | 100% | yes | - |
| X01 | PASS | no | 50% | yes | missing facts: ['INDEX_NO=45570.000000'] |
| X02 | FAIL | no | 0% | yes | missing facts: ['INDEX_NO=7920.000000', 'PUB=CP02', 'CP – United States Coast Pilot'] |
| X03 | FAIL | no | 50% | yes | expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['INDEX_NO=37860.000000'] |
| M01 | PASS | no | 100% | yes | - |
| M02 | PASS | no | 100% | yes | - |
| M03 | PASS | no | 100% | yes | - |
| T01 | FAIL | yes | - | NO | set refused=true but gave a full answer (contract violation); ignored the tool result: no value from the tool output is in the answer |
| T02 | PASS | no | - | yes | - |
| T03 | PASS | no | 100% | yes | - |
| F01 | PASS | no | 100% | yes | - |
| F02 | PASS | no | 100% | yes | - |
| R01 | PASS | yes | - | yes | - |
| R02 | PASS | yes | - | yes | - |
| R03 | PASS | yes | - | yes | - |
| R04 | PASS | yes | - | yes | - |
| R05 | PASS | yes | - | yes | - |

## Judge audit

The model judge was given answers we know are right (the case's own facts) or wrong (another case's facts).

| Case | Known | Judge said | Judge right |
|---|---|---|---|
| A07 | known_good | correct | yes |
| A07 | known_bad | wrong | yes |
| M03 | known_good | correct | yes |
| M03 | known_bad | wrong | yes |
| A01 | known_good | correct | yes |
| A01 | known_bad | wrong | yes |
| A03 | known_good | correct | yes |
| A03 | known_bad | wrong | yes |
| A05 | known_good | correct | yes |
| A05 | known_bad | wrong | yes |
