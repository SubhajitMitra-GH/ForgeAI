# Reports of the two demo runs

Each demo was run end to end, unattended (`--auto`), with a fresh exam the fix loop never saw.
These are copies of the final reports. Every file each run produced (requirements, agent
definition, exam, per-round scorecards, iteration log, manifest) is in its run folder.

| Demo | Documents | Generated exam (final) | Fresh exam | Report | Full run folder |
|---|---|---|---|---|---|
| MARPOL Annex V garbage rules | 3 IMO resolutions | 20/24 (83%) | 23/25 (92%) | [marpol-garbage-report.md](marpol-garbage-report.md) | [code/runs/marpol-garbage](../code/runs/marpol-garbage) |
| Port-call planner | World Port Index table (3,669 ports) + code key | 21/23 (91%) | 19/22 (86%) | [port-call-report.md](port-call-report.md) | [code/runs/port-call](../code/runs/port-call) |

Score per round (generated exam):

| Demo | Round 0 | Round 1 | Round 2 | Round 3 |
|---|---|---|---|---|
| MARPOL | 18/24 | 18/24 | 18/24 | 20/24 |
| Port-call | 20/23 | 19/23 (reverted) | 19/23 (reverted) | 21/23 |

What each report contains: what was asked and what the documents cannot support, the
generated agent, the score per iteration, what still fails and why, and how much to trust
the numbers. File names mentioned inside a report (such as `iterations.md`) are in the run
folder.
