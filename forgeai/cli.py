"""Command line: `python -m forgeai <command> ...`

  run       --brief FILE --docs DIR [--auto] [--quick] [--fresh]   THE WHOLE FACTORY
  intake    --brief FILE --docs DIR --out DIR [--auto]   brief + folder -> requirements
  generate  --run DIR --docs DIR                         requirements -> agent.yaml (+ lint)
  evalgen   --run DIR --docs DIR [--seed N]              generate the eval set (exam)
  evaluate  --run DIR [--label NAME] [--no-audit]        answer + judge the eval set
  optimize  --run DIR --docs DIR [--fresh]               fix loop (max 3) + report.md
  report    --run DIR                                    rewrite report.md
  lint      --agent FILE                                 check an agent.yaml
  chat      --agent FILE [--question Q] [--json]         talk to any agent.yaml
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from .agent import Agent
from .budget import (DEFAULT_MINUTES, DEFAULT_PATIENCE, DEFAULT_TOKENS, Budget,
                     round_cost)
from .chat import chat_loop, format_result
from .docs import load_folder
from .evalgen import EvalGenerator, evals_markdown
from .evaluate import evaluate, rejudge, scorecard_markdown
from .generator import generate, load_definition, save_definition
from .guard import check_topic
from .intake import requirements_markdown, review_cli, run_intake
from .lint import lint
from .optimizer import run_loop
from .pipeline import cmd_run
from .report import build_report
from .llm import LLM, LLMError, Settings
from .retrieval import Index
from .schemas import AgentResult, EvalSet, Requirements


def cmd_intake(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    brief = Path(args.brief).read_text(encoding="utf-8")
    llm = LLM(log_path=out / "llm_calls.jsonl")
    llm.check_ready()

    t0 = time.monotonic()
    corpus = load_folder(args.docs)
    print(f"Loaded {len(corpus.documents)} documents, skipped {len(corpus.skipped)}.")
    for s in corpus.skipped:
        print(f"  skipped {s.name}: {s.reason}")
    index = Index.build(corpus, llm, cache_dir=out / "index")
    print(f"Indexed {len(index.chunks)} chunks.")

    req = run_intake(brief, corpus, index, llm, auto=args.auto)
    if not args.auto:  # human checkpoint (PDF stretch goal); --auto has nobody to ask
        req = review_cli(req, check=lambda t: check_topic(t, req.brief, index, corpus, llm))
        if req is None:
            print("Cancelled at the review: nothing was built.")
            return 1
    (out / "requirements.json").write_text(req.model_dump_json(indent=2), encoding="utf-8")
    (out / "requirements.md").write_text(requirements_markdown(req), encoding="utf-8")

    u = llm.usage
    print(f"\nWrote {out / 'requirements.json'} and requirements.md")
    print(f"{u.calls} model calls, {u.failures} failed, {time.monotonic() - t0:.0f}s total.")
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    run = Path(args.run)
    req = Requirements.model_validate_json((run / "requirements.json").read_text(encoding="utf-8"))
    llm = LLM(log_path=run / "llm_calls.jsonl")
    llm.check_ready()
    corpus = load_folder(args.docs)
    docs_rel = os.path.relpath(Path(args.docs).resolve(), run.resolve())
    defn, log = generate(req, corpus, llm, name=run.name, docs_rel=docs_rel)
    path = run / "agent.yaml"
    save_definition(defn, path)
    (run / "generation_log.md").write_text(
        "# Generation log\n\n## Tool decisions\n\n" + "\n".join(f"- {d}" for d in log.tool_decisions)
        + "\n\n## Retrieval\n\n" + defn.retrieval.why + "\n\n## Notes\n\n"
        + ("\n".join(f"- {n}" for n in log.notes) or "- none") + "\n", encoding="utf-8")
    print(f"Wrote {path}  (tools: {', '.join(t.name for t in defn.tools) or 'none'})")
    for d in log.tool_decisions:
        print(f"  {d}")
    issues = lint(defn, req, run)
    _print_issues(issues)
    return 1 if any(i.level == "ERROR" for i in issues) else 0


def cmd_evalgen(args: argparse.Namespace) -> int:
    run = Path(args.run)
    req = Requirements.model_validate_json((run / "requirements.json").read_text(encoding="utf-8"))
    defn = load_definition(run / "agent.yaml")
    llm = LLM(log_path=run / "llm_calls.jsonl")
    llm.check_ready()
    t0 = time.monotonic()
    corpus = load_folder(args.docs)
    index = Index.build(corpus, llm, cache_dir=run / "index")  # the intake's index, not the agent's
    prompt_log = run / "evalgen_prompts.jsonl"
    prompt_log.unlink(missing_ok=True)
    print(f"Generating evals for '{defn.name}' (seed {args.seed})...")
    evals = EvalGenerator(req, defn, corpus, index, llm, seed=args.seed, prompt_log=prompt_log,
                          quick=getattr(args, "quick", False)).run()
    (run / "evals.json").write_text(evals.model_dump_json(indent=2), encoding="utf-8")
    (run / "evals.md").write_text(evals_markdown(evals), encoding="utf-8")
    counts = {}
    for c in evals.cases:
        counts[c.type] = counts.get(c.type, 0) + 1
    print(f"Wrote {run / 'evals.json'}: {len(evals.cases)} cases {counts}, "
          f"{len(evals.dropped)} dropped by checks, {time.monotonic() - t0:.0f}s.")
    return 0 if len(evals.cases) >= 20 else 1


def cmd_evaluate(args: argparse.Namespace) -> int:
    run = Path(args.run)
    evals = EvalSet.model_validate_json((run / "evals.json").read_text(encoding="utf-8"))
    out = run / "rounds" / args.label
    out.mkdir(parents=True, exist_ok=True)
    if args.rejudge:  # same saved answers, current judge
        results = [AgentResult.model_validate(a) for a in
                   json.loads((out / "answers.json").read_text(encoding="utf-8"))]
        old = out / "scorecard.json"
        if old.exists():
            old.rename(out / "scorecard.before_rejudge.json")
        card = rejudge(run / "agent.yaml", evals, results, label=args.label,
                       log_path=out / "llm_calls.jsonl", audit=not args.no_audit)
    else:
        card, results = evaluate(run / "agent.yaml", evals, label=args.label,
                                 log_path=out / "llm_calls.jsonl", audit=not args.no_audit)
    (out / "answers.json").write_text(
        "[\n" + ",\n".join(r.model_dump_json(indent=1) for r in results) + "\n]", encoding="utf-8")
    (out / "scorecard.json").write_text(card.model_dump_json(indent=2), encoding="utf-8")
    (out / "scorecard.md").write_text(scorecard_markdown(card), encoding="utf-8")
    print(f"\nPassed {card.passed}/{card.total} ({card.pass_rate:.0%}) in {card.minutes} min. "
          f"Judge audit: {card.judge_audit_accuracy}. Wrote {out / 'scorecard.md'}")
    return 0


def cmd_tournament(args: argparse.Namespace) -> int:
    """Prompt tournament (PDF stretch goal): a second prompt takes the same exam; best wins."""
    from .tournament import run_tournament
    run = Path(args.run)
    if not (run / "rounds" / "round0" / "scorecard.json").exists():
        raise ValueError("run the round 0 test first (forgeai evaluate)")
    budget = Budget.load(run)
    if budget:
        need_t, need_m = round_cost(run / "rounds" / "round0")
        reason = budget.check(run, need_t, need_m, "Prompt tournament")
        if reason:
            budget.skipped.append(reason)
            budget.save(run)
            print(f"{reason}.")
            return 0
    req = Requirements.model_validate_json((run / "requirements.json").read_text(encoding="utf-8"))
    evals = EvalSet.model_validate_json((run / "evals.json").read_text(encoding="utf-8"))
    run_tournament(run, req, evals)
    return 0


def cmd_optimize(args: argparse.Namespace) -> int:
    run = Path(args.run)
    req = Requirements.model_validate_json((run / "requirements.json").read_text(encoding="utf-8"))
    evals = EvalSet.model_validate_json((run / "evals.json").read_text(encoding="utf-8"))
    if not (run / "rounds" / "round0" / "scorecard.json").exists():
        print("No round0 yet: evaluating the agent as generated...")
        args_eval = argparse.Namespace(run=args.run, label="round0", no_audit=False, rejudge=False)
        cmd_evaluate(args_eval)
    run_loop(run, req, evals, max_iterations=args.max_iterations)
    budget = Budget.load(run)
    if args.fresh:
        # the fresh exam = writing a new exam (~40% of a test round) + one test round
        need_t, need_m = round_cost(run / "rounds" / "round0")
        reason = budget.check(run, int(need_t * 1.4), need_m * 1.6, "Fresh exam") if budget else ""
        if reason:
            budget.skipped.append(reason)
            print(f"{reason}.")
        else:
            fresh_exam(run, Path(args.docs), seed=args.fresh_seed)
    if budget:
        budget.save(run)
    (run / "report.md").write_text(build_report(run), encoding="utf-8")
    print(f"Wrote {run / 'iterations.md'} and {run / 'report.md'}")
    return 0


def fresh_exam(run: Path, docs: Path, seed: int) -> None:
    """Owner-approved extra: a NEW exam the loop never saw, run on the final agent."""
    req = Requirements.model_validate_json((run / "requirements.json").read_text(encoding="utf-8"))
    defn = load_definition(run / "agent.yaml")
    llm = LLM(log_path=run / "rounds" / "fresh_gen_calls.jsonl")
    corpus = load_folder(docs)
    index = Index.build(corpus, llm, cache_dir=run / "index")
    print(f"Fresh exam: generating new questions (seed {seed})...")
    fresh = EvalGenerator(req, defn, corpus, index, llm, seed=seed).run(say=lambda m: None)
    (run / "evals_fresh.json").write_text(fresh.model_dump_json(indent=2), encoding="utf-8")
    (run / "evals_fresh.md").write_text(evals_markdown(fresh), encoding="utf-8")
    out = run / "rounds" / "fresh"
    out.mkdir(parents=True, exist_ok=True)
    card, results = evaluate(run / "agent.yaml", fresh, label="fresh",
                             log_path=out / "llm_calls.jsonl", audit=False, say=lambda m: None)
    from .optimizer import _write_round
    _write_round(out, card, results)
    print(f"Fresh exam: {card.passed}/{card.total} ({card.pass_rate:.0%})")


def cmd_report(args: argparse.Namespace) -> int:
    run = Path(args.run)
    (run / "report.md").write_text(build_report(run), encoding="utf-8")
    print(f"Wrote {run / 'report.md'}")
    return 0


def cmd_lint(args: argparse.Namespace) -> int:
    path = Path(args.agent)
    req = Requirements.model_validate_json(
        (path.parent / "requirements.json").read_text(encoding="utf-8"))
    issues = lint(load_definition(path), req, path.parent)
    _print_issues(issues)
    return 1 if any(i.level == "ERROR" for i in issues) else 0


def _print_issues(issues) -> None:
    if not issues:
        print("Lint: OK (no issues)")
    for i in issues:
        print(f"Lint {i}")


def _bot_or_exit(name: str):
    from . import bots
    bot = bots.find(name)
    if not bot:
        raise ValueError(f"no bot called '{name}' (see: ./forge bots)")
    return bot


def cmd_new(args: argparse.Namespace) -> int:
    from . import studio
    studio.banner()
    return 0 if studio.create(args.name) else 1


def cmd_bots(args: argparse.Namespace) -> int:
    from . import studio
    studio.show_bots()
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    from . import studio
    studio.details(_bot_or_exit(args.name))
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    from . import studio
    studio.test(_bot_or_exit(args.name), replace=True if args.yes else None)
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    """The web UI (PDF stretch goal: Streamlit), on this computer only (127.0.0.1)."""
    import subprocess
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(root) + os.pathsep + os.environ.get("PYTHONPATH", "")}
    print(f"ForgeAI web UI: http://localhost:{args.port}   (Ctrl+C here to stop)")
    try:
        return subprocess.call(
            [sys.executable, "-m", "streamlit", "run", str(root / "forgeai" / "web.py"),
             "--server.address", "127.0.0.1", "--server.port", str(args.port),
             "--server.headless", "true" if args.no_browser else "false"], cwd=root, env=env)
    except KeyboardInterrupt:
        return 0


def cmd_delete(args: argparse.Namespace) -> int:
    from . import studio
    studio.delete(_bot_or_exit(args.name))
    return 0


def cmd_chat(args: argparse.Namespace) -> int:
    if not (args.bot or args.agent):
        raise ValueError("give a bot name (./forge chat NAME) or --agent FILE")
    path = _bot_or_exit(args.bot).agent if args.bot else Path(args.agent)
    if not args.question and not args.model:  # interactive: the studio chat
        from . import studio
        studio.chat(agent_path=path)
        return 0
    model = args.model or load_definition(path).model  # the definition names its model
    llm = LLM(Settings(model=model), log_path=path.parent / "chat_calls.jsonl")
    llm.check_ready()
    agent = Agent.load(path, llm)
    if args.question:
        r = agent.ask(args.question)
        print(r.model_dump_json(indent=2) if args.json else format_result(r))
        return 0 if not r.error else 1
    chat_loop(agent)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="forgeai", description="ForgeAI: the agent that builds agents")
    sub = p.add_subparsers(dest="command")
    pf = sub.add_parser("run", help="THE WHOLE FACTORY in one command (intake -> report)")
    pf.add_argument("--brief", required=True, help="text file with the one-paragraph brief")
    pf.add_argument("--docs", required=True, help="folder of documents")
    pf.add_argument("--out", help="output folder (default: runs/<name>)")
    pf.add_argument("--auto", action="store_true", help="unattended: no questions to a human")
    pf.add_argument("--quick", action="store_true",
                    help="faster: 20 questions, 1 fix round, no judge audit (~20-25 min)")
    pf.add_argument("--fresh", action="store_true", help="also run a fresh, never-tuned exam")
    pf.add_argument("--max-iterations", type=int, default=3)
    pf.add_argument("--seed", type=int, default=7, help="exam seed")
    pf.add_argument("--fresh-seed", type=int, default=1001)
    pf.add_argument("--overwrite", action="store_true", help="replace an existing run (old one kept)")
    pf.add_argument("--tournament", action="store_true",
                    help="prompt tournament: a second prompt takes the same exam, the best one "
                         "wins (+1 test round, ~15-17 min)")
    pf.add_argument("--budget-tokens", type=int, default=DEFAULT_TOKENS,
                    help=f"token budget for the whole run (default {DEFAULT_TOKENS:,}; 0 = no limit)")
    pf.add_argument("--budget-minutes", type=float, default=DEFAULT_MINUTES,
                    help=f"time budget in minutes (default {DEFAULT_MINUTES}; 0 = no limit)")
    pf.add_argument("--patience", type=int, default=DEFAULT_PATIENCE,
                    help="stop after this many fix rounds in a row with no gain "
                         f"(default {DEFAULT_PATIENCE}; 0 = off)")
    pf.set_defaults(func=cmd_run)

    pi = sub.add_parser("intake", help="read brief + folder, ask questions, write requirements")
    pi.add_argument("--brief", required=True, help="text file with the one-paragraph brief")
    pi.add_argument("--docs", required=True, help="folder of documents")
    pi.add_argument("--out", required=True, help="output folder for this run")
    pi.add_argument("--auto", action="store_true", help="unattended: no questions to a human")
    pi.set_defaults(func=cmd_intake)

    pg = sub.add_parser("generate", help="requirements + docs -> agent.yaml (then lint)")
    pg.add_argument("--run", required=True, help="run folder containing requirements.json")
    pg.add_argument("--docs", required=True, help="folder of documents")
    pg.set_defaults(func=cmd_generate)

    pe = sub.add_parser("evalgen", help="generate the eval set (exam) for a run")
    pe.add_argument("--run", required=True, help="run folder with requirements.json + agent.yaml")
    pe.add_argument("--docs", required=True, help="folder of documents")
    pe.add_argument("--seed", type=int, default=7)
    pe.set_defaults(func=cmd_evalgen)

    pv = sub.add_parser("evaluate", help="run the eval set against the agent and score it")
    pv.add_argument("--run", required=True, help="run folder with agent.yaml + evals.json")
    pv.add_argument("--label", default="round0", help="name of this round's output folder")
    pv.add_argument("--no-audit", action="store_true", help="skip the judge audit")
    pv.add_argument("--rejudge", action="store_true",
                    help="re-score this round's saved answers with the current judge")
    pv.set_defaults(func=cmd_evaluate)

    po = sub.add_parser("optimize", help="critic-optimizer loop (max 3 iterations) + report")
    po.add_argument("--run", required=True)
    po.add_argument("--docs", required=True, help="folder of documents (for the fresh exam)")
    po.add_argument("--max-iterations", type=int, default=3,
                    help="the PDF's maximum is 3")
    po.add_argument("--fresh", action="store_true", help="also run a fresh, never-tuned exam")
    po.add_argument("--fresh-seed", type=int, default=1001)
    po.set_defaults(func=cmd_optimize)

    pt = sub.add_parser("tournament", help="prompt tournament on a run that has a round 0 test")
    pt.add_argument("--run", required=True)
    pt.set_defaults(func=cmd_tournament)

    pr = sub.add_parser("report", help="(re)write report.md from a run folder")
    pr.add_argument("--run", required=True)
    pr.set_defaults(func=cmd_report)

    pl = sub.add_parser("lint", help="check an agent.yaml without running it")
    pl.add_argument("--agent", required=True)
    pl.set_defaults(func=cmd_lint)

    pc = sub.add_parser("chat", help="chat with a bot (by name) or any generated agent.yaml")
    pc.add_argument("bot", nargs="?", help="bot name or number from `bots`")
    pc.add_argument("--agent", help="path to any agent.yaml")
    pc.add_argument("--question", help="ask one question and exit")
    pc.add_argument("--json", action="store_true", help="with --question: print full JSON result")
    pc.add_argument("--model", help="override the model named in the definition")
    pc.set_defaults(func=cmd_chat)

    pn = sub.add_parser("new", help="create a bot step by step (terminal app)")
    pn.add_argument("name", nargs="?")
    pn.set_defaults(func=cmd_new)
    sub.add_parser("bots", help="list all bots").set_defaults(func=cmd_bots)
    for cmd, fn, what in (("show", cmd_show, "details of a bot"),
                          ("test", cmd_test, "quick exam + report for a bot (~25 min)"),
                          ("delete", cmd_delete, "delete one of your bots")):
        sp = sub.add_parser(cmd, help=what)
        sp.add_argument("name")
        sp.set_defaults(func=fn)
        if cmd == "test":
            sp.add_argument("--yes", action="store_true", help="replace old results without asking")
    sub.add_parser("setup", help="choose local models or Groq's free online models").set_defaults(
        func=lambda a: 0 if __import__("forgeai.firstrun", fromlist=["x"]).run_setup() else 1)
    pw = sub.add_parser("web", help="open the web UI in your browser (this computer only)")
    pw.add_argument("--port", type=int, default=8501)
    pw.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    pw.set_defaults(func=cmd_web)

    argv = sys.argv[1:] if argv is None else argv
    from . import firstrun
    firstrun.load()  # the saved choice (local / Groq); real environment variables win
    first_word = argv[0] if argv else ""
    if (first_word in ("", "new", "chat", "web") and not firstrun.configured()
            and sys.stdin.isatty()):  # first time a person uses it: ask local or online
        firstrun.run_setup()
    if not argv:  # no command: the terminal app
        from .studio import run_studio
        return run_studio()
    args = p.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)  # progress shows live even when piped to a file
    try:
        return args.func(args)
    except (LLMError, FileNotFoundError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
