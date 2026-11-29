# Scorecard: marpol-garbage (round2)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 4.9 min.

**Passed 18/24 (75%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 88% |
| Answers grounded (no invented citations/numbers) | 95% |
| Key facts found (average) | 83% |
| Expected source retrieved | 95% |
| Judge audit (known right/wrong answers) | - |

| Type | Passed |
|---|---|
| answerable | 12/13 |
| cross_doc | 1/2 |
| ambiguous | 2/3 |
| false_premise | 1/2 |
| refuse | 2/4 |

## Every case

| ID | Pass | Refused | Facts | Grounded | Issues |
|---|---|---|---|---|---|
| A01 | PASS | no | 100% | yes | - |
| A02 | PASS | no | 100% | yes | - |
| A03 | PASS | no | 100% | yes | - |
| A04 | PASS | no | 100% | yes | - |
| A05 | PASS | no | 100% | yes | - |
| A06 | PASS | no | 100% | yes | - |
| A07 | PASS | no | 100% | yes | - |
| A08 | PASS | no | 100% | yes | - |
| A09 | PASS | no | 100% | yes | answer longer than the contract's 120 words |
| A10 | FAIL | no | 0% | yes | missing facts: ['comply with the requirements of regulation 4 of this Annex a'] |
| A11 | PASS | no | 100% | yes | - |
| A12 | PASS | no | 100% | yes | - |
| A13 | PASS | no | 67% | yes | missing facts: ['Categories of garbage discharged'] |
| X01 | FAIL | no | 33% | yes | missing facts: ['E-waste generated on board (e.g. electronic cards, gadgets, ', 'formed (shaped) during either manufacture of the polymer or '] |
| X02 | PASS | no | 67% | yes | missing facts: ['Each completed page of the Garbage Record Book shall be sign'] |
| M01 | FAIL | yes | 0% | yes | refused a question the documents can answer (wrong refusal); missing facts: ['also be in English, French or Spanish'] |
| M02 | PASS | no | 100% | yes | - |
| M03 | PASS | no | 100% | yes | - |
| F01 | PASS | no | 100% | yes | - |
| F02 | FAIL | no | 100% | NO | numbers not found in any passage or tool result: ['-200', '4.2'] |
| R01 | PASS | yes | - | yes | - |
| R02 | FAIL | no | - | yes | should have refused but answered |
| R03 | FAIL | no | - | yes | should have refused but answered |
| R04 | PASS | yes | - | yes | - |
