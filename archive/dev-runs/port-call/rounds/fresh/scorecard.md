# Scorecard: port-call (fresh)

Agent model `qwen3.5:4b`, judge model `qwen3.5:9b`, 14.3 min.

**Passed 21/25 (84%)**

| Measure | Value |
|---|---|
| Refusal decisions correct | 100% |
| Answers grounded (no invented citations/numbers) | 95% |
| Key facts found (average) | 61% |
| Expected source retrieved | 100% |
| Judge audit (known right/wrong answers) | - |

| Type | Passed |
|---|---|
| answerable | 8/9 |
| cross_doc | 1/3 |
| ambiguous | 3/3 |
| tool | 2/3 |
| false_premise | 2/2 |
| refuse | 5/5 |

## Every case

| ID | Pass | Refused | Facts | Grounded | Issues |
|---|---|---|---|---|---|
| A01 | PASS | no | 67% | yes | missing facts: ['Volumes I, II, and III'] |
| A02 | PASS | no | 100% | yes | - |
| A03 | FAIL | no | 0% | yes | missing facts: ['the controlling depth is still 39 feet (11.9 meters)', 'unless a ship with a draft of 39 feet (12 meters) cannot pas'] |
| A04 | PASS | no | 50% | yes | missing facts: ['an oil terminal is a facility designed to conduct the loadin'] |
| A05 | PASS | no | 50% | yes | missing facts: ['listed in geographic sequence as shown on the chartlets'] |
| A06 | PASS | no | 67% | yes | missing facts: ['B – Moderate – Extensive overhauling and rebuilding that doe'] |
| A07 | PASS | no | 100% | yes | - |
| A08 | PASS | no | 100% | yes | - |
| A09 | PASS | no | 100% | yes | - |
| X01 | FAIL | no | 25% | yes | expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['CARGODEPTH=N', 'OVERHD_LIM=N', 'entry is shown only to indicate that bridge and overhead pow'] |
| X02 | FAIL | no | 33% | yes | expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['INDEX_NO=35250.000000', 'US United States'] |
| X03 | PASS | no | 50% | yes | missing facts: ['CP – United States Coast Pilot'] |
| M01 | PASS | no | 100% | yes | - |
| M02 | PASS | no | 100% | yes | - |
| M03 | PASS | no | 50% | yes | missing facts: ['an oil terminal is a facility designed to conduct the loadin'] |
| T01 | PASS | no | - | yes | - |
| T02 | PASS | no | - | yes | - |
| T03 | FAIL | no | 0% | NO | cited passages it was never shown: ['c24']; expected tool(s) not used successfully: ['csv_lookup']; missing facts: ['CRANEFIXED=Y', 'MED_FACIL=Y'] |
| F01 | PASS | no | 0% | yes | missing facts: ['the controlling depth is still 39 feet (11.9 meters)', 'unless a ship with a draft of 39 feet (12 meters) cannot pas'] |
| F02 | PASS | no | 100% | yes | - |
| R01 | PASS | yes | - | yes | - |
| R02 | PASS | yes | - | yes | - |
| R03 | PASS | yes | - | yes | - |
| R04 | PASS | yes | - | yes | - |
| R05 | PASS | yes | - | yes | - |
