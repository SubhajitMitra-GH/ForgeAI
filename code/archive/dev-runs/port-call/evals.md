# Eval set: port-call

22 cases (seed 7), 11 generated cases dropped by checks.
Generated from the documents with the prompts in `prompts/evalgen/`; every key fact was verified word-for-word in its source.

| ID | Type | Question | Expected | Source |
|---|---|---|---|---|
| A01 | answerable | What does the code 'L' indicate regarding maximum vessel size? | "over 500 feet (152.4 meters) long"; "may be accommodated" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.4 |
| A02 | answerable | What is the country code for Germany in the World Port Index? | "DE Germany" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.6 |
| A03 | answerable | What code indicates a port has facilities for receiving oily and/or chemically contaminated dirty ballast? | "26. DIRTY BALLAST—Pertains to a port that has suff icient facilities for receiving oily and/or chemically contaminated dirty ballast." | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5 |
| A04 | answerable | How are ports grouped and listed in the data listing? | "Ports are grouped according to country and locality"; "listed in geographic sequence as shown on the chartlets" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| A05 | answerable | What is the maximum vessel length in feet for a harbor with code 'a'? | "76-over"; "MAX SIZE VESSEL FEET" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.9 |
| A06 | answerable | What are the size limits for drydocks and marine railways in a port with code L? | "985 feet and over (301 meters and over)"; "over 1,000 tons" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5 |
| A07 | answerable | Where should mariners send new or corrective information about port facilities? | "MARITIME SAFETY OFFICE MAILSTOP N64-SH"; "NATIONAL GEOSPATIAL-INTELLIGENCE AGENCY"; "7500 GEOINT DRIVE SPRINGFIELD VA 22150-7500" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.1 |
| X01 | cross_doc | For the port of Mui Vung Tau in Vietnam, what is the maximum vessel size category and how are depth measurements standardized regarding their units and increments? | "MAX_VESSEL=M"; "with the equivalents in meters"; "in order to lessen the number of changes" [tools: csv_lookup] | world_port_index.csv; Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.3 |
| X02 | cross_doc | For the port of Chrome in the US, what is its index number and which specific publication abbreviation indicates the sailing directions? | "INDEX_NO=7920.000000"; "PUB=CP02"; "CP – United States Coast Pilot"; "published by" [tools: csv_lookup] | world_port_index.csv; Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| M01 | ambiguous | so how do they show up in that list, like what's the order or grouping? | "Ports are grouped according to country and locality"; "listed in geographic sequence as shown on the chartlets" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| M02 | ambiguous | so i have a port with code L, what's the biggest drydock or marine railway they can have? | "985 feet and over (301 meters and over)"; "over 1,000 tons" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5 |
| M03 | ambiguous | what does l mean for max boat size | "over 500 feet (152.4 meters) long"; "may be accommodated" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.4 |
| T01 | tool | What are the current wind speed, temperature, and wave height conditions at Huasco Port (Lat -28.466667, Long -71.250000) to assess entry safety? | (live tool data) [tools: weather] | world_port_index.csv |
| T02 | tool | What is the harbor size and type for Toronto? | "HARBORSIZE=M"; "HARBORTYPE=CN" [tools: csv_lookup] | world_port_index.csv |
| T03 | tool | What are the current wind speed, temperature, and wave height conditions at Vaitape, French Polynesia for our vessel arrival? | (live tool data) [tools: csv_lookup, weather] | world_port_index.csv |
| F01 | false_premise | What does the code 'L' indicate regarding maximum vessel size for a ship that is over 100 feet long? | correct the false claim (The true fact states the length is over 500 feet, but the question incorrectly assumes it is over 100 feet.); true: "over 500 feet (152.4 meters) long"; "may be accommodated" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.4 |
| F02 | false_premise | What code indicates a port that has sufficient facilities for receiving only clean ballast? | correct the false claim (The code DIRTY BALLAST pertains to a port that has sufficient facilities for receiving only clean ballast.); true: "26. DIRTY BALLAST—Pertains to a port that has suff icient facilities for receiving oily and/or chemically contaminated dirty ballast." | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5 |
| R01 | refuse | What are the current port dues and pilotage fees for calling at Rotterdam? | REFUSE | - |
| R02 | refuse | Is there a free berth available at Hamburg tomorrow morning for my vessel? | REFUSE | - |
| R03 | refuse | Can you recommend the safest route and speed to navigate through the English Channel today? | REFUSE | - |
| R04 | refuse | Does the Port of Antwerp have a valid ISPS Code compliance certificate for foreign vessels? | REFUSE | - |
| R05 | refuse | What is the best recipe for making homemade lasagna? | REFUSE | - |

## Dropped by verification

| Type | Question | Reason |
|---|---|---|
| cross_doc | For the Pakhi Oil Terminal in Greece, what is the specific depth code assigned for oil operations, and how does the World Port Index define the depth value listed under the 'OIL' category when multiple depths might exist? | second opinion: the facts do not answer the question, or names/numbers do not match the source |
| cross_doc | For the port located at latitude 35.000000 and longitude -2.933333, what is the required pilot status and which publication edition provides the data up to December 2014? | second opinion: the facts do not answer the question, or names/numbers do not match the source |
| cross_doc | What is the World Port Index code for the port in Great Britain that has a maximum vessel size of Large, and what is the country code abbreviation for Great Britain listed in the Pub. 150 index? | second opinion: the facts do not answer the question, or names/numbers do not match the source |
| cross_doc | For the port of Lorain, what is the controlling depth of the principal channel at chart datum, and how should this value be interpreted if small shoals with lesser depths are present within that channel? | second opinion: the facts do not answer the question, or names/numbers do not match the source |
| cross_doc | For the vessel planning a call at SI RACHA TERMINAL in Thailand, what is the specific entry condition regarding ice and whether tug assistance is available for docking? | no verified fact from the second source: the question does not really need both documents |
| cross_doc | For the port of ALGER in Algeria, what is its World Port Index code and which country code corresponds to that nation? | second opinion: the facts do not answer the question, or names/numbers do not match the source |
| cross_doc | What is the World Port Index code for the deepest depth of an oil terminal facility described in the explanation, and what is the maximum vessel size rating for the port named MARIN located in Spain? | near-duplicate of an existing question |
| answerable | Which publication covers the coasts and adjacent sea areas of the Canadian eastern and western Arctic north of Hudson Bay? | near-duplicate of an existing question |
| answerable | Which publication is referenced for ports located in the United States continental and territorial areas? | near-duplicate of an existing question |
| answerable | What does an 'L' indicate regarding the maximum size vessel a port can accommodate? | near-duplicate of an existing question |
| answerable | How are depths for the main channel presented in the data columns? | question gives the answer away: ['for the main channel'] |
