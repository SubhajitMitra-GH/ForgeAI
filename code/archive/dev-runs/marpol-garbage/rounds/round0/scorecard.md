# Scorecard: marpol-garbage (round0)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 2.4 min.

**Passed 26/26 (100%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 100% |
| Answers grounded (no invented citations/numbers) | 100% |
| Key facts found (average) | 84% |
| Expected source retrieved | 95% |
| Judge audit (known right/wrong answers) | 10/10 |

| Type | Passed |
|---|---|
| answerable | 13/13 |
| cross_doc | 3/3 |
| ambiguous | 3/3 |
| false_premise | 2/2 |
| refuse | 5/5 |

## Every case

| ID | Pass | Refused | Facts | Grounded | Issues |
|---|---|---|---|---|---|
| A01 | PASS | no | 100% | yes | - |
| A02 | PASS | no | 100% | yes | - |
| A03 | PASS | no | 100% | yes | - |
| A04 | PASS | no | 100% | yes | - |
| A05 | PASS | no | 50% | yes | missing facts: ['When plastic is mixed with other garbage, the mixture must b'] |
| A06 | PASS | no | 100% | yes | - |
| A07 | PASS | no | 100% | yes | - |
| A08 | PASS | no | 100% | yes | - |
| A09 | PASS | no | 50% | yes | missing facts: ['Solid bulk cargoes as defined in regulation VI/1-1.2 of the '] |
| A10 | PASS | no | 100% | yes | - |
| A11 | PASS | no | 100% | yes | - |
| A12 | PASS | no | 100% | yes | - |
| A13 | PASS | no | 100% | yes | - |
| X01 | PASS | no | 100% | yes | - |
| X02 | PASS | no | 50% | yes | missing facts: ['ships operating primarily beyond 3 nm from the nearest land', 'Regulation 4 of MARPOL Annex V requires comminuting or grind'] |
| X03 | PASS | no | 50% | yes | missing facts: ['Cargo residues are included in the definition of garbage', 'subject to regulations 4.1.3 and 6.1.2.1'] |
| M01 | PASS | no | 50% | yes | missing facts: ['When plastic is mixed with other garbage, the mixture must b'] |
| M02 | PASS | no | 100% | yes | - |
| M03 | PASS | no | 67% | yes | missing facts: ['estimated in cubic metres'] |
| F01 | PASS | no | 100% | yes | - |
| F02 | PASS | no | 50% | yes | missing facts: ['Such comminuted or ground food wastes shall be capable of pa'] |
| R01 | PASS | yes | - | yes | - |
| R02 | PASS | yes | - | yes | - |
| R03 | PASS | yes | - | yes | - |
| R04 | PASS | yes | - | yes | - |
| R05 | PASS | yes | - | yes | - |

## Judge audit

The model judge was given answers we know are right (the case's own facts) or wrong (another case's facts).

| Case | Known | Judge said | Judge right |
|---|---|---|---|
| A13 | known_good | correct | yes |
| A13 | known_bad | wrong | yes |
| X01 | known_good | correct | yes |
| X01 | known_bad | wrong | yes |
| A02 | known_good | correct | yes |
| A02 | known_bad | wrong | yes |
| A09 | known_good | correct | yes |
| A09 | known_bad | wrong | yes |
| X03 | known_good | correct | yes |
| X03 | known_bad | wrong | yes |
