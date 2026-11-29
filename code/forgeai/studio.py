"""ForgeAI Studio: the terminal app (owner-requested; the PDF allows "a CLI dialogue").

Start it with `./forge` (or `python -m forgeai` with no command). Menu: create a bot from
files / folders / links + a short description, list bots, chat, test (quick exam + report),
details, delete. Every step reuses the factory's own stages; nothing here changes how bots
are built, tested or judged.
"""

from __future__ import annotations

import argparse
import shutil
import time
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from . import bots as B
from .agent import Agent
from .generator import load_definition
from .llm import LLM, LLMError, Settings
from .schemas import AgentResult, Requirements

console = Console(highlight=False)

BANNER = [
    "███████╗ ██████╗ ██████╗  ██████╗ ███████╗     █████╗ ██╗",
    "██╔════╝██╔═══██╗██╔══██╗██╔════╝ ██╔════╝    ██╔══██╗██║",
    "█████╗  ██║   ██║██████╔╝██║  ███╗█████╗      ███████║██║",
    "██╔══╝  ██║   ██║██╔══██╗██║   ██║██╔══╝      ██╔══██║██║",
    "██║     ╚██████╔╝██║  ██║╚██████╔╝███████╗    ██║  ██║██║",
    "╚═╝      ╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚══════╝    ╚═╝  ╚═╝╚═╝",
]
HEAT = ["#ffd166", "#ffb347", "#ff8c42", "#ff6b35", "#e8462a", "#c0392b"]  # forge-fire gradient
ACCENT = "#ff8c42"
ONLINE_NO_TEST = ("Testing is local only: one test makes hundreds of model calls, far more than "
                  "Groq's free daily limit. Switch to local models (`./forge setup`) to test.")

MENU = [("1", "Create a new bot", "from your files, folders or links"),
        ("2", "My bots", "see every bot you can use"),
        ("3", "Chat with a bot", "ask it questions"),
        ("4", "Test a bot", "quick exam + honest report (~25 min, laptop busy)"),
        ("5", "Bot details", "what it covers, refuses, its documents and score"),
        ("6", "Delete a bot", ""),
        ("h", "Help", ""),
        ("q", "Quit", "")]


# ---------------------------------------------------------------- look


def banner() -> None:
    console.print()
    for line, colour in zip(BANNER, HEAT):
        console.print(Text("  " + line, style=f"bold {colour}"))
    console.print(Text("  the agent that builds agents", style="italic #bbbbbb"),
                  Text("· runs 100% on your laptop", style="dim"))
    console.print()


def menu() -> str:
    t = Table.grid(padding=(0, 2))
    for key, label, hint in MENU:
        t.add_row(Text(f" {key} ", style=f"bold black on {ACCENT}"), Text(label, style="bold"),
                  Text(hint, style="dim"))
    console.print(Panel(t, border_style=ACCENT, title="[bold]menu[/]", title_align="left",
                        padding=(1, 2)))
    return Prompt.ask(Text("choose", style=f"bold {ACCENT}"),
                      choices=[k for k, _, _ in MENU], show_choices=False, default="2")


def ok(msg: str) -> None:
    console.print(Text("✔ ", style="bold green") + Text(msg))


def warn(msg: str) -> None:
    console.print(Text("! ", style="bold yellow") + Text(msg, style="yellow"))


def fail(msg: str) -> None:
    console.print(Text("✘ ", style="bold red") + Text(msg, style="red"))


def step(n: int, total: int, msg: str) -> None:
    console.print()
    console.rule(Text(f" step {n}/{total} · {msg} ", style=f"bold {ACCENT}"), style="#555555",
                 align="left")


def free_big_model() -> None:
    """Unload the factory/judge model from memory once a bot is built (it holds ~7.6 GB)."""
    s = Settings()
    if s.backend != "ollama":
        return
    try:
        import ollama
        ollama.Client(host=s.host, timeout=10).generate(model=s.model, prompt="", keep_alive=0)
    except Exception:
        pass


# ---------------------------------------------------------------- list / pick


def bots_table(bots: list[B.Bot]) -> Table:
    t = Table(border_style="#555555", header_style=f"bold {ACCENT}", expand=False)
    for col in ("#", "name", "type", "documents", "tools", "tested", "created"):
        t.add_column(col, no_wrap=col in ("name", "created"))
    for i, b in enumerate(bots, 1):
        docs = f"{len(b.documents)} file{'s' * (len(b.documents) != 1)}"
        t.add_row(str(i), Text(b.name, style="bold"),
                  Text("demo", style="cyan") if b.kind == "demo" else Text("mine", style="green"),
                  docs, ", ".join(b.tools) or "-", b.score or Text("not yet", style="dim"),
                  b.created or "-")
    return t


def show_bots() -> list[B.Bot]:
    bots = B.list_bots()
    if not bots:
        warn("No bots yet. Choose 1 to create one.")
    else:
        console.print(bots_table(bots))
    return bots


def pick(action: str, name: str | None = None) -> B.Bot | None:
    if name:
        bot = B.find(name)
        if not bot:
            fail(f"No bot called '{name}'. Run `./forge bots` to see them.")
        return bot
    if not show_bots():
        return None
    while True:
        key = Prompt.ask(f"Which bot to {action}? (number or name, Enter to go back)", default="")
        if not key:
            return None
        bot = B.find(key)
        if bot:
            return bot
        fail(f"No bot '{key}'.")


# ---------------------------------------------------------------- create


def _ask_lines(intro: str, example: str) -> list[str]:
    console.print(Text(intro))
    if example:
        console.print(Text(example, style="dim"))
    lines = []
    while True:
        try:
            line = input("  › ").strip()
        except EOFError:
            break
        if not line:
            break
        lines.append(line)
    return lines


def create(name: str | None = None) -> B.Bot | None:
    from .cli import cmd_generate, cmd_intake
    total = 5
    step(1, total, "name")
    while True:
        raw = name or Prompt.ask("Bot name (e.g. leave-policy-helper; Enter to cancel)", default="")
        if not raw:
            return None
        name, problem = B.clean_name(raw), None
        problem = B.check_new_name(name)
        if not problem:
            break
        fail(problem)
        name = None
    folder = B.BOTS_DIR / name
    docs_dir = folder / "docs"
    built = False
    try:
        step(2, total, "documents")
        while True:
            sources = _ask_lines(
                "Give the documents: file paths, folder paths, or direct links to files. "
                "One per line, empty line when done.\nTip: drag a file from Finder into this "
                "window to paste its path. Supported: PDF (with text), CSV, TSV, TXT, MD, DOCX.",
                "  e.g.  ~/Downloads/leave-policy.pdf   or   https://example.org/handbook.pdf")
            if not sources:
                warn("No documents given; cancelled.")
                return None
            with console.status("collecting documents..."):
                added = B.collect(sources, docs_dir, say=warn)
            if added:
                ok(f"{len(added)} document(s): {', '.join(added)}")
                if not Confirm.ask("Add more documents?", default=False):
                    break
            else:
                fail("Nothing usable was added. Try again.")

        step(3, total, "describe the bot (the brief)")
        while True:
            brief = " ".join(_ask_lines(
                "In 2-4 sentences: what is the bot for, who will use it, how should it answer, "
                "and what must it NOT answer? Empty line when done.",
                "  e.g.  An assistant for new staff about our leave and travel policy. Short, friendly "
                "answers that name the policy section. It must not advise on salary or legal disputes."))
            if len(brief.split()) >= 8:
                break
            fail("Please write at least one full sentence (8+ words): the factory checks your "
                 "documents against it.")
        (folder / "brief.txt").write_text(brief + "\n", encoding="utf-8")
        B.write_meta(folder, sources)

        step(4, total, "interview + groundability check")
        console.print(Text("ForgeAI reads your documents, checks which parts of your request they "
                           "really support, then asks up to 5 questions.\nPress Enter to accept a "
                           "suggested answer. This step takes a few minutes.", style="dim"))
        rc = cmd_intake(argparse.Namespace(brief=str(folder / "brief.txt"), docs=str(docs_dir),
                                           out=str(folder), auto=False))
        if rc:
            raise RuntimeError("the interview step failed")

        step(5, total, "building the bot")
        rc = cmd_generate(argparse.Namespace(run=str(folder), docs=str(docs_dir)))
        built = (folder / "agent.yaml").is_file()
        if not built:
            raise RuntimeError("the bot could not be built")
        if rc:
            warn("The checker found problems in the bot (listed above). It is saved; test it "
                 "before relying on it.")
    except KeyboardInterrupt:
        console.print()
        warn("Cancelled.")
    except (RuntimeError, LLMError, ValueError, OSError) as e:
        fail(f"Could not create the bot: {e}")
    finally:
        if not built and folder.exists():
            shutil.rmtree(folder)  # nothing half-built is left behind
    if not built:
        return None
    free_big_model()
    bot = B.find(name)
    console.print()
    details(bot)
    ok(f"Bot '{name}' saved in {folder}")
    if Confirm.ask("Test it now? It writes a 20-question exam, grades the bot, fixes it once and "
                   "writes a report. About 25 minutes; the laptop will be busy.", default=False):
        test(bot)
    if Confirm.ask(f"Chat with '{name}' now?", default=True):
        chat(bot)
    return bot


# ---------------------------------------------------------------- details / delete / test


def details(bot: B.Bot) -> None:
    lines = Text()
    lines.append("Covers: ", style="bold")
    lines.append((bot.scope or "-").strip() + "\n")
    req_path = bot.folder / "requirements.json"
    if req_path.is_file():
        req = Requirements.model_validate_json(req_path.read_text(encoding="utf-8"))
        lines.append("Answers about: ", style="bold")
        lines.append(", ".join(req.must_answer_topics) + "\n")
        lines.append("Refuses: ", style="bold")
        lines.append(", ".join(req.must_refuse_topics) + "\n")
        gaps = [c.topic for c in req.groundability if c.status == "not_covered"]
        if gaps:
            lines.append("Asked for but NOT in the documents: ", style="bold yellow")
            lines.append(", ".join(gaps) + "\n", style="yellow")
    lines.append("Documents: ", style="bold")
    lines.append((", ".join(bot.documents) or "-") + "\n")
    lines.append("Tools: ", style="bold")
    lines.append((", ".join(bot.tools) or "none") + "\n")
    lines.append("Tested: ", style="bold")
    lines.append(bot.score or "not yet")
    if (bot.folder / "report.md").is_file():
        lines.append(f"   report: {bot.folder / 'report.md'}", style="dim")
    console.print(Panel(lines, title=f"[bold]{bot.name}[/] [dim]({bot.kind})[/]",
                        border_style=ACCENT, padding=(1, 2)))


def delete(bot: B.Bot) -> None:
    if bot.kind == "demo":
        fail(f"'{bot.name}' is a demo: the assignment's required proof. It cannot be deleted here.")
        return
    typed = Prompt.ask(f"This removes '{bot.name}' and its copied documents for good. "
                       f"Type the name to confirm (Enter to cancel)", default="")
    if typed.strip() != bot.name:
        warn("Not deleted.")
        return
    B.delete(bot)
    ok(f"Deleted '{bot.name}'.")


def test(bot: B.Bot, replace: bool | None = None) -> None:
    """replace: None = ask before replacing old results; True = replace without asking."""
    from .cli import cmd_evalgen, cmd_evaluate, cmd_optimize
    if bot.kind == "demo":
        fail("Demos are the committed proof; re-test them with the full `forgeai run` command.")
        return
    if Settings().backend == "groq":
        fail(ONLINE_NO_TEST)
        return
    run = bot.folder
    if (run / "rounds").exists():
        if replace is None:
            replace = Confirm.ask("This bot was tested before. Replace the old test results?",
                                  default=False)
        if not replace:
            return
        B.clear_test_results(run)
    docs = str((run / load_definition(run / "agent.yaml").documents).resolve())
    ns = argparse.Namespace
    t0 = time.monotonic()
    try:
        step(1, 3, "writing the exam (20 questions from your documents)")
        cmd_evalgen(ns(run=str(run), docs=docs, seed=7, quick=True))
        step(2, 3, "the bot answers, the judge grades")
        cmd_evaluate(ns(run=str(run), label="round0", no_audit=True, rejudge=False))
        step(3, 3, "one targeted fix, re-test, report")
        cmd_optimize(ns(run=str(run), docs=docs, max_iterations=1, fresh=False, fresh_seed=1001))
    except KeyboardInterrupt:
        console.print()
        warn("Test stopped. The bot itself is unchanged unless a fix was already kept.")
        return
    free_big_model()
    ok(f"Tested in {(time.monotonic() - t0) / 60:.0f} min. Report: {run / 'report.md'}")
    details(B.find(bot.name))


# ---------------------------------------------------------------- chat


def render(r: AgentResult) -> None:
    if r.error:
        fail(f"The bot could not answer: {r.error}")
        return
    body = Text(r.answer or "(empty answer)")
    foot = Text()
    if r.sources:
        foot.append("sources  ", style="bold dim")
        foot.append("; ".join(s.doc if s.id.startswith("tool:") else
                              s.doc + (f" p.{s.page}" if s.page else "") for s in r.sources),
                    style="dim")
    if r.tool_calls:
        foot.append("\ntools    ", style="bold dim")
        foot.append("; ".join(f"{c.tool}({c.input})" for c in r.tool_calls), style="dim")
    if r.invalid_citations:
        foot.append(f"\nwarning: cited passages it was never shown: {r.invalid_citations}",
                    style="yellow")
    title = "[bold red]refused[/]" if r.refused else "[bold green]answer[/]"
    console.print(Panel(Text.assemble(body, "\n\n", foot) if foot else body, title=title,
                        title_align="left", subtitle=f"[dim]{r.seconds:.0f}s[/]",
                        subtitle_align="right", border_style="red" if r.refused else "green",
                        padding=(0, 1)))


def chat(bot: B.Bot | None = None, agent_path: Path | None = None) -> None:
    path = agent_path or bot.agent
    bot = bot or next((b for b in B.list_bots() if b.folder.resolve() == path.parent.resolve()),
                      None)
    defn = load_definition(path)
    llm = LLM(Settings(model=defn.model), log_path=path.parent / "chat_calls.jsonl")
    try:
        llm.check_ready()
    except LLMError as e:
        fail(str(e))
        return
    with console.status("loading the bot..."):
        agent = Agent.load(path, llm)
    console.print(Panel(Text.assemble(
        (defn.name, "bold"), f"  ·  {len(agent.corpus.documents)} documents  ·  tools: ",
        (", ".join(agent.tools) or "none"), "\n",
        ("Type a question. /help for commands, /quit to leave.", "dim")),
        border_style=ACCENT, padding=(0, 1)))
    history: list[tuple[str, str]] = []
    while True:
        try:
            q = Prompt.ask(Text("you", style=f"bold {ACCENT}")).strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            return
        if not q:
            continue
        if q in ("/quit", "/exit", "/q"):
            return
        if q == "/help":
            console.print(Text("/quit  leave the chat\n/clear  forget the conversation so far\n"
                               "/about  what this bot covers", style="dim"))
            continue
        if q == "/clear":
            history.clear()
            ok("Conversation cleared.")
            continue
        if q == "/about":
            if bot:
                details(bot)
            else:
                console.print(Text(defn.system_prompt.get("scope", "-")))
            continue
        try:
            with console.status("thinking... (about 10 s on a laptop)"):
                r = agent.ask(q, history)
        except KeyboardInterrupt:
            warn("Stopped.")
            continue
        render(r)
        if not r.error:
            history.append((q, r.answer))


# ---------------------------------------------------------------- help + main loop


def help_text() -> None:
    console.print(Panel(Text.assemble(
        ("How it works\n", "bold"),
        "1. You give documents and a short description of the bot you want.\n"
        "2. ForgeAI checks what your documents can really support and asks up to 5 questions.\n"
        "3. It builds the bot: instructions, search settings, and only the tools it needs.\n"
        "4. Optional: it tests the bot with an exam made from your documents and writes a report.\n\n",
        ("Commands (outside the menu)\n", "bold"),
        "./forge                 this menu\n"
        "./forge new             create a bot\n"
        "./forge bots            list bots\n"
        "./forge chat NAME       chat with a bot\n"
        "./forge show NAME       bot details\n"
        "./forge test NAME       quick exam + report (~25 min)\n"
        "./forge delete NAME     delete one of your bots\n"
        "./forge web             the same, in your browser\n"
        "./forge run --brief F --docs D --auto    the full unattended factory (reviewers)\n\n",
        ("Good to know\n", "bold"),
        "Answers take ~10 s: the AI runs on this laptop, not in the cloud.\n"
        "Scanned PDFs (pictures of text) cannot be read. Web pages are not supported; "
        "use direct links to files."), border_style="#555555", padding=(1, 2)))


def run_studio() -> int:
    banner()
    try:
        LLM().check_ready()
    except LLMError as e:
        fail(str(e))
        console.print(Text("Start Ollama in another terminal with:  ollama serve", style="dim"))
        return 2
    while True:
        try:
            choice = menu()
        except (EOFError, KeyboardInterrupt):
            console.print()
            return 0
        try:
            if choice == "1":
                create()
            elif choice == "2":
                show_bots()
            elif choice == "3":
                bot = pick("chat with")
                if bot:
                    chat(bot)
            elif choice == "4":
                bot = pick("test")
                if bot:
                    test(bot)
            elif choice == "5":
                bot = pick("show")
                if bot:
                    details(bot)
            elif choice == "6":
                bot = pick("delete")
                if bot:
                    delete(bot)
            elif choice == "h":
                help_text()
            elif choice == "q":
                return 0
        except KeyboardInterrupt:
            console.print()
            warn("Back to the menu.")
