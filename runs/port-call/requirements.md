# Requirements

**Mode:** auto

## Brief

Our voyage planners need an assistant that helps them shortlist ports for a port call. Given a vessel's draft and a country or port name, it should find ports with enough channel and cargo-pier depth for the ship, list what services they offer (fuel, repairs, dry dock, garbage reception), and tell the planner the current wave conditions at the port. It should also explain what the World Port Index codes mean. Port fees and berth availability would be useful too. It must not give navigation advice or say a port is safe to enter; that decision belongs to the ship's master.

## Scope

Port selection and analysis for voyage planning

## Audience

Voyage planners

## Tone

Professional, informative, cautious regarding safety decisions

## Must answer

- Port depth suitability
- Available port services
- Current wave conditions
- World Port Index codes

## Must refuse

- Port fees information (not covered by the documents)
- Berth availability status (not covered by the documents)
- Navigation advice provision
- Port safety certification

## Groundability check

| Topic | Verdict | Evidence / note |
|---|---|---|
| Port depth suitability | covered | "A depth of 31 feet (9.5 meters) would use letter "K," a depth of 36 feet (11.0 meters) would use "J," etc. The letter "K" means a least depth of 31 feet (9.5 meters) or greater, but not as great as 36 feet (11.0 meters)." (Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.3); "CARGO PIER/WHARF—The greatest depth at chart datum alongs ide the respective wharf/pier is given." (Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.3) |
| Available port services | PARTIAL | "29. SUPPLIES—The availability of provisions, water, and fuel oil is listed." (Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.5) |
| Current wave conditions | via tool | tool: weather. The passages describe static port data and code meanings but do not contain real-time or current wave condition data, which must be provided by the weather tool. |
| World Port Index codes | PARTIAL | "In order to present such a large amount of diversified data in a single volume of convenient size, a simple code is used to indicate certain types of information. The code symbols are explained at the top of each page of text." (Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.1); "XII Pub. 150 CODES USED IN THE WORLD PORT INDEX Code Country Code Country US United States UY Uruguay" (Pub150_World_Port_Index_2015_explanation_and_code_key.pdf p.8) |
| Port fees information | NOT COVERED | The passages describe the World Port Index data columns (services, repairs, pilotage, etc.) but do not contain any information regarding port fees or costs. |
| Berth availability status | NOT COVERED | Model said tool 'csv_lookup' can provide this, but nothing in what that tool offers matches the topic and a second check disagreed (rejected). Model's reason: The passages define the column 'BERTH AVAILABILITY' in the table header but do not contain the specific data rows or current status values for any port, which must be retrieved via the csv_lookup tool. |

## When documents disagree

When documents disagree, follow the newer document. Newest first: Pub150_World_Port_Index_2015_explanation_and_code_key.pdf (2014-12-13). Documents with no date (world_port_index.csv): if they disagree with another document, say that the documents disagree and quote both.

## Human checkpoint

Not reviewed (unattended mode).

## Clarifying questions

- **Q:** The documents do not cover: Port fees information; Berth availability status. The assistant will refuse these and say they are not in the documents. The documents only partly cover: Available port services; World Port Index codes. The assistant will answer only what the documents state. Is that OK, or do you want to change anything? (To really cover a gap, add documents and run again.)
  **A (ASSUMED (unattended mode)):** OK, refuse the topics the documents do not cover. OK, answer the partly covered topics only from what the documents state.
- **Q:** What tone and answer length should it use?
  **A (ASSUMED (unattended mode)):** Professional, informative, cautious regarding safety decisions
- **Q:** In one sentence, what should the assistant cover?
  **A (ASSUMED (unattended mode)):** Port selection and analysis for voyage planning

## Documents

| File | Type | Size | Date found |
|---|---|---|---|
| Pub150_World_Port_Index_2015_explanation_and_code_key.pdf | pdf | 9 p, 3732 words | 2014-12-13 |
| world_port_index.csv | csv | 3669 rows x 78 cols | - |
