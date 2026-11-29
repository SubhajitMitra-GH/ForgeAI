"""`python -m forgeai run`: the whole factory, unattended, in one command.

intake -> generate (+lint) -> evalgen -> evaluate round 0 -> [prompt tournament] -> optimize (max 3) -> [fresh exam]
-> report, within a token/time budget (budget.json), then run_manifest.json (owner-approved extra): code version, model versions,
seeds, time and model calls per stage, results. A failing stage is recorded, never hidden;
the run stops only when later stages cannot work without it (no requirements, no agent).
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import subprocess
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import ollama

from .budget import DEFAULT_MINUTES, DEFAULT_PATIENCE, DEFAULT_TOKENS, Budget
from .llm import Settings

CRITICAL = {"intake", "generate"}  # later stages need their output


def _slug(brief: Path) -> str:
    base = brief.parent.name if brief.stem.lower() == "brief" else brief.stem
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or "run"


def _git() -> dict:
    def sh(*cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=10,
                                  cwd=Path(__file__).resolve().parents[1]).stdout.strip()
        except Exception:
            return ""
    commit = sh("git", "rev-parse", "--short", "HEAD")
    return {"commit": commit or "unknown (not a git repo, or no commits yet)",
            "uncommitted_changes": bool(sh("git", "status", "--porcelain", "--", "forgeai", "prompts"))}


def _models(s: Settings) -> dict:
    try:
        installed = {m.model: m.digest[:12] for m in ollama.Client(host=s.host).list().models}
    except Exception:
        installed = {}
    find = lambda n: installed.get(n) or installed.get(f"{n}:latest", "?")  # noqa: E731
    return {"factory_and_judge": {"name": s.model, "digest": find(s.model)},
            "agent": {"name": s.agent_model, "digest": find(s.agent_model)},
            "embeddings": {"name": s.embed_model, "digest": find(s.embed_model)}}


def _calls(out: Path) -> dict:
    by_purpose, calls, failed, seconds = {}, 0, 0, 0.0
    for f in out.rglob("*.jsonl"):
        if f.name == "evalgen_prompts.jsonl":
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "purpose" not in d:
                continue
            calls += 1
            failed += not d.get("ok", True)
            seconds += d.get("seconds", 0)
            by_purpose[d["purpose"]] = by_purpose.get(d["purpose"], 0) + 1
    return {"total": calls, "failed_attempts": failed, "model_seconds": round(seconds),
            "by_purpose": dict(sorted(by_purpose.items(), key=lambda kv: -kv[1]))}


def _results(out: Path) -> dict:
    res = {}
    for d in sorted((out / "rounds").glob("*")) if (out / "rounds").exists() else []:
        f = d / "scorecard.json"
        if f.exists():
            c = json.loads(f.read_text())
            res[d.name] = f"{c['passed']}/{c['total']}"
    return res


def cmd_run(args: argparse.Namespace) -> int:
    from .cli import (cmd_evalgen, cmd_evaluate, cmd_generate, cmd_intake, cmd_optimize,
                      cmd_tournament)

    brief, docs = Path(args.brief), Path(args.docs)
    if not brief.is_file():
        raise FileNotFoundError(f"Brief not found: {brief}")
    if not docs.is_dir():
        raise FileNotFoundError(f"Document folder not found: {docs}")
    out = Path(args.out) if args.out else Path("runs") / _slug(brief)
    if out.exists() and any(out.iterdir()):
        if not args.overwrite:
            raise ValueError(f"{out} already has a run. Use --out NEW_DIR, or --overwrite "
                             f"(the old run is kept as {out}.prev-<time>).")
        out.rename(out.with_name(f"{out.name}.prev-{datetime.now():%Y%m%d-%H%M%S}"))
    out.mkdir(parents=True, exist_ok=True)
    budget = Budget(max_tokens=getattr(args, "budget_tokens", DEFAULT_TOKENS) or None,
                    max_minutes=getattr(args, "budget_minutes", DEFAULT_MINUTES) or None,
                    patience=getattr(args, "patience", DEFAULT_PATIENCE) or None)
    budget.save(out)  # the fix loop and the fresh exam check it (PDF stretch goal)

    if not 0 <= args.max_iterations <= 3:
        raise ValueError("--max-iterations must be 0-3 (the PDF's maximum is 3)")
    quick = args.quick
    max_iter = 1 if quick else args.max_iterations
    manifest = {
        "command": "python -m forgeai run " + " ".join(
            f"--{k.replace('_', '-')} {v}" if not isinstance(v, bool) else f"--{k.replace('_', '-')}"
            for k, v in vars(args).items() if k not in ("func", "command") and v not in (None, False)),
        "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "code": _git(), "python": platform.python_version(), "models": _models(Settings()),
        "settings": {"mode": "auto" if args.auto else "interactive", "quick": quick,
                     "max_iterations": max_iter, "eval_seed": args.seed,
                     "tournament": getattr(args, "tournament", False), "fresh_exam": args.fresh, "fresh_seed": args.fresh_seed if args.fresh else None,
                     "budget": {"tokens": budget.max_tokens, "minutes": budget.max_minutes,
                                "patience": budget.patience}},
        "inputs": {"brief": str(brief), "docs": str(docs)}, "stages": []}

    ns = argparse.Namespace
    stages = [
        ("intake", lambda: cmd_intake(ns(brief=str(brief), docs=str(docs), out=str(out), auto=args.auto))),
        ("generate", lambda: cmd_generate(ns(run=str(out), docs=str(docs)))),
        ("evalgen", lambda: cmd_evalgen(ns(run=str(out), docs=str(docs), seed=args.seed, quick=quick))),
        ("evaluate_round0", lambda: cmd_evaluate(ns(run=str(out), label="round0", no_audit=quick,
                                                    rejudge=False))),
        *([("tournament", lambda: cmd_tournament(ns(run=str(out))))] if getattr(args, "tournament", False) else []),
        ("optimize_and_report", lambda: cmd_optimize(ns(run=str(out), docs=str(docs),
                                                        max_iterations=max_iter, fresh=args.fresh,
                                                        fresh_seed=args.fresh_seed))),
    ]
    t_all = time.monotonic()
    status = 0
    for name, fn in stages:
        print(f"\n===== {name} =====")
        t0 = time.monotonic()
        entry = {"stage": name, "ok": True, "seconds": 0, "note": ""}
        try:
            rc = fn()
            if rc:
                entry["ok"] = False
                entry["note"] = {"generate": "linter found errors in the generated agent",
                                 "evalgen": "fewer than 20 cases survived the checks"}.get(name, f"exit {rc}")
        except Exception as e:  # recorded, shown, never swallowed
            entry.update(ok=False, note=f"{type(e).__name__}: {e}")
            traceback.print_exc()
        entry["seconds"] = round(time.monotonic() - t0)
        manifest["stages"].append(entry)
        if not entry["ok"]:
            print(f"!! stage '{name}' had a problem: {entry['note']}")
            status = 1
            if name in CRITICAL:
                print("!! later stages need this one; stopping. Everything so far is saved.")
                break

    manifest["finished_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest["total_minutes"] = round((time.monotonic() - t_all) / 60, 1)
    manifest["model_calls"] = _calls(out)
    manifest["results"] = _results(out)
    (out / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\n===== done in {manifest['total_minutes']} min =====")
    print(f"Results: {manifest['results']}")
    print(f"Read {out / 'report.md'} (honest report), {out / 'agent.yaml'} (the agent).")
    print(f"Chat with it: python -m forgeai chat --agent {out / 'agent.yaml'}")
    return status
