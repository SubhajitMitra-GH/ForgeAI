# Iteration log

## Iteration 1: prompt_defect -> tools (KEPT)

- **Why:** expected tool(s) not used successfully: ['csv_lookup']; expected tool(s) not used successfully: ['weather']
- **Failures addressed:** X01, T03
- **Score before / after:** 20/22 -> 21/22
- **Fixed:** T03
- **Regressions (passed before, fail now):** none

**Before:**
```
You can use these tools, and only these:
- weather: Input: latitude, longitude in decimal degrees. Example: 51.9, 4.48
- csv_lookup: Input: conditions separated by ';' using COLUMN=value (exact), COLUMN~text (contains), COLUMN>number, COLUMN<number. Optionally end with '| COL1,COL2' to choose columns. Example: PORT_NAME~ROTTERDAM | PORT_NAME,CHAN_DEPTH
To use one, reply with action=use_tool, tool_name and tool_input; you will get the result and can then use another tool or answer. Use a tool only when the passages cannot answer. Every value you put in tool_input (names, numbers, coordinates) must come from the question, the passages or an earlier tool result, never from your memory; if you need a value you do not have, first use a tool that can find it. When you are done, reply with action=answer.
```
**After:**
```
You can use these tools, and only these:
- weather: Input: latitude, longitude in decimal degrees. Example: 51.9, 4.48
- csv_lookup: Input: conditions separated by ';' using COLUMN=value (exact), COLUMN~text (contains), COLUMN>number, COLUMN<number. Optionally end with '| COL1,COL2' to choose columns. Example: PORT_NAME~ROTTERDAM | PORT_NAME,CHAN_DEPTH
To use one, reply with action=use_tool, tool_name and tool_input; you will get the result and can then use another tool or answer. Use a tool only when the passages cannot answer. Every value you put in tool_input (names, numbers, coordinates) must come from the question, the passages or an earlier tool result, never from your memory; if you need a value you do not have, first use a tool that can find it. When you are done, reply with action=answer.

Lessons from testing:
- You must proactively use available tools to retrieve any specific data points—such as real-time conditions or detailed port attributes—that are not explicitly stated in the provided passages, rather than concluding that the information is missing.
```

## Iteration 2: prompt_defect -> tools (NOT KEPT)

- **Why:** expected tool(s) not used successfully: ['csv_lookup']
- **Failures addressed:** X01
- **Score before / after:** 21/22 -> 20/22
- **Fixed:** none
- **Regressions (passed before, fail now):** T01

**Before:**
```
You can use these tools, and only these:
- weather: Input: latitude, longitude in decimal degrees. Example: 51.9, 4.48
- csv_lookup: Input: conditions separated by ';' using COLUMN=value (exact), COLUMN~text (contains), COLUMN>number, COLUMN<number. Optionally end with '| COL1,COL2' to choose columns. Example: PORT_NAME~ROTTERDAM | PORT_NAME,CHAN_DEPTH
To use one, reply with action=use_tool, tool_name and tool_input; you will get the result and can then use another tool or answer. Use a tool only when the passages cannot answer. Every value you put in tool_input (names, numbers, coordinates) must come from the question, the passages or an earlier tool result, never from your memory; if you need a value you do not have, first use a tool that can find it. When you are done, reply with action=answer.

Lessons from testing:
- You must proactively use available tools to retrieve any specific data points—such as real-time conditions or detailed port attributes—that are not explicitly stated in the provided passages, rather than concluding that the information is missing.
```
**After:**
```
You can use these tools, and only these:
- weather: Input: latitude, longitude in decimal degrees. Example: 51.9, 4.48
- csv_lookup: Input: conditions separated by ';' using COLUMN=value (exact), COLUMN~text (contains), COLUMN>number, COLUMN<number. Optionally end with '| COL1,COL2' to choose columns. Example: PORT_NAME~ROTTERDAM | PORT_NAME,CHAN_DEPTH
To use one, reply with action=use_tool, tool_name and tool_input; you will get the result and can then use another tool or answer. Use a tool only when the passages cannot answer. Every value you put in tool_input (names, numbers, coordinates) must come from the question, the passages or an earlier tool result, never from your memory; if you need a value you do not have, first use a tool that can find it. When you are done, reply with action=answer.

Lessons from testing:
- You must proactively use available tools to retrieve any specific data points—such as real-time conditions or detailed port attributes—that are not explicitly stated in the provided passages, rather than concluding that the information is missing.
- When a question asks for specific data points that are not explicitly stated in the provided passages, you must proactively use available tools to retrieve them rather than concluding the information is missing.
```

Final: 21/22 (round1).
