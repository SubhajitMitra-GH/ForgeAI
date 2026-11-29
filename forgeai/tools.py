"""The tool registry: the only tools a generated agent may be given.

The PDF asks for 3-4 tools: a CSV lookup, a calculator, a keyless public HTTP API (we use
open-meteo), and the current date. Each tool takes ONE text input (simple for a small model
to write) and returns text. Tools are read-only and safe by construction:
- calculator parses arithmetic with Python's `ast` (no eval, no names except a few functions);
- weather only talks to two fixed open-meteo hosts, with a timeout;
- csv_lookup only reads tables already loaded from the document folder; output is capped.
Errors are returned as text ("ERROR: ...") so the agent can recover instead of crashing.
"""

from __future__ import annotations

import ast
import json
import math
import operator
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .docs import Corpus

HTTP_TIMEOUT_S = 10
CSV_MAX_ROWS = 5
CSV_MAX_CHARS = 2500


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str  # what it can provide (used by the guard and generator)
    usage: str  # how to call it (shown to the generated agent)
    # True = numbers in the input are facts about the world (e.g. coordinates) and must come
    # from the question, passages or earlier tool results, never the model's memory
    grounded_inputs: bool = False


REGISTRY: dict[str, ToolSpec] = {t.name: t for t in [
    ToolSpec("csv_lookup",
             "Look up and filter rows in a CSV table from the document folder (exact values "
             "from the table: find rows by column value, compare numbers, list matches).",
             "Input: conditions separated by ';' using COLUMN=value (exact), COLUMN~text "
             "(contains), COLUMN>number, COLUMN<number. Optionally end with "
             "'| COL1,COL2' to choose columns. Example: PORT_NAME~ROTTERDAM | PORT_NAME,CHAN_DEPTH"),
    ToolSpec("calculator",
             "Calculate and compute arithmetic: sums, differences, totals, percentages, margins, "
             "unit conversions (e.g. feet to meters), comparisons.",
             "Input: one arithmetic expression with numbers, + - * / ** % ( ), and round, min, "
             "max, abs, sqrt. Example: (12.5 - 11.0) * 3.2808"),
    ToolSpec("weather",
             "Current and forecast weather and sea conditions (wind, temperature, wave height) "
             "for a latitude/longitude, from the free open-meteo API.",
             "Input: latitude, longitude in decimal degrees. Example: 51.9, 4.48",
             grounded_inputs=True),
    ToolSpec("current_date",
             "Today's date and time; needed for questions like 'how many days until' a deadline, "
             "or whether something is still valid today.",
             "Input: leave empty."),
]}


def describe_registry() -> str:
    return "\n".join(f"- {t.name}: {t.description}" for t in REGISTRY.values())


# ---------------------------------------------------------------- calculator

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"round": round, "min": min, "max": max, "abs": abs, "sqrt": math.sqrt}


def calculator(expr: str) -> str:
    expr = expr.strip().replace("^", "**").replace("×", "*")
    expr = re.sub(r"(?<=\d),(?=\d{3}\b)", "", expr)  # 1,000 -> 1000 (keeps max(1, 2) intact)
    if not expr or len(expr) > 200:
        return "ERROR: give one arithmetic expression (max 200 characters)."
    try:
        value = _eval(ast.parse(expr, mode="eval").body)
    except (ValueError, TypeError, SyntaxError, ZeroDivisionError, OverflowError) as e:
        return f"ERROR: cannot calculate '{expr}': {e}"
    if isinstance(value, float):
        value = round(value, 6)
    return f"{expr} = {value}"


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("exponent too large")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS \
            and not node.keywords:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ValueError("only numbers, + - * / ** % ( ) and round/min/max/abs/sqrt are allowed")


# ---------------------------------------------------------------- csv lookup

_COND = re.compile(r"^\s*([A-Za-z0-9_ .\-]+?)\s*(>=|<=|=|~|>|<)\s*(.+?)\s*$")


def csv_lookup(query: str, corpus: Corpus) -> str:
    tables = [d for d in corpus.documents if d.info.kind == "csv"]
    if not tables:
        return "ERROR: there is no CSV table in the document folder."
    query = query.strip()
    table = tables[0]
    m = re.match(r"^\s*table\s*=\s*([^;|]+);?", query, re.I)  # optional: table=name.csv;
    if m:
        wanted = m.group(1).strip()
        table = next((t for t in tables if t.name == wanted), None)
        if table is None:
            return f"ERROR: no table '{wanted}'. Tables: {', '.join(t.name for t in tables)}"
        query = query[m.end():]
    # Lenient syntax (seen on the port fresh exam: 'A~x | B~y | C,D' and 'C;D' for columns).
    # Segments after '|' that contain an operator are conditions; the rest are column lists
    # separated by ',' or ';'.
    segments = [seg.strip() for seg in query.split("|")]
    cond_segs, col_segs = [segments[0]], []
    for seg in segments[1:]:
        (cond_segs if re.search(r"(>=|<=|=|~|>|<)", seg) else col_segs).append(seg)
    cond_part = ";".join(cond_segs)
    col_part = ",".join(c for seg in col_segs for c in re.split(r"[,;]", seg))
    header_upper = [h.upper() for h in table.header]

    conds = []
    for raw in filter(None, (c.strip() for c in cond_part.split(";"))):
        cm = _COND.match(raw)
        if not cm:
            return f"ERROR: cannot read condition '{raw}'. Use COLUMN=value, COLUMN~text, COLUMN>number."
        col, op, val = cm.group(1).strip().upper(), cm.group(2), cm.group(3).strip().strip("'\"")
        if col not in header_upper:
            return f"ERROR: unknown column '{col}'. Columns: {', '.join(table.header)}"
        conds.append((header_upper.index(col), op, val))
    if not conds:
        return "ERROR: give at least one condition, e.g. PORT_NAME~ROTTERDAM"

    cols = [c.strip().upper() for c in col_part.split(",") if c.strip()]
    bad = [c for c in cols if c not in header_upper]
    if bad:
        return f"ERROR: unknown column(s) {bad}. Columns: {', '.join(table.header)}"
    col_idx = [header_upper.index(c) for c in cols]

    matches = [r for r in table.rows if all(_test(r, i, op, v) for i, op, v in conds)]
    if not matches:
        return f"No rows in {table.name} match: {cond_part.strip()}"
    lines = [f"{len(matches)} row(s) in {table.name} match"
             + (f"; showing the first {CSV_MAX_ROWS}" if len(matches) > CSV_MAX_ROWS else "") + ":"]
    for r in matches[:CSV_MAX_ROWS]:
        idx = col_idx or range(len(table.header))
        lines.append("; ".join(f"{table.header[i]}={r[i]}" for i in idx if i < len(r) and r[i].strip()))
    out = "\n".join(lines)
    return out if len(out) <= CSV_MAX_CHARS else out[:CSV_MAX_CHARS] + "\n...(cut; choose fewer columns)"


def _test(row: list[str], i: int, op: str, val: str) -> bool:
    cell = row[i].strip() if i < len(row) else ""
    if op == "=":
        return cell.lower() == val.lower()
    if op == "~":
        return val.lower() in cell.lower()
    try:
        a, b = float(cell), float(val)
    except ValueError:
        return False
    return {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]


# ---------------------------------------------------------------- weather (open-meteo)

_MARINE = "https://marine-api.open-meteo.com/v1/marine"
_FORECAST = "https://api.open-meteo.com/v1/forecast"


def weather(query: str, fetch: Callable[[str], dict] | None = None) -> str:
    nums = re.findall(r"-?\d+(?:\.\d+)?", query)
    if len(nums) < 2:
        return "ERROR: give latitude, longitude in decimal degrees, e.g. 51.9, 4.48"
    lat, lon = float(nums[0]), float(nums[1])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return f"ERROR: latitude {lat}, longitude {lon} out of range."
    fetch = fetch or _get_json
    q = {"latitude": lat, "longitude": lon}
    parts = []
    try:
        w = fetch(_FORECAST + "?" + urllib.parse.urlencode(
            {**q, "current": "temperature_2m,wind_speed_10m,wind_direction_10m"}))["current"]
        parts.append(f"air {w['temperature_2m']} °C, wind {w['wind_speed_10m']} km/h from "
                     f"{w['wind_direction_10m']}°")
    except Exception as e:
        parts.append(f"weather unavailable ({type(e).__name__})")
    try:
        m = fetch(_MARINE + "?" + urllib.parse.urlencode(
            {**q, "current": "wave_height,wave_direction,wave_period"}))["current"]
        if m.get("wave_height") is None:
            parts.append("no wave data at this point (probably on land or in a river)")
        else:
            parts.append(f"waves {m['wave_height']} m from {m['wave_direction']}°, period "
                         f"{m['wave_period']} s")
    except Exception as e:
        parts.append(f"wave data unavailable ({type(e).__name__})")
    return f"Current conditions at {lat}, {lon} (open-meteo, UTC): " + "; ".join(parts)


def _get_json(url: str) -> dict:
    host = urllib.parse.urlparse(url).netloc
    if host not in ("marine-api.open-meteo.com", "api.open-meteo.com"):
        raise ValueError(f"host not allowed: {host}")
    req = urllib.request.Request(url, headers={"User-Agent": "forgeai/0.1"})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as r:
        return json.loads(r.read(200_000))


# ---------------------------------------------------------------- current date


def current_date(_: str = "", now: Callable[[], datetime] | None = None) -> str:
    t = (now or (lambda: datetime.now(timezone.utc)))()
    return f"Today is {t:%A %d %B %Y}, {t:%H:%M} UTC (ISO {t.date().isoformat()})."


# ---------------------------------------------------------------- input grounding check

_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def ungrounded_numbers(tool_input: str, context: str) -> list[str]:
    """Numbers in tool_input that do not appear in the context (allowing rounding).

    Seen on the port demo: the agent called weather with Mumbai's coordinates from memory
    (19.07, 72.88) instead of the table's (18.966667, 72.866667). A prompt rule did not stop
    it; this check does.
    """
    known = [float(n) for n in _NUM.findall(context)]
    missing = []
    for raw in _NUM.findall(tool_input):
        v = float(raw)
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        tol = 0.5 * 10 ** -decimals + 1e-9  # 18.97 matches 18.966667; 19.07 does not
        if not any(abs(v - k) <= tol for k in known):
            missing.append(raw)
    return missing


# ---------------------------------------------------------------- dispatch


def run_tool(name: str, tool_input: str, corpus: Corpus) -> str:
    """Run a tool by name. The caller must only pass tools attached to the agent."""
    tool_input = (tool_input or "")[:500]
    if name == "calculator":
        return calculator(tool_input)
    if name == "csv_lookup":
        return csv_lookup(tool_input, corpus)
    if name == "weather":
        return weather(tool_input)
    if name == "current_date":
        return current_date(tool_input)
    return f"ERROR: unknown tool '{name}'."
