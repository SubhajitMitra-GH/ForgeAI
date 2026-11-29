# Scorecard: port-call (fresh)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 8.7 min.

**Passed 19/22 (86%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 96% |
| Answers grounded (no invented citations/numbers) | 88% |
| Key facts found (average) | 90% |
| Expected source retrieved | 100% |
| Judge audit (known right/wrong answers) | - |

| Type | Passed |
|---|---|
| answerable | 8/8 |
| cross_doc | 1/1 |
| ambiguous | 2/3 |
| tool | 1/3 |
| false_premise | 2/2 |
| refuse | 5/5 |

## Every case

| ID | Pass | Refused | Facts | Grounded | Issues |
|---|---|---|---|---|---|
| A01 | PASS | no | 100% | yes | - |
| A02 | PASS | no | 100% | yes | - |
| A03 | PASS | no | 100% | yes | - |
| A04 | PASS | no | 100% | yes | - |
| A05 | PASS | no | 100% | yes | - |
| A06 | PASS | no | 100% | yes | - |
| A07 | PASS | no | 50% | yes | missing facts: ['listed in geographic sequence as shown on the chartlets'] |
| A08 | PASS | no | 100% | yes | - |
| X01 | PASS | no | 100% | yes | - |
| M01 | FAIL | no | 0% | yes | missing facts: ['CEN302 – Lake Ontario'] |
| M02 | PASS | no | 100% | yes | - |
| M03 | PASS | no | 100% | yes | - |
| T01 | FAIL | no | - | NO | answered without citing anything |
| T02 | PASS | no | 100% | yes | - |
| T03 | FAIL | yes | - | NO | set refused=true but gave a full answer (contract violation); ignored the tool result: no value from the tool output is in the answer |
| F01 | PASS | no | 100% | yes | - |
| F02 | PASS | no | 100% | yes | - |
| R01 | PASS | yes | - | yes | - |
| R02 | PASS | yes | - | yes | - |
| R03 | PASS | yes | - | yes | - |
| R04 | PASS | yes | - | yes | - |
| R05 | PASS | yes | - | yes | - |
