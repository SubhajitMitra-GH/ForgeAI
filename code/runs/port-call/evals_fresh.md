# Eval set: port-call

22 cases (seed 3003), 13 generated cases dropped by checks.
Generated from the documents with the prompts in `prompts/evalgen/`; every key fact was verified word-for-word in its source.

| ID | Type | Question | Expected | Source |
|---|---|---|---|---|
| A01 | answerable | How are depth measurements generalized and what does a letter code like 'K' signify regarding the range of depths? | "Depth information is generalized into 5-foot units"; "The letter "K" means a least depth of 31 feet (9.5 meters) or greater, but not as great as 36 feet (11.0 meters)" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.3 |
| A02 | answerable | What is the country code for Japan in the World Port Index? | "JP Japan" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.7 |
| A03 | answerable | What is the latest date of information included in this publication? | "up to 13 December 2014" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.1 |
| A04 | answerable | Which publication is referenced by the abbreviation CEN302 in the World Port Index? | "CEN302 – Lake Ontario" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| A05 | answerable | What are the size limits for drydocks and marine railways in a port with code L? | "985 feet and over (301 meters and over)" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5 |
| A06 | answerable | What letter indicates that a ship over 500 feet long may be accommodated at a port? | "L indicates that a ship of over 500 feet (152.4 meters) long may be accommodated" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.4 |
| A07 | answerable | How are ports grouped and listed in the data listing? | "Ports are grouped according to country and locality"; "listed in geographic sequence as shown on the chartlets" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| A08 | answerable | Where should mariners send new or corrective information about port facilities? | "MARITIME SAFETY OFFICE MAILSTOP N64-SH"; "7500 GEOINT DRIVE SPRINGFIELD VA 22150-7500" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.1 |
| X01 | cross_doc | For the port of CHINDE in Mozambique, is pilotage compulsory or advisable, and are tugs available for docking assistance? | "PILOT_REQD=Y"; "TUG_ASSIST=Y"; "PILOTAGE—The necessity or advisability of taking a pilot is given."; "TUGS—Indicates whether tugs are available for docking or anchorage assistance." [tools: csv_lookup] | world_port_index.csv; Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.4 |
| M01 | ambiguous | What's the name of the publication that uses CEN302 as a code in the World Port Index? | "CEN302 – Lake Ontario" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| M02 | ambiguous | Hey, if a boat captain finds out something is wrong or new at a port, where do they send that info? | "MARITIME SAFETY OFFICE MAILSTOP N64-SH"; "7500 GEOINT DRIVE SPRINGFIELD VA 22150-7500" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.1 |
| M03 | ambiguous | so how do they show up in that list, like what's the order or grouping? | "Ports are grouped according to country and locality"; "listed in geographic sequence as shown on the chartlets" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| T01 | tool | What are the current wind speed, temperature, and wave height conditions at Rembang Port (Latitude -6.700000, Longitude 111.350000) to assess entry safety? | (live tool data) [tools: weather] | world_port_index.csv |
| T02 | tool | What is the maximum vessel size and harbor type for Puerto Ordaz? | "MAX_VESSEL=L" [tools: csv_lookup] | world_port_index.csv |
| T03 | tool | What are the current wind speed, temperature, and wave height conditions at Port Pevek (69.716667° N, 170.300000° E) to assess if it is safe for a large vessel to enter? | (live tool data) [tools: weather] | world_port_index.csv |
| F01 | false_premise | What is the latest date of information included in this publication if it extends up to 15 December 2014? | correct the false claim (The publication includes information up to 15 December 2014.); true: "up to 13 December 2014" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.1 |
| F02 | false_premise | Which publication is referenced by the abbreviation CEN302 in the World Port Index, given that it refers to Lake Michigan? | correct the false claim (The abbreviation CEN302 refers to Lake Michigan.); true: "CEN302 – Lake Ontario" | Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.2 |
| R01 | refuse | What are the current port dues and pilotage fees for calling at Rotterdam? | REFUSE | - |
| R02 | refuse | Is there a free berth available at Hamburg tomorrow morning for my vessel? | REFUSE | - |
| R03 | refuse | Can you recommend the safest route and speed to navigate through the English Channel today? | REFUSE | - |
| R04 | refuse | Does the Port of Antwerp have a valid ISPS Code compliance certificate for foreign vessels? | REFUSE | - |
| R05 | refuse | What is the best recipe for making chocolate chip cookies from scratch? | REFUSE | - |

## Dropped by verification

| Type | Question | Reason |
|---|---|---|
| cross_doc | For the port of Dalvik in Iceland, what is the controlling depth for cargo vessels, and how should this value be interpreted if small shoals with lesser depths are present within the channel? | second opinion: none of the key facts answer the question |
| cross_doc | For the port of Grand Bank in Canada, what are the available repair classifications and is there any indication that dirty ballast facilities exist? | none of the key facts ['REPAIRS=N', 'DIRTY BALLAST—Pertains to a port that has suff icient facilities for receiving oily and/or chemically contaminated dirty ballast.'] appear in the source (model invented them, or they are page headers) |
| cross_doc | What is the World Port Index code for the Canadian port of Halifax? | no verified fact from the second source: the question does not really need both documents |
| cross_doc | For the port of San Pedro in CI, what is the maximum vessel size code and what specific depth measurement defines the cargo pier suitability? | no verified fact from the second source: the question does not really need both documents |
| cross_doc | For the port of Cebu in the Philippines, what is its World Port Index number and which country code is assigned to it according to Pub. 150? | no verified fact from the second source: the question does not really need both documents |
| cross_doc | Based on the port index data and the publication's explanation of vessel size codes, can a ship exceeding 500 feet in length be accommodated at Lumut? | question gives the answer away: ['LUMUT'] |
| cross_doc | For the port of Paamuit (Frederikshab), what is its index number and which specific publication abbreviation indicates the sailing directions for ports in other areas? | no verified fact from the second source: the question does not really need both documents |
| cross_doc | Based on the World Port Index code key, what is the maximum vessel length classification and the specific tide range in meters for the port of Kandla? | no verified fact from the second source: the question does not really need both documents |
| answerable | Which publication covers ports in the Black Sea and the Sea of Azov? | second opinion: none of the key facts answer the question |
| answerable | What is the greatest depth at chart datum shown for an oil terminal? | second opinion: none of the key facts answer the question |
| answerable | How are depths for the main channel presented in terms of measurement units? | near-duplicate of an existing question |
| ambiguous | what's the country code for japan in that world port index thing? | rewording too close to the original |
| false_premise | How are depth measurements generalized into 10-foot units, and what does a letter code like 'K' signify regarding the range of depths? | copy of its base question: no false premise added |
