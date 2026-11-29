"""Background tests for the web UI (not in the PDF; supports the web-UI stretch goal).

A test takes ~25 minutes, far too long for a web request, so it runs as its own process:
`python -m forgeai test NAME --yes`, output to bots/NAME/test.log. The process id is kept in
bots/NAME/.test.json, so the page can show progress, survive a reload, and stop it.
Only one test runs at a time: two would not fit in 16 GB of RAM next to each other.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import bots as B

STATE = ".test.json"
LOG = "test.log"
_children: dict[int, subprocess.Popen] = {}  # tests started by this process (reaped on finish)


def _state(folder: Path) -> dict | None:
    try:
        return json.loads((folder / STATE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _alive(pid: int) -> bool:
    if pid in _children:
        return _children[pid].poll() is None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # the id could have been reused by another program after a reboot: check it is ours
    out = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
    return "forgeai" in out.stdout and "defunct" not in out.stdout


def running(bot: B.Bot) -> dict | None:
    """{pid, started} while a test of this bot runs, else None (stale state is removed)."""
    st = _state(bot.folder)
    if st and _alive(int(st["pid"])):
        return st
    (bot.folder / STATE).unlink(missing_ok=True)
    return None


def any_running() -> B.Bot | None:
    return next((b for b in B.list_bots() if b.kind == "mine" and running(b)), None)


def start(bot: B.Bot) -> None:
    if bot.kind != "mine":
        raise ValueError("demos are the committed proof; they are not re-tested from here")
    from .llm import Settings
    from .studio import ONLINE_NO_TEST
    if Settings().backend == "groq":
        raise ValueError(ONLINE_NO_TEST)
    busy = any_running()
    if busy:
        raise ValueError(f"'{busy.name}' is being tested; one test at a time fits in memory")
    root = B.ROOT
    env = {**os.environ, "PYTHONPATH": str(root) + os.pathsep + os.environ.get("PYTHONPATH", "")}
    log = open(bot.folder / LOG, "w", encoding="utf-8")
    p = subprocess.Popen([sys.executable, "-m", "forgeai", "test", bot.name, "--yes"],
                         cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, start_new_session=True)
    log.close()
    _children[p.pid] = p
    (bot.folder / STATE).write_text(json.dumps({"pid": p.pid, "started": time.time()}),
                                    encoding="utf-8")


def stop(bot: B.Bot) -> None:
    """Ctrl+C for the test process: it stops cleanly (studio.test handles the interrupt)."""
    st = running(bot)
    if st:
        try:
            os.killpg(int(st["pid"]), signal.SIGINT)
        except ProcessLookupError:
            pass


def log_tail(bot: B.Bot, lines: int = 25) -> str:
    try:
        text = (bot.folder / LOG).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[-lines:])
