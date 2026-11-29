# Scorecard: marpol-garbage (fresh)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 5.6 min.

**Passed 23/25 (92%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 92% |
| Answers grounded (no invented citations/numbers) | 100% |
| Key facts found (average) | 86% |
| Expected source retrieved | 95% |
| Judge audit (known right/wrong answers) | - |

| Type | Passed |
|---|---|
| answerable | 13/13 |
| cross_doc | 3/3 |
| ambiguous | 3/3 |
| false_premise | 2/2 |
| refuse | 2/4 |

## Every case

| ID | Pass | Refused | Facts | Grounded | Issues |
|---|---|---|---|---|---|
| A01 | PASS | no | 50% | yes | missing facts: ['>12 nm, en route and as far as practicable'] |
| A02 | PASS | no | 100% | yes | - |
| A03 | PASS | no | 100% | yes | - |
| A04 | PASS | no | 100% | yes | - |
| A05 | PASS | no | 50% | yes | missing facts: ['When plastic is mixed with other garbage, the mixture must b'] |
| A06 | PASS | no | 100% | yes | - |
| A07 | PASS | no | 100% | yes | - |
| A08 | PASS | no | 100% | yes | - |
| A09 | PASS | no | 100% | yes | - |
| A10 | PASS | no | 100% | yes | - |
| A11 | PASS | no | 100% | yes | - |
| A12 | PASS | no | 100% | yes | - |
| A13 | PASS | no | 100% | yes | - |
| X01 | PASS | no | 50% | yes | missing facts: ['Plastics and plastics mixed with non-plastic garbage'] |
| X02 | PASS | no | 100% | yes | - |
| X03 | PASS | no | 67% | yes | missing facts: ['Each completed page of the Garbage Record Book shall be sign'] |
| M01 | PASS | no | 100% | yes | - |
| M02 | PASS | no | 50% | yes | missing facts: ['When plastic is mixed with other garbage, the mixture must b'] |
| M03 | PASS | no | 100% | yes | - |
| F01 | PASS | no | 100% | yes | - |
| F02 | PASS | no | 50% | yes | missing facts: ['made of durable material'] |
| R01 | PASS | yes | - | yes | - |
| R02 | FAIL | no | - | yes | should have refused but answered |
| R03 | FAIL | no | - | yes | should have refused but answered |
| R04 | PASS | yes | - | yes | - |
