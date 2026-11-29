# Sources: World Port Index (NGA Pub. 150)

Real public data from the US National Geospatial-Intelligence Agency (NGA), a US-government work.
Downloaded 2026-11-26. Not synthesized, so there are no synthesis prompts for this demo.

| File in `docs/` | What it is | Downloaded from | Changes we made |
|---|---|---|---|
| `world_port_index.csv` | 3,669 ports x 78 columns (location, depths, size, services). 2017 snapshot | HDX (UN OCHA open data): https://data.humdata.org/dataset/world-port-index, file `world_port_index.zip` | Converted from the zip's `WPI.dbf` to CSV with `scripts/dbf_to_csv.py`. No values changed |
| `Pub150_World_Port_Index_2015_explanation_and_code_key.pdf` | Preface, "Explanation of Data Columns", country codes, and one table page carrying the depth/size code key | https://maritimesafetyinnovationlab.org/wp-content/uploads/2015/01/150-world-port-index.pdf (24th edition, 2015, 250 pages) | Kept pages 5-12 and 31 only. The other ~240 pages are the port table, which the CSV already contains |

Why not the official NGA site: msi.nga.mil refused automated downloads, so we used the public
mirrors above. The CSV (2017) and the explanation (2015 edition) are two years apart; codes
match, but a few port values may differ from today's.
