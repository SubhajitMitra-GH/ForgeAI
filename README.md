# ForgeAI: the agent that builds agents

Give ForgeAI a one-paragraph brief and a folder of documents. It interviews the requester,
flags what the documents cannot support, generates a working agent (prompt, retrieval
settings, only the tools it needs, output contract), writes its own exam from the documents,
grades the agent, fixes what fails (max 3 rounds), and writes an honest report.
Everything runs locally on small open models through Ollama. No paid APIs.

<!-- ✍️ YOUR SECTION: "Why it is built this way" (your own words). -->

<!-- ✍️ YOUR SECTION: "Design decisions and trade-offs" (your own words). -->

<!-- ✍️ YOUR SECTION: "What still fails, and what I would do next" (your own words). -->

---

## What is where

| Folder | Contents |
|---|---|
| [`code/`](code) | The whole application: `forgeai/` (the factory), `tests/`, `prompts/`, the two demos' documents (`demos/`) and their complete runs (`runs/`), `PLAN.md` |
| [`reports/`](reports) | The reports of the two tested demos, with their scores |
| [`video/`](video) | The demo video |
| [`docs/`](docs) | The start page (https://subhajitmitra-gh.github.io/ForgeAI/) |
| `scripts/install.sh`, `streamlit_app.py`, `requirements.txt` | Entry points that must stay at the top: the one-line installer and the hosted website. They only point into `code/`. |

**Run every command below from inside `code/`** (`cd code` first).

## Use it on the web, or install it (not in the PDF, optional)

- **Website:** https://forgeaiapp.streamlit.app (start page: https://subhajitmitra-gh.github.io/ForgeAI/).
  Uses Groq's free online open models with the visitor's own free key (used only for that
  visit, never saved). Online models have token limits; testing a bot is off. Each visitor's
  bots are private to their link and deleted after 2 days; only links to files are accepted
  (no server paths, no private or local addresses). Hosted on Streamlit Community Cloud from
  `streamlit_app.py` (which starts `code/streamlit_app.py`).
- **Install (terminal + local models):**

```bash
curl -fsSL https://raw.githubusercontent.com/SubhajitMitra-GH/ForgeAI/main/scripts/install.sh | bash
```

Downloads ForgeAI to `~/ForgeAI` (the app is in `~/ForgeAI/code`), installs its packages, then asks: local models (checks
Ollama, offers to download the models; no limits) or Groq's free online models. A hosted
website cannot reach a visitor's own Ollama, so local models need the install.

## Setup

**Needs:** macOS or Linux, Python 3.12, [Ollama](https://ollama.com/download) **0.40 or newer**
(older versions cannot run `qwen3.5`), about 16 GB RAM and 13 GB free disk.

```bash
ollama serve                 # in its own terminal, leave it running
cd code
./scripts/setup.sh           # checks versions, pulls 3 models, creates .venv, runs the tests
```

The script pulls `qwen3.5:9b` (factory + judge), `qwen3.5:4b` (the generated agents) and
`nomic-embed-text` (search). To do it by hand instead:

```bash
ollama pull qwen3.5:9b && ollama pull qwen3.5:4b && ollama pull nomic-embed-text
cd code
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest -q          # ~150 tests, no model needed, ~2 seconds
```

## The terminal app (make and use your own bots)

```bash
./forge                      # menu: create, list, chat, test, details, delete
./forge new                  # create a bot: give files / folders / links + a short description
./forge bots                 # list all bots (yours + the two demos)
./forge chat NAME            # chat with a bot  (/quit, /clear, /about)
./forge show NAME            # what it covers and refuses, its documents, tools and score
./forge test NAME            # quick exam + report (~25 min, laptop busy)
./forge delete NAME          # delete one of your bots (the demos are protected)
```

Your bots are saved in `code/bots/<name>/` with copies of their documents (not committed to git).

## Local or online models

```bash
./forge setup                # choose: 1 local (default) or 2 Groq's free online open models
```

Local needs Ollama and ~10 GB of models (setup checks Ollama and offers to download what is
missing). Online needs a free Groq key; it is limited (about 8K tokens a minute, 200K a day per
model: roughly 3 chat answers a minute), search uses keywords only, and testing a bot is
local-only. The choice is saved in `~/.forgeai/config.json` (owner-only). The full factory
command (`run --auto`) never asks and uses local models unless `FORGE_BACKEND=groq` is set.
**Not in the PDF** (optional); the PDF only asks for small open models, which both modes use.

## The web UI

```bash
./forge web                  # opens http://localhost:8501 (this computer only)
```

Three pages: **Bots** (details, test in the background, the report, requirements, exam and
changes of every bot including the demos, delete), **Create a bot** (upload files or give
links / paths, describe the bot, answer the interview in a form, build) and **Chat**.
It uses the same bots as the terminal app.
Links must point directly to a PDF, CSV, TSV, TXT, MD or DOCX file; web pages are not supported.

## Run the whole factory (one command)

```bash
.venv/bin/python -m forgeai run --brief path/to/brief.txt --docs path/to/folder --auto
```

| Option | What it does |
|---|---|
| `--auto` | Unattended: the clarifying questions are answered with the model's best guess, marked "assumed" in the requirements and the report. Leave it out to answer them yourself in the terminal (press Enter to accept a suggestion), then approve or edit the requirements before the agent is built. |
| `--quick` | 20 questions, 1 fix round, no judge audit. About 20-25 minutes instead of 35-50. |
| `--fresh` | After tuning, also writes a new exam the loop never saw and scores the final agent on it. |
| `--tournament` | Prompt tournament: a second version of the prompt (role, scope and style rewritten as direct rules; safety sections, tools and search identical) takes the same exam; it wins only by passing more cases. +1 test round (~15-17 min). Comparison in `tournament.md` and the report. **PDF stretch goal.** |
| `--budget-tokens N` / `--budget-minutes M` | Budget for the whole run (default 800,000 tokens and 150 minutes; 0 = no limit). Before each fix round and the fresh exam, the cost is estimated from the last test round; a step that would go over is skipped. **PDF stretch goal.** |
| `--patience N` | Early stopping: stop after N fix rounds in a row that gained no passed case (default 2; 0 = off). Limits, use and why it stopped are in `budget.json` and the report. |
| `--out DIR` | Output folder (default `runs/<name>`). An existing run is never overwritten unless you add `--overwrite`. |

**Time on an Apple M4, 16 GB:** about 35-50 minutes for a full run, +15-20 with `--fresh`.
Most of it is the local models reading long prompts; `run_manifest.json` shows the time per stage.

Supported documents: PDF (with a text layer), CSV/TSV, TXT/MD, DOCX. Anything else, scanned
PDFs, and broken files are skipped and listed in the requirements, never silently dropped.

## Talk to a generated agent

```bash
.venv/bin/python -m forgeai chat --agent runs/<name>/agent.yaml
.venv/bin/python -m forgeai chat --agent runs/<name>/agent.yaml --question "..." [--json]
```

The chat runner loads **any** `agent.yaml` the factory produced.

## What a run produces (`code/runs/<name>/`)

| File | Contents |
|---|---|
| `requirements.md` / `.json` | Scope, audience, tone, must-answer, must-refuse; the groundability check with quoted evidence; clarifying questions and who answered them |
| `agent.yaml` | The generated agent: system prompt (named sections), retrieval settings, tools (each traced to a topic), output contract, change log |
| `generation_log.md` | Why each tool was attached or rejected |
| `evals.md` / `.json` | The generated exam, plus every generated question that the checks threw out and why |
| `evalgen_prompts.jsonl` | Every prompt used to generate the exam, filled in, with the model's output |
| `rounds/round0..3/` | Per round: every answer (`answers.json`), the scorecard (`scorecard.md`), the agent version tested |
| `iterations.md` | Every change: what, why, which failures, score before/after, regressions, kept or reverted |
| `rounds/fresh/`, `evals_fresh.*` | The fresh-exam check (with `--fresh`) |
| `report.md` | **The honest report**: gaps, the agent, score per round, what still fails and why, how much to trust the numbers |
| `run_manifest.json` | Code version, model versions, seeds, time and model calls per stage |

## The two demos

| Demo | Documents (real, public) | Brief |
|---|---|---|
| `demos/marpol-garbage` | 3 IMO resolutions on MARPOL Annex V (garbage from ships) | Crew assistant for garbage discharge rules |
| `demos/port-call` | World Port Index table (3,669 ports) + its code key (NGA Pub. 150) | Voyage planners shortlisting ports; needs table lookups and live sea conditions |

Sources and what was changed are in each demo's `SOURCES.md`. Reproduce a demo:

```bash
.venv/bin/python -m forgeai run --brief demos/port-call/brief.txt --docs demos/port-call/docs --auto --fresh --fresh-seed 3003
```

The committed results are in [`code/runs/marpol-garbage/`](code/runs/marpol-garbage) and [`code/runs/port-call/`](code/runs/port-call); their reports are also in [`reports/`](reports).

## Run one stage at a time

```bash
python -m forgeai intake   --brief B --docs D --out runs/x [--auto]
python -m forgeai generate --run runs/x --docs D      # also runs the linter
python -m forgeai evalgen  --run runs/x --docs D
python -m forgeai evaluate --run runs/x [--rejudge]   # --rejudge: re-score saved answers
python -m forgeai optimize --run runs/x --docs D [--fresh]
python -m forgeai report   --run runs/x
python -m forgeai lint     --agent runs/x/agent.yaml
```

## Configuration (environment variables, all optional)

| Variable | Default |
|---|---|
| `OLLAMA_HOST` | `http://127.0.0.1:11434` |
| `FORGE_MODEL` | `qwen3.5:9b` (factory and judge) |
| `FORGE_AGENT_MODEL` | `qwen3.5:4b` (generated agents) |
| `FORGE_EMBED_MODEL` | `nomic-embed-text` |
| `FORGE_LLM_TIMEOUT_S` | `180` |

## Code layout (inside `code/`)

| Path | Role |
|---|---|
| `forgeai/llm.py` | The only place that talks to Ollama: answer shape, validation, timeout, retries, call log |
| `forgeai/docs.py`, `retrieval.py` | Load the folder; chunk; hybrid search (embeddings + BM25) |
| `forgeai/intake.py`, `guard.py` | Requirement 1 (interview) and 2 (groundability guard) |
| `forgeai/generator.py`, `tools.py`, `lint.py` | Requirement 3 (agent definition, tool registry, definition linter) |
| `forgeai/evalgen.py`, `prompts/evalgen/` | Requirement 4 (exam generation; the prompts are plain files) |
| `forgeai/judge.py`, `evaluate.py` | Requirement 5 (judge, bias defences, judge audit) |
| `forgeai/critic.py`, `optimizer.py` | Requirement 6 (classify failures, targeted fixes, max 3 rounds) |
| `forgeai/report.py` | Requirement 7 (honest report) |
| `forgeai/agent.py`, `chat.py` | Requirement 8 (generic runner for any `agent.yaml`) |
| `forgeai/pipeline.py` | The one-command run + run manifest |
| `PLAN.md` | Decisions, findings and failures found during the build, in order |
| `archive/dev-runs/` | Development runs referred to in `PLAN.md` (several code versions) |
