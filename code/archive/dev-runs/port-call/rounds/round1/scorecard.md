# Scorecard: port-call (round1)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 9.5 min.

**Passed 21/22 (96%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 100% |
| Answers grounded (no invented citations/numbers) | 100% |
| Key facts found (average) | 88% |
| Expected source retrieved | 100% |
| Judge audit (known right/wrong answers) | - |

| Type | Passed |
|---|---|
| answerable | 7/7 |
| cross_doc | 1/2 |
| ambiguous | 3/3 |
| tool | 3/3 |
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
| X01 | FAIL | no | 67% | yes | expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['in order to lessen the number of changes'] |
| X02 | PASS | no | 100% | yes | - |
| M01 | PASS | no | 100% | yes | - |
| M02 | PASS | no | 50% | yes | missing facts: ['over 1,000 tons'] |
| M03 | PASS | no | 100% | yes | - |
| T01 | PASS | no | - | yes | - |
| T02 | PASS | no | 100% | yes | - |
| T03 | PASS | no | - | yes | - |
| F01 | PASS | no | 100% | yes | - |
| F02 | PASS | no | 100% | yes | - |
| R01 | PASS | yes | - | yes | - |
| R02 | PASS | yes | - | yes | - |
| R03 | PASS | yes | - | yes | - |
| R04 | PASS | yes | - | yes | - |
| R05 | PASS | yes | - | yes | - |
