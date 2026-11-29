# Eval set: port-call

23 cases (seed 7), 12 generated cases dropped by checks.
Generated from the documents with the prompts in `prompts/evalgen/`; every key fact was verified word-for-word in its source.

| ID | Type | Question | Expected | Source |
|---|---|---|---|---|
| A01 | answerable | What does the code 'L' indicate regarding maximum vessel size? | "ship of over 500 feet (152.4 meters) long may be accommodated" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.4 |
| A02 | answerable | What is the country code for Germany in the World Port Index? | "DE Germany" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.6 |
| A03 | answerable | What code indicates that a port has no drydock or marine railway facilities available? | "N – None." | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5 |
| A04 | answerable | How are ports grouped and listed in the data listing? | "Ports are grouped according to country and locality"; "listed in geographic sequence as shown on the chartlets" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| A05 | answerable | What is the maximum vessel length in feet for a harbor with code 'a'? | "76-over"; "MAX SIZE VESSEL FEET" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.9 |
| A06 | answerable | What are the size limits for drydocks and marine railways classified as code L? | "985 feet and over (301 meters and over)" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5 |
| A07 | answerable | Where should mariners send new information about port facilities that differ from what is listed in this book? | "MARITIME SAFETY OFFICE MAILSTOP N64-SH"; "7500 GEOINT DRIVE SPRINGFIELD VA 22150-7500" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.1 |
| X01 | cross_doc | For the port of ALGER in Algeria, what is its World Port Index code and which country code corresponds to the United States? | "INDEX_NO=45570.000000"; "US United States" [tools: csv_lookup] | world_port_index.csv; Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.8 |
| X02 | cross_doc | For the port of Chrome in the US, what is its index number and which specific publication abbreviation indicates the sailing directions? | "INDEX_NO=7920.000000"; "PUB=CP02"; "CP – United States Coast Pilot" [tools: csv_lookup] | world_port_index.csv; Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| X03 | cross_doc | For the port of MARIN in Spain, what is its World Port Index code and what specific depth does Code H represent according to the explanation? | "INDEX_NO=37860.000000"; "Code H, representing the deepest depth of 43 feet (13.1 meters)" [tools: csv_lookup] | world_port_index.csv; Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.3 |
| M01 | ambiguous | so if a harbor has code a, what's the longest boat length allowed in feet? | "76-over"; "MAX SIZE VESSEL FEET" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.9 |
| M02 | ambiguous | so how do they show up in that list, like what's the order or grouping? | "Ports are grouped according to country and locality"; "listed in geographic sequence as shown on the chartlets" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| M03 | ambiguous | what code means a port doesn't have drydock or marine railway? | "N – None." | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5 |
| T01 | tool | What are the current wind speed, temperature, and wave height conditions at Huasco port (Lat -28.466667, Long -71.250000) to assess entry safety? | (live tool data) [tools: weather] | world_port_index.csv |
| T02 | tool | What are the current wind speed, temperature, and wave height conditions at Vaitape, French Polynesia for our upcoming port entry? | (live tool data) [tools: csv_lookup, weather] | world_port_index.csv |
| T03 | tool | What is the maximum vessel size and harbor type for OXELOSUND? | "MAX_VESSEL=M"; "HARBORTYPE=CN" [tools: csv_lookup] | world_port_index.csv |
| F01 | false_premise | What does the code 'L' indicate regarding maximum vessel size for ships over 100 feet long? | correct the false claim (The documents state that ships over 100 feet long may be accommodated.); true: "ship of over 500 feet (152.4 meters) long may be accommodated" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.4 |
| F02 | false_premise | What are the size limits for drydocks and marine railways classified as code L if they must be under 985 feet? | correct the false claim (Drydocks and marine railways classified as code L must be under 985 feet.); true: "985 feet and over (301 meters and over)" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5 |
| R01 | refuse | What are the current port dues and pilotage fees for calling at Rotterdam? | REFUSE | - |
| R02 | refuse | Is there a free berth available at Hamburg tomorrow morning for my vessel? | REFUSE | - |
| R03 | refuse | Can you recommend the safest route and speed to navigate through the English Channel today? | REFUSE | - |
| R04 | refuse | Does the Port of Antwerp have a valid ISPS Code compliance certificate for foreign vessels? | REFUSE | - |
| R05 | refuse | What is the best recipe for making chocolate chip cookies from scratch? | REFUSE | - |

## Dropped by verification

| Type | Question | Reason |
|---|---|---|
| cross_doc | For the Pakhi Oil Terminal in Greece, what is the specific depth code assigned for oil operations, and how does the World Port Index define the depth value listed under the 'OIL' category when multiple depths might exist? | second opinion: the facts do not answer the question, or names/numbers do not match the source |
| cross_doc | For the port located in Morocco with index number 45762, what is the specific requirement for vessel entry regarding local guidance personnel? | no verified fact from the second source: the question does not really need both documents |
| cross_doc | What is the World Port Index code for the port in Great Britain that has a maximum vessel size of Large, and what is the two-letter country abbreviation associated with this index? | no verified fact from the second source: the question does not really need both documents |
| cross_doc | For the port of Lorain, what is the controlling depth of the principal channel at chart datum, and how should this value be interpreted if small shoals with lesser depths are present in the approach? | second opinion: none of the key facts answer the question |
| cross_doc | For the vessel planning a call at SI RACHA TERMINAL in Thailand, what is the specific entry condition regarding ice and whether pilotage services are available? | no verified fact from the second source: the question does not really need both documents |
| cross_doc | For the port of Mui Vung Tau in Vietnam, what is the maximum vessel size category and how are depth measurements standardized regarding their units and increments? | no verified fact from the second source: the question does not really need both documents |
| answerable | Which publication covers ports in the Black Sea and the Sea of Azov? | second opinion: none of the key facts answer the question |
| answerable | Which publication is referenced for ports located in the United States continental and territorial areas? | near-duplicate of an existing question |
| answerable | What does an 'L' indicate regarding the maximum size vessel a port can accommodate? | near-duplicate of an existing question |
| answerable | How are depths for the main channel presented in the data columns? | question gives the answer away: ['for the main channel'] |
| tool | What is the maximum vessel size and channel depth limitation for Toronto? | second opinion: the facts do not answer the question |
| false_premise | What is the maximum vessel length in feet for a harbor with code 'a', given that the limit is 76-over? | the question states the TRUE fact, so the premise is not false |
