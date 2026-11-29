"""Budget enforcement (PDF stretch goal): a token and time budget per run, with early stopping
when a fix round stops paying for itself.

- The budget is set when a run starts (`forgeai run --budget-tokens N --budget-minutes M`) and
  saved in `budget.json` in the run folder, with the start time.
- Spent tokens = every model call logged in the run folder so far (prompt + output tokens).
- Before each fix round, and before the fresh exam, the cost is estimated from the last test
  round. If it would go over the budget, the step is skipped and the reason is recorded.
- After each fix round: if `patience` rounds in a row gained no passed case, the loop stops
  (they cost a full test round each and bought nothing).
Everything is written back to budget.json and shown in the report.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

FILE = "budget.json"
DEFAULT_TOKENS = 800_000  # a full run with the fresh exam used 405K (MARPOL) and 567K (port-call)
DEFAULT_MINUTES = 150     # those runs took 64-79 min on an M4 laptop
DEFAULT_PATIENCE = 2      # rounds in a row with no gain before stopping
SKIP_LOGS = {"evalgen_prompts.jsonl", "chat_calls.jsonl"}  # copies / not part of the run


@dataclass
class Budget:
    max_tokens: int | None = DEFAULT_TOKENS
    max_minutes: float | None = DEFAULT_MINUTES
    patience: int | None = DEFAULT_PATIENCE
    started: float = field(default_factory=time.time)
    stopped: str = ""  # why the loop stopped early (empty: it did not)
    skipped: list[str] = field(default_factory=list)  # steps skipped to stay in budget
    spent_tokens: int = 0
    spent_minutes: float = 0.0

    # ---- persistence
    @classmethod
    def load(cls, run: Path) -> Budget | None:
        p = run / FILE
        if not p.is_file():
            return None
        return cls(**json.loads(p.read_text(encoding="utf-8")))

    def save(self, run: Path) -> None:
        self.spent_tokens = tokens_used(run)
        self.spent_minutes = round(self.minutes(), 1)
        (run / FILE).write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    # ---- measuring
    def minutes(self) -> float:
        return (time.time() - self.started) / 60

    def check(self, run: Path, need_tokens: int, need_minutes: float, what: str) -> str:
        """'' if `what` fits in the budget, else the reason it does not."""
        used = tokens_used(run)
        if self.max_tokens and used + need_tokens > self.max_tokens:
            return (f"{what} skipped: token budget. Used {used:,} of {self.max_tokens:,}; "
                    f"it needs about {need_tokens:,} more")
        if self.max_minutes and self.minutes() + need_minutes > self.max_minutes:
            return (f"{what} skipped: time budget. {self.minutes():.0f} of {self.max_minutes:.0f} "
                    f"min used; it needs about {need_minutes:.0f} more")
        return ""


def _calls(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "purpose" in d:
            yield d


def tokens_used(folder: Path) -> int:
    return sum(d.get("prompt_tokens", 0) + d.get("output_tokens", 0)
               for f in folder.rglob("*.jsonl") if f.name not in SKIP_LOGS for d in _calls(f))


def round_cost(round_dir: Path) -> tuple[int, float]:
    """Tokens and minutes one test round took (its call log), to estimate the next one."""
    log = round_dir / "llm_calls.jsonl"
    if not log.is_file():
        return 0, 0.0
    calls = list(_calls(log))
    return (sum(d.get("prompt_tokens", 0) + d.get("output_tokens", 0) for d in calls),
            sum(d.get("seconds", 0) for d in calls) / 60)


def markdown(b: Budget) -> list[str]:
    """The report's budget section."""
    lim_t = f"{b.max_tokens:,}" if b.max_tokens else "no limit"
    lim_m = f"{b.max_minutes:.0f} min" if b.max_minutes else "no limit"
    pat = (f"stop after {b.patience} fix rounds in a row with no gain" if b.patience
           else "off")
    out = ["## Budget", "",
           "| | Limit | Used |", "|---|---|---|",
           f"| Tokens (all model calls) | {lim_t} | {b.spent_tokens:,} |",
           f"| Time | {lim_m} | {b.spent_minutes:.0f} min |",
           "", f"- **Early stopping:** {pat}."]
    out.append(f"- **Stopped early:** {b.stopped}." if b.stopped
               else "- **Stopped early:** no.")
    for s in b.skipped:
        out.append(f"- **Skipped:** {s}.")
    return out + [""]
