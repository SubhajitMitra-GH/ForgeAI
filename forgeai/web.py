"""ForgeAI web UI (PDF stretch goal: "a simple web UI (Streamlit/Gradio) for the factory and
the chat runner").

Start it with `./forge web`, then open http://localhost:8501 (this computer only).
It shows the same bots as the terminal app (bots/ plus the demos in runs/) and reuses the
factory's own stages: nothing here changes how bots are built, tested or judged.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import os
import re
import secrets
import shutil
import time
from datetime import datetime
from pathlib import Path

import streamlit as st

from forgeai import firstrun

HOSTED = os.environ.get("FORGE_HOSTED") == "1"
if not HOSTED:
    firstrun.load()  # local or Groq, as chosen in `./forge setup`

from forgeai import bots as B
from forgeai import jobs
from forgeai.agent import Agent
from forgeai.cli import cmd_generate
from forgeai.docs import MAX_FILE_MB, load_folder
from forgeai.generator import load_definition
from forgeai.guard import check_topic
from forgeai.intake import (apply_review, finish_intake, requirements_markdown, split_topics,
                            start_intake)
from forgeai.llm import LLM, LLMError, Settings, use_visitor_key
from forgeai.retrieval import Index
from forgeai.schemas import AgentResult, Clarification, Requirements, YesNo
from forgeai.studio import ONLINE_NO_TEST, free_big_model

ONLINE = HOSTED or Settings().backend == "groq"
INSTALL = ("curl -fsSL https://raw.githubusercontent.com/SubhajitMitra-GH/ForgeAI/main/"
           "scripts/install.sh | bash")
VISITORS = Path(os.environ.get("FORGE_VISITORS_DIR") or B.ROOT / "bots" / "web")  # per visitor
VISITOR_RE = re.compile(r"^[0-9a-f]{16}$")
MAX_BOTS = 3  # per visitor on the hosted website
KEEP_DAYS = 2
STATUS_BADGE = {"covered": ":green-badge[covered]", "partial": ":orange-badge[partly covered]",
                "tool": ":blue-badge[live tool]", "not_covered": ":red-badge[not in the documents]"}
FILE_TYPES = sorted(t.lstrip(".") for t in B.SUPPORTED)
MARK = ('<svg class="fg-mark" viewBox="0 0 32 32" aria-hidden="true">'
        '<rect x="1" y="1" width="30" height="30" rx="8" fill="#1f1a16" stroke="#3a2a1e"/>'
        '<path d="M16 6.5c.9 4.6 3.4 7.1 8 8-4.6.9-7.1 3.4-8 8-.9-4.6-3.4-7.1-8-8 4.6-.9 '
        '7.1-3.4 8-8z" fill="#ff8a3d"/><circle cx="23.5" cy="23.5" r="1.6" fill="#ffb27a"/></svg>')
CSS = """
<style>
:root{--fg-accent:#ff8a3d; --fg-muted:#a3a19c; --fg-line:#2a2d33; --fg-panel:#17191c;
  --fg-accent-soft:rgba(255,138,61,.12);}
[data-testid="stMainBlockContainer"]{max-width:1120px; padding-top:2.2rem; padding-bottom:4rem;}
.fg-head{display:flex; align-items:center; gap:.75rem; flex-wrap:wrap;
  padding-bottom:1rem; margin-bottom:1.4rem; border-bottom:1px solid var(--fg-line);}
.fg-mark{width:34px; height:34px; flex:none;}
.fg-word{font-weight:700; font-size:1.4rem; letter-spacing:-.02em; line-height:1;}
.fg-word span{color:var(--fg-accent);}
.fg-tag{color:var(--fg-muted); font-size:.92rem;}
.fg-mode{margin-left:auto; font-size:.8rem; font-weight:600; color:var(--fg-accent);
  background:var(--fg-accent-soft); padding:.3rem .7rem; border-radius:999px; white-space:nowrap;}
.fg-steps{display:flex; gap:.4rem; margin:.2rem 0 1.4rem; flex-wrap:wrap;}
.fg-step{display:flex; align-items:center; gap:.5rem; font-size:.85rem; color:var(--fg-muted);
  padding:.35rem .8rem .35rem .4rem; border-radius:999px; border:1px solid var(--fg-line);}
.fg-step b{display:grid; place-items:center; width:1.4rem; height:1.4rem; border-radius:50%;
  font-size:.75rem; background:var(--fg-panel); color:var(--fg-muted);}
.fg-step.done b{background:var(--fg-accent-soft); color:var(--fg-accent);}
.fg-step.now{color:#ecebe8; border-color:var(--fg-accent);}
.fg-step.now b{background:var(--fg-accent); color:#111214;}
.fg-empty{border:1px solid var(--fg-line); border-radius:14px; padding:1.4rem 1.5rem;
  background:var(--fg-panel); margin:.5rem 0 1rem;}
.fg-empty h4{margin:0 0 .35rem; font-size:1.1rem;}
.fg-empty p{margin:0; color:var(--fg-muted); max-width:70ch; line-height:1.55;}
[data-testid="stMetricValue"]{font-variant-numeric:tabular-nums;}
@media (max-width:640px){
  [data-testid="stMainBlockContainer"]{padding-top:1.2rem;}
  .fg-tag{display:none;} .fg-step{font-size:.78rem;}
}
</style>
"""
STEPS = ["Documents", "Questions", "Review", "Ready"]


# ---------------------------------------------------------------- shared helpers


def md(text: str) -> str:
    """Model text shown as markdown: a '$' would otherwise start a maths formula."""
    return (text or "").replace("$", r"\$")


def header() -> None:
    mode = "Online · Groq" if ONLINE else "Local models"
    st.markdown(CSS + f'<div class="fg-head">{MARK}<span class="fg-word">Forge<span>AI</span>'
                '</span><span class="fg-tag">the agent that builds agents</span>'
                f'<span class="fg-mode">{mode}</span></div>', unsafe_allow_html=True)


def steps(now: int, note: str) -> None:
    """Where the user is in creating a bot (1-4), with what this step is for."""
    items = "".join(
        f'<div class="fg-step {"now" if i == now else "done" if i < now else ""}">'
        f'<b>{"✓" if i < now else i}</b>{label}</div>' for i, label in enumerate(STEPS, 1))
    st.markdown(f'<div class="fg-steps" aria-label="Step {now} of 4">{items}</div>',
                unsafe_allow_html=True)
    st.caption(note)


# ---------------------------------------------------------------- hosted website


@st.cache_resource(ttl=3600, show_spinner=False)
def remove_old_visitors() -> None:
    """Hosted: visitors' bots are deleted after KEEP_DAYS (checked at most once an hour)."""
    if VISITORS.is_dir():
        cutoff = time.time() - KEEP_DAYS * 86400
        for d in VISITORS.iterdir():
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)


def visitor_setup() -> None:
    """Hosted: this visitor's private bots folder (kept in the link) and their own key."""
    vid = st.session_state.get("vid") or st.query_params.get("u", "")
    if not VISITOR_RE.match(vid):
        vid = secrets.token_hex(8)
    st.session_state["vid"] = vid
    if st.query_params.get("u") != vid:
        st.query_params["u"] = vid  # bookmark the link to come back to your bots
    folder = VISITORS / vid
    if folder.is_dir():
        folder.touch()
    B.use_visitor_dir(folder)
    use_visitor_key(st.session_state.get("groq_key", ""))
    remove_old_visitors()


def check_key() -> None:
    key = st.session_state.get("key-input", "").strip()
    st.session_state.pop("key-error", None)
    if not key:
        st.session_state.pop("groq_key", None)
        return
    try:  # one tiny call proves the key works
        LLM(Settings(backend="groq", groq_key=key)).ask("Is 2 bigger than 1?", YesNo,
                                                        purpose="key_check")
        st.session_state["groq_key"] = key
    except LLMError as e:
        st.session_state.pop("groq_key", None)
        st.session_state["key-error"] = f"That key did not work: {e}"


def hosted_sidebar() -> None:
    if st.session_state.get("groq_key"):
        st.success("Groq key added (only for this visit, never saved).")
    st.text_input("Your free Groq key", type="password", key="key-input", on_change=check_key,
                  placeholder="gsk_…", help="Get one free at https://console.groq.com/keys")
    if st.session_state.get("key-error"):
        st.error(st.session_state["key-error"])
    st.caption("This website uses Groq's free **online open models**. They have token limits "
               "(about 8K tokens a minute and 200K a day): roughly 3 answers a minute and a "
               "few new bots a day. Testing a bot is off online.")
    st.caption("**No limits?** Install ForgeAI and use local models on your own computer "
               "(about 10 GB, 16 GB RAM):")
    st.code(INSTALL, language="bash", wrap_lines=True)
    st.caption(f"Your bots are private to this page's link: bookmark it to come back. "
               f"They are deleted after {KEEP_DAYS} days.")


def needs_key() -> bool:
    """Hosted and no key yet: say what to do, and stop this page."""
    if HOSTED and not st.session_state.get("groq_key"):
        st.info("Add your free Groq key in the sidebar first (get one at "
                "[console.groq.com/keys](https://console.groq.com/keys)). It is used only for "
                "this visit and never saved.")
        return True
    return False


@st.cache_data(ttl=20, show_spinner=False)
def ollama_problem() -> str:
    try:
        LLM().check_ready()
        return ""
    except LLMError as e:
        return str(e)


@st.cache_resource(show_spinner=False, max_entries=20)
def get_agent(path: str, mtime: float, key_id: str = "") -> Agent:
    # mtime: a re-tuned bot is reloaded; key_id: hosted visitors never share an agent (key)
    path_ = Path(path)
    defn = load_definition(path_)
    llm = LLM(Settings(model=defn.model),
              log_path=None if HOSTED else path_.parent / "chat_calls.jsonl")
    return Agent.load(path_, llm)


def requirements_of(bot: B.Bot) -> Requirements | None:
    p = bot.folder / "requirements.json"
    return Requirements.model_validate_json(p.read_text(encoding="utf-8")) if p.is_file() else None


def bot_picker(widget, label: str, names: list[str], kinds: dict, key: str, **kw) -> str:
    """A bot chooser that keeps the chosen bot across pages. It uses a fixed key: passing a
    changing `index` instead makes Streamlit rebuild the widget and drop the user's click."""
    def chosen() -> None:
        st.session_state["bot"] = st.session_state[key]

    want = st.session_state.get("bot")
    st.session_state[key] = want if want in names else (
        st.session_state.get(key) if st.session_state.get(key) in names else names[0])
    pick = widget(label, names, key=key, on_change=chosen,
                  format_func=lambda n: n + ("  ·  demo" if kinds[n] == "demo" else ""), **kw)
    st.session_state["bot"] = pick
    return pick


def go_chat(name: str) -> None:
    st.session_state["bot"] = name
    st.switch_page(CHAT)


def overview(bot: B.Bot) -> None:
    req = requirements_of(bot)
    st.markdown(f"**Covers:** {md(bot.scope.strip()) or '-'}")
    if req:
        st.markdown("**Answers about:** " + md(", ".join(req.must_answer_topics)))
        st.markdown("**Refuses:** " + md(", ".join(req.must_refuse_topics)))
        gaps = [c.topic for c in req.groundability if c.status == "not_covered"]
        if gaps:
            st.warning("Asked for but **not in the documents** (it refuses these): "
                       + md(", ".join(gaps)))
    c1, c2, c3 = st.columns(3)
    c1.metric("Documents", len(bot.documents))
    c2.metric("Tools", len(bot.tools), help=", ".join(bot.tools) or "none")
    c3.metric("Tested", bot.score or "not yet")
    with st.expander("Documents and tools"):
        st.markdown("\n".join(f"- {md(d)}" for d in bot.documents) or "-")
        st.markdown("**Tools:** " + (", ".join(bot.tools) or "none"))


def render_result(r: AgentResult) -> None:
    if r.error:
        st.error(f"The bot could not answer: {r.error}")
        return
    if r.refused:
        st.markdown(":red-badge[refused · outside what this bot covers]")
    st.markdown(md(r.answer or "(empty answer)"))
    foot = []
    if r.sources:
        foot.append("**Sources:** " + md("; ".join(
            s.doc if s.id.startswith("tool:") else s.doc + (f" p.{s.page}" if s.page else "")
            for s in r.sources)))
    if r.tool_calls:
        foot.append("**Tools used:** " + md("; ".join(f"{c.tool}({c.input})" for c in r.tool_calls)))
    if r.invalid_citations:
        foot.append(f":orange[It cited passages it was never shown: {r.invalid_citations}]")
    foot.append(f"{r.seconds:.0f} s")
    st.caption("  \n".join(foot))


# ---------------------------------------------------------------- page: bots


def page_bots() -> None:
    header()
    bots = B.list_bots()
    if not bots:
        st.info("No bots yet.")
        if st.button("Create your first bot", type="primary"):
            st.switch_page(CREATE)
        return
    names, kinds = [b.name for b in bots], {b.name: b.kind for b in bots}
    left, right = st.columns([1.35, 3], gap="large")
    with left:
        st.subheader("Bots")
        pick = bot_picker(st.radio, "Choose a bot", names, kinds, "pick-bots",
                          label_visibility="collapsed")
        if st.button("Create a bot", icon=":material/add:", use_container_width=True):
            st.switch_page(CREATE)
    bot = next(b for b in bots if b.name == pick)
    with right:
        top = st.columns([4, 1, 1])
        top[0].subheader(bot.name)
        top[0].caption("demo bot (the assignment's committed proof)" if bot.kind == "demo"
                       else f"your bot · created {bot.created or '-'}")
        if top[1].button("Chat", type="primary", icon=":material/forum:", use_container_width=True):
            go_chat(bot.name)
        if bot.kind == "mine":
            with top[2].popover("Delete", use_container_width=True):
                delete_box(bot)
        tab_info, tab_test = st.tabs(["Overview", "Test and report"])
        with tab_info:
            overview(bot)
        with tab_test:
            test_panel(bot)


def delete_box(bot: B.Bot) -> None:
    st.write(f"This removes **{bot.name}** and its copied documents for good.")
    typed = st.text_input("Type the name to confirm", key=f"del-{bot.name}")
    if st.button("Delete for good", type="primary", disabled=typed.strip() != bot.name):
        if jobs.running(bot):
            st.error("It is being tested. Stop the test first.")
            return
        B.delete(bot)
        st.session_state.pop("bot", None)
        st.session_state.get("chats", {}).pop(bot.name, None)
        st.toast(f"Deleted {bot.name}")
        st.rerun()


def test_panel(bot: B.Bot) -> None:
    if bot.kind == "demo":
        st.caption("Demos are re-tested only with the full `forgeai run` command. "
                   "Their committed results:")
    elif jobs.running(bot):
        test_progress(bot)
        return
    else:
        st.write("The test writes a 20-question exam from the documents, lets the bot answer, "
                 "grades every answer, makes one targeted fix, re-tests and writes an honest "
                 "report. **About 25 minutes, and the laptop will be busy.** It runs in the "
                 "background: you can close this page and come back.")
        tested = (bot.folder / "rounds").exists()
        replace = st.checkbox("Replace the previous test results", key=f"rep-{bot.name}") \
            if tested else True
        busy = jobs.any_running()
        if busy:
            st.info(f"'{busy.name}' is being tested. One test at a time fits in memory.")
        if ONLINE:
            st.info(ONLINE_NO_TEST)
        if st.button("Start the test", type="primary",
                     disabled=bool(busy) or not replace or ONLINE):
            try:
                jobs.start(bot)
            except ValueError as e:
                st.error(str(e))
            st.rerun()
    results(bot)


@st.fragment(run_every=5)
def test_progress(bot: B.Bot) -> None:
    st_ = jobs.running(bot)
    if not st_:  # finished (or stopped): redraw the whole page with the new results
        st.rerun(scope="app")
    minutes = (time.time() - st_["started"]) / 60
    st.info(f"Testing… {minutes:.0f} min so far (about 25 in total). "
            "You can leave this page; it keeps running.")
    st.code(jobs.log_tail(bot) or "starting…", language=None)
    if st.button("Stop the test"):
        jobs.stop(bot)
        st.toast("Stopping…")


def results(bot: B.Bot) -> None:
    files = [("Report", "report.md"), ("Requirements", "requirements.md"),
             ("Exam", "evals.md"), ("Changes", "iterations.md")]
    present = [(label, bot.folder / f) for label, f in files if (bot.folder / f).is_file()]
    if not (bot.folder / "report.md").is_file():
        st.caption("No test report yet.")
    if not present:
        return
    for tab, (_, path) in zip(st.tabs([label for label, _ in present]), present):
        with tab:
            st.markdown(md(path.read_text(encoding="utf-8")))
    log = bot.folder / jobs.LOG
    if log.is_file():
        with st.expander("Last test log"):
            st.code(jobs.log_tail(bot, 60), language=None)


# ---------------------------------------------------------------- page: create


def page_create() -> None:
    header()
    if needs_key():
        return
    c = st.session_state.setdefault("create", {"stage": "form"})
    {"form": create_form, "questions": create_questions, "review": create_review,
     "done": create_done}[c["stage"]](c)


def _discard(c: dict) -> None:
    folder = B.bots_dir() / c.get("name", "")
    if c.get("name") and folder.is_dir() and not (folder / "agent.yaml").is_file():
        shutil.rmtree(folder)
    st.session_state["create"] = {"stage": "form"}


def create_form(c: dict) -> None:
    st.subheader("Create a bot")
    steps(1, "Add documents and describe the bot in a few sentences.")
    with st.form("new-bot"):
        name = st.text_input("Bot name", placeholder="leave-policy-helper")
        files = st.file_uploader(f"Documents ({', '.join(FILE_TYPES).upper()}; up to "
                                 f"{MAX_FILE_MB} MB each)", type=FILE_TYPES,
                                 accept_multiple_files=True)
        more = st.text_area("Or links to files (one per line)" if HOSTED else
                            "Or links to files, or file / folder paths on this computer "
                            "(one per line)", height=80,
                            placeholder="https://example.org/handbook.pdf"
                            + ("" if HOSTED else "\n~/Documents/policies"))
        brief = st.text_area(
            "Describe the bot in 2-4 sentences (the brief)", height=120,
            placeholder="An assistant for new staff about our leave and travel policy. Short, "
                        "friendly answers that name the policy section. It must not advise on "
                        "salary or legal disputes.")
        go = st.form_submit_button("Start the interview", type="primary")
    st.caption("ForgeAI reads your documents, checks which parts of your request they really "
               "support, then asks up to 5 questions. Scanned PDFs (pictures of text) cannot be "
               "read; web pages are not supported, only direct links to files.")
    if not go:
        return

    name = B.clean_name(name)
    lines = [ln.strip() for ln in more.splitlines() if ln.strip()]
    problems = [p for p in (
        B.check_new_name(name) if name else "Give the bot a name.",
        None if files or lines else "Add at least one document.",
        None if len(brief.split()) >= 8 else "Describe the bot in at least one full sentence "
                                             "(8+ words): the factory checks your documents "
                                             "against it.",
        f"'{jobs.any_running().name}' is being tested; wait until it finishes (memory)."
        if jobs.any_running() else None,
        f"The website keeps at most {MAX_BOTS} bots per visitor. Delete one first, or install "
        "ForgeAI for unlimited bots." if HOSTED and sum(
            b.kind == "mine" for b in B.list_bots()) >= MAX_BOTS else None) if p]
    for p in problems:
        st.error(p)
    if problems:
        return

    folder = B.bots_dir() / name
    if folder.exists():  # an unfinished bot from a cancelled attempt (no agent.yaml)
        shutil.rmtree(folder)
    docs = folder / "docs"
    added, skipped = [], []
    for f in files or []:
        try:
            added.append(B.save_upload(f.name, f.getvalue(), docs))
        except ValueError as e:
            skipped.append(f"skipped {e}")
    with st.spinner("Collecting documents…"):
        added += B.collect(lines, docs, say=skipped.append)
    for s in skipped:
        st.warning(s)
    if not added:
        shutil.rmtree(folder, ignore_errors=True)
        st.error("No usable documents were added.")
        return
    (folder / "brief.txt").write_text(brief.strip() + "\n", encoding="utf-8")
    B.write_meta(folder, [f.name for f in files or []] + lines)
    c.update(name=name)

    with st.status("Reading your documents and checking what they support… (a few minutes)",
                   expanded=True) as s:
        try:
            llm = LLM(log_path=folder / "llm_calls.jsonl")
            corpus = load_folder(docs)
            for sk in corpus.skipped:
                s.write(f"skipped {sk.name}: {sk.reason}")
            s.write(f"{len(corpus.documents)} document(s) loaded; building the search index…")
            index = Index.build(corpus, llm, cache_dir=folder / "index")
            draft = start_intake(brief, corpus, index, llm, say=s.write)
        except (LLMError, ValueError, OSError) as e:
            s.update(label="The interview failed", state="error")
            _discard(c)
            st.error(f"Could not read the documents: {e}")
            return
        s.update(label="Documents checked", state="complete")
    c.update(stage="questions", draft=draft, documents=added)
    st.rerun()


def create_questions(c: dict) -> None:
    d = c["draft"]
    st.subheader(f"Create '{c['name']}'")
    steps(2, "What your documents support, and a few questions.")
    st.markdown("**What you asked for, checked against the documents**")
    for ch in d.checks:
        line = f"{STATUS_BADGE[ch.status]} {md(ch.topic)}"
        if ch.evidence:
            with st.expander(line):
                for ev in ch.evidence:
                    st.markdown(f"> {md(ev.quote)}  \n— {md(ev.doc)}"
                                + (f" p.{ev.page}" if ev.page else ""))
        else:
            st.markdown(line + (f"  \n:gray[{md(ch.note)}]" if ch.note else ""))

    st.markdown("**Questions**")
    with st.form("answers"):
        answers = []
        if not d.questions:
            st.write("Your description already answered everything. No questions.")
        for i, q in enumerate(d.questions, 1):
            st.markdown(f"**{i}.** {md(q.text)}")
            answers.append(st.text_area(f"Answer {i}", value=q.default, key=f"ans-{i}",
                                        label_visibility="collapsed", height=68))
        if d.questions:
            st.caption("The suggested answer is filled in: keep it or change it.")
        nxt = st.form_submit_button("Next: review the requirements", type="primary")
    if st.button("Cancel and discard"):
        _discard(c)
        st.rerun()
    if not nxt:
        return

    folder = B.bots_dir() / c["name"]
    with st.status("Writing the requirements…", expanded=True) as s:
        try:
            llm, corpus, index = _factory(folder)
            clar = [Clarification(question=q.text, answer=a.strip() or q.default,
                                  source="requester") for q, a in zip(d.questions, answers)]
            req = finish_intake(d, clar, corpus, index, llm, auto=False, say=s.write)
        except (LLMError, ValueError, OSError) as e:
            s.update(label="Failed", state="error")
            _discard(c)
            st.error(f"Could not write the requirements: {e}. Nothing was saved.")
            return
        s.update(label="Requirements written", state="complete")
    c.update(stage="review", req=req, notes=[])
    st.rerun()


def _factory(folder: Path):
    llm = LLM(log_path=folder / "llm_calls.jsonl")
    corpus = load_folder(folder / "docs")
    return llm, corpus, Index.build(corpus, llm, cache_dir=folder / "index")


def create_review(c: dict) -> None:
    """Human checkpoint (PDF stretch goal): approve or edit the requirements before the build."""
    req: Requirements = c["req"]
    folder = B.bots_dir() / c["name"]
    st.subheader(f"Create '{c['name']}'")
    steps(3, "Check what the bot will be built from, change anything, then approve.")
    for n in c.get("notes", []):
        if "keeps refusing" in n:
            st.warning(md(n))
        else:
            st.info(md(n))
    gaps = [ch.topic for ch in req.groundability if ch.status == "not_covered"]
    partial = [ch.topic for ch in req.groundability
               if ch.status == "partial" and ch.topic in req.must_answer_topics]
    if gaps:
        st.markdown(":red-badge[not in the documents] " + md("; ".join(gaps))
                    + "  \n:gray[Always refused, even if you add them to the answer list.]")
    if partial:
        st.markdown(":orange-badge[partly covered] " + md("; ".join(partial))
                    + "  \n:gray[Answered only as far as the documents go.]")
    with st.form("review"):
        scope = st.text_area("Scope: what the bot covers", req.scope, height=100)
        a, b = st.columns(2)
        audience = a.text_input("Audience", req.audience)
        tone = b.text_input("Tone", req.tone)
        answer = st.text_area("It ANSWERS (one topic per line)", "\n".join(req.must_answer_topics),
                              height=150)
        refuse = st.text_area("It REFUSES (one topic per line)", "\n".join(req.must_refuse_topics),
                              height=110)
        a, b = st.columns(2)
        save = a.form_submit_button("Save changes", use_container_width=True)
        approve = b.form_submit_button("Approve and build", type="primary",
                                       use_container_width=True)
    if st.button("Cancel and discard"):
        _discard(c)
        st.rerun()
    if not (save or approve):
        return

    edits = dict(scope=scope.strip(), audience=audience.strip(), tone=tone.strip(),
                 must_answer=split_topics(answer), must_refuse=split_topics(refuse))
    current = dict(scope=req.scope, audience=req.audience, tone=req.tone,
                   must_answer=req.must_answer_topics, must_refuse=req.must_refuse_topics)
    if edits != current:
        loaded = {}

        def check(topic: str):
            if not loaded:
                loaded["f"] = _factory(folder)
            llm, corpus, index = loaded["f"]
            return check_topic(topic, req.brief, index, corpus, llm)

        before = len(req.review_notes)
        try:
            with st.spinner("Applying your changes (new topics are checked against the documents)…"):
                req = apply_review(req, check=check, **edits)
        except (LLMError, OSError) as e:
            st.error(f"Could not check the new topics: {e}")
            return
        new_notes = req.review_notes[before:]
        c.update(req=req, notes=new_notes)
        # show the result again when code changed something back, or when only saving
        if save or any("keeps refusing" in n or "new topic" in n for n in new_notes):
            st.rerun()
    elif save:
        return
    req = req.model_copy(update={"review": "edited" if req.review == "edited" else "approved"})
    build_bot(c, req)


def build_bot(c: dict, req: Requirements) -> None:
    folder = B.bots_dir() / c["name"]
    docs = folder / "docs"
    with st.status("Building the bot… (a minute or two)", expanded=True) as s:
        try:
            (folder / "requirements.json").write_text(req.model_dump_json(indent=2),
                                                      encoding="utf-8")
            (folder / "requirements.md").write_text(requirements_markdown(req), encoding="utf-8")
            s.write("Writing its instructions, search settings and tools…")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = cmd_generate(argparse.Namespace(run=str(folder), docs=str(docs)))
            s.code(out.getvalue(), language=None)
            if not (folder / "agent.yaml").is_file():
                raise RuntimeError("the bot could not be built")
        except (LLMError, ValueError, OSError, RuntimeError) as e:
            s.update(label="Building failed", state="error")
            _discard(c)
            st.error(f"Could not build the bot: {e}. Nothing was saved.")
            return
        s.update(label="Bot built", state="complete")
    free_big_model()  # ~7.6 GB back to the laptop; chatting only needs the small model
    c.update(stage="done", lint_ok=rc == 0)
    st.rerun()


def create_done(c: dict) -> None:
    bot = B.find(c["name"])
    if not bot:
        _discard(c)
        st.rerun()
    st.subheader(f"'{bot.name}' is ready")
    steps(4, "Private to this page's link (bookmark it)." if HOSTED
          else f"Saved in bots/{bot.name}.")
    if not c.get("lint_ok"):
        st.warning("The checker found problems in the bot definition. It is saved; test it "
                   "before relying on it.")
    overview(bot)
    a, b, n = st.columns(3)
    if a.button("Chat with it", type="primary", use_container_width=True):
        st.session_state["create"] = {"stage": "form"}
        go_chat(bot.name)
    if b.button("Test it (~25 min, background)", use_container_width=True,
                disabled=bool(jobs.any_running()) or ONLINE):
        jobs.start(bot)
        st.session_state["create"] = {"stage": "form"}
        st.session_state["bot"] = bot.name
        st.switch_page(BOTS)
    if n.button("Create another", use_container_width=True):
        st.session_state["create"] = {"stage": "form"}
        st.rerun()


# ---------------------------------------------------------------- page: chat


def _try_topic(pick: str) -> None:
    """A suggested topic was clicked: ask about it, then clear the choice."""
    topic = st.session_state.get(f"try-{pick}")
    if topic:
        st.session_state["pending-q"] = (pick, f"What do the documents say about {topic.lower()}?")
    st.session_state[f"try-{pick}"] = None


def page_chat() -> None:
    header()
    if needs_key():
        return
    bots = B.list_bots()
    if not bots:
        st.info("No bots yet.")
        return
    names, kinds = [b.name for b in bots], {b.name: b.kind for b in bots}
    top = st.columns([3, 1])
    with top[0]:
        pick = bot_picker(st.selectbox, "Bot", names, kinds, "pick-chat")
    bot = next(b for b in bots if b.name == pick)
    chats = st.session_state.setdefault("chats", {})
    history: list[tuple[str, AgentResult]] = chats.setdefault(pick, [])
    if top[1].button("Clear conversation", use_container_width=True, disabled=not history):
        history.clear()
        st.rerun()
    n_docs = len(bot.documents)
    st.caption(f"{n_docs} document{'s' * (n_docs != 1)}  ·  tools: {', '.join(bot.tools) or 'none'}"
               + ("  ·  online models, limited" if ONLINE else "  ·  about 5-15 s per answer"))
    busy = jobs.any_running()
    if busy:
        st.info(f"'{busy.name}' is being tested in the background, so answers are slower.")

    if not history:
        st.markdown(f'<div class="fg-empty"><h4>Ask {pick} about its documents</h4><p>It '
                    f'answers only from its {n_docs} document{"s" * (n_docs != 1)}, names the '
                    'source, and says so when something is not in them.</p></div>',
                    unsafe_allow_html=True)
        req = requirements_of(bot)
        if req and req.must_answer_topics:
            st.pills("Try a topic", req.must_answer_topics[:8], key=f"try-{pick}",
                     on_change=_try_topic, args=(pick,))
    for q, r in history:
        with st.chat_message("user"):
            st.markdown(md(q))
        with st.chat_message("assistant", avatar=":material/local_fire_department:"):
            render_result(r)

    q = st.chat_input(f"Ask {pick} a question")
    pending = st.session_state.pop("pending-q", None)
    if not q and pending and pending[0] == pick:
        q = pending[1]
    if not q:
        return
    with st.chat_message("user"):
        st.markdown(md(q))
    with st.chat_message("assistant", avatar=":material/local_fire_department:"):
        with st.spinner("Thinking…"):
            try:
                key_id = hashlib.sha256(st.session_state.get("groq_key", "").encode()
                                        ).hexdigest()[:16] if HOSTED else ""
                agent = get_agent(str(bot.agent), bot.agent.stat().st_mtime, key_id)
                r = agent.ask(q, [(hq, hr.answer) for hq, hr in history if not hr.error])
            except (LLMError, OSError, ValueError) as e:
                r = AgentResult(question=q, answer="", refused=False, error=str(e))
        render_result(r)
    history.append((q, r))
    st.rerun()  # the intro card and topic suggestions go once the chat has started


# ---------------------------------------------------------------- app


st.set_page_config(page_title="ForgeAI", page_icon=":material/local_fire_department:",
                   layout="wide")
BOTS = st.Page(page_bots, title="Bots", icon=":material/smart_toy:", url_path="bots", default=True)
CREATE = st.Page(page_create, title="Create a bot", icon=":material/add_circle:", url_path="create")
CHAT = st.Page(page_chat, title="Chat", icon=":material/forum:", url_path="chat")

if HOSTED:
    visitor_setup()
nav = st.navigation([BOTS, CREATE, CHAT])
with st.sidebar:
    problem = "" if HOSTED else ollama_problem()
    if HOSTED:
        hosted_sidebar()
    elif problem:
        st.error(problem)
        st.caption("Start Ollama in a terminal with `ollama serve`, then reload this page.")
    else:
        if ONLINE:
            st.caption("Online mode: Groq free tier (open models). Limited: about 8K tokens a "
                       "minute and 200K a day, so roughly 3 answers a minute. Testing is off.")
        else:
            st.caption(f"Local models ready · {datetime.now():%H:%M}")
    if not HOSTED:
        st.caption("Everything runs on this computer. Bots are saved in `bots/` and also work "
                   "in the terminal app (`./forge`).")
if problem:
    header()
    st.error("ForgeAI needs Ollama running with its three models.")
    st.stop()
nav.run()
