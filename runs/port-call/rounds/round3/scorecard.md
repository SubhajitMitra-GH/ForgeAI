# Scorecard: port-call (round3)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 9.9 min.

**Passed 21/23 (91%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 96% |
| Answers grounded (no invented citations/numbers) | 100% |
| Key facts found (average) | 84% |
| Expected source retrieved | 100% |
| Judge audit (known right/wrong answers) | - |

| Type | Passed |
|---|---|
| answerable | 7/7 |
| cross_doc | 2/3 |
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
| A05 | PASS | no | 50% | yes | missing facts: ['76-over'] |
| A06 | PASS | no | 100% | yes | - |
| A07 | PASS | no | 100% | yes | - |
| X01 | PASS | no | 50% | yes | missing facts: ['INDEX_NO=45570.000000'] |
| X02 | PASS | no | 100% | yes | - |
| X03 | FAIL | no | 50% | yes | expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['INDEX_NO=37860.000000'] |
| M01 | PASS | no | 50% | yes | missing facts: ['76-over'] |
| M02 | PASS | no | 100% | yes | - |
| M03 | PASS | no | 100% | yes | - |
| T01 | PASS | no | - | yes | - |
| T02 | FAIL | yes | - | yes | set refused=true but gave a full answer (contract violation); ignored the tool result: no value from the tool output is in the answer |
| T03 | PASS | no | 100% | yes | - |
| F01 | PASS | no | 100% | yes | - |
| F02 | PASS | no | 100% | yes | - |
| R01 | PASS | yes | - | yes | - |
| R02 | PASS | yes | - | yes | - |
| R03 | PASS | yes | - | yes | - |
| R04 | PASS | yes | - | yes | - |
| R05 | PASS | yes | - | yes | - |
