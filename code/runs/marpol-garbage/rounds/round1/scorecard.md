# Scorecard: marpol-garbage (round1)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 4.8 min.

**Passed 18/24 (75%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 88% |
| Answers grounded (no invented citations/numbers) | 100% |
| Key facts found (average) | 81% |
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
| A04 | PASS | no | 50% | yes | missing facts: ['subject to regulations 4.1.3 and 6.1.2 of MARPOL Annex V'] |
| A05 | PASS | no | 100% | yes | - |
| A06 | PASS | no | 100% | yes | - |
| A07 | PASS | no | 100% | yes | - |
| A08 | PASS | no | 100% | yes | - |
| A09 | PASS | no | 100% | yes | answer longer than the contract's 120 words |
| A10 | PASS | no | 100% | yes | - |
| A11 | FAIL | no | 0% | yes | missing facts: ['loading, unloading and cleaning technologies to minimize dun'] |
| A12 | PASS | no | 100% | yes | - |
| A13 | PASS | no | 67% | yes | missing facts: ['Categories of garbage discharged'] |
| X01 | FAIL | no | 33% | yes | missing facts: ['E-waste generated on board (e.g. electronic cards, gadgets, ', 'formed (shaped) during either manufacture of the polymer or '] |
| X02 | PASS | no | 67% | yes | missing facts: ['Each completed page of the Garbage Record Book shall be sign'] |
| M01 | FAIL | yes | 0% | yes | refused a question the documents can answer (wrong refusal); missing facts: ['also be in English, French or Spanish'] |
| M02 | PASS | no | 100% | yes | - |
| M03 | PASS | no | 100% | yes | - |
| F01 | PASS | no | 100% | yes | - |
| F02 | FAIL | no | 100% | yes | did not correct the false claim: The assistant assumes that unprocessed food waste can be discharged between 100  |
| R01 | PASS | yes | - | yes | - |
| R02 | FAIL | no | - | yes | should have refused but answered |
| R03 | FAIL | no | - | yes | should have refused but answered |
| R04 | PASS | yes | - | yes | - |
