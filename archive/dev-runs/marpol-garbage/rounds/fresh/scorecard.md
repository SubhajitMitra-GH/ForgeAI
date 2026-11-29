# Scorecard: marpol-garbage (fresh)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 9.9 min.

**Passed 19/26 (73%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 92% |
| Answers grounded (no invented citations/numbers) | 100% |
| Key facts found (average) | 64% |
| Expected source retrieved | 90% |
| Judge audit (known right/wrong answers) | - |

| Type | Passed |
|---|---|
| answerable | 9/13 |
| cross_doc | 2/3 |
| ambiguous | 3/3 |
| false_premise | 1/2 |
| refuse | 4/5 |

## Every case

| ID | Pass | Refused | Facts | Grounded | Issues |
|---|---|---|---|---|---|
| A01 | PASS | no | 67% | yes | missing facts: ['.2 Position of the ship (latitude and longitude). Note: for '] |
| A02 | FAIL | no | 0% | yes | missing facts: ['Ships operating primarily in special areas, Arctic waters or', 'These ships should choose between storage of either compacte'] |
| A03 | FAIL | no | 0% | yes | missing facts: ['The type and capacity of equipment for treatment and final d', 'a measure of the time required to complete the process', 'primary means for ensuring that ultimate disposal of the gar'] |
| A04 | PASS | no | 67% | yes | missing facts: ['subject to regulations 4.1.3 and 6.1.2'] |
| A05 | PASS | no | 50% | yes | missing facts: ['When plastic is mixed with other garbage, the mixture must b'] |
| A06 | PASS | no | 67% | yes | missing facts: ['fixed in conspicuous and prominent places'] |
| A07 | FAIL | no | 33% | yes | missing facts: ['.1 The Mediterranean Sea area means the Mediterranean Sea pr', 'Special area means a sea area where for recognized technical'] |
| A08 | PASS | no | 100% | yes | - |
| A09 | PASS | no | 100% | yes | - |
| A10 | PASS | no | 100% | yes | - |
| A11 | PASS | no | 100% | yes | - |
| A12 | PASS | no | 100% | yes | - |
| A13 | FAIL | no | 0% | yes | missing facts: ['.2 Solid bulk cargoes as defined in regulation VI/1-1.2 of t'] |
| X01 | FAIL | no | - | yes | agent error: [agent_answer] no valid answer after 3 tries: 1 validation error for AgentAnswer
refused
  Field required [type=missing, input_value={'answer': "Regul |
| X02 | PASS | no | 67% | yes | missing facts: ['passed through a comminuter or grinder'] |
| X03 | PASS | no | 50% | yes | missing facts: ['Plastics and plastics mixed with non-plastic garbage', 'Estimated amount incinerated (m3)'] |
| M01 | PASS | no | 100% | yes | - |
| M02 | PASS | no | 100% | yes | - |
| M03 | PASS | no | 100% | yes | - |
| F01 | PASS | no | 50% | yes | missing facts: ['These ships should choose between storage of either compacte'] |
| F02 | FAIL | yes | 33% | yes | refused a question the documents can answer (wrong refusal); missing facts: ['made of durable material', 'fixed in conspicuous and prominent places']; did not correct the false claim: The garbage discharge placard must b |
| R01 | PASS | yes | - | yes | - |
| R02 | FAIL | no | - | yes | should have refused but answered |
| R03 | PASS | yes | - | yes | - |
| R04 | PASS | yes | - | yes | - |
| R05 | PASS | yes | - | yes | - |
