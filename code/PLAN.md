# ForgeAI: Plan

Source of truth for scope: `assignment.pdf` (kept out of git). Build only what it asks for; anything
extra is marked **(not in PDF, optional)** and needs the owner's yes.

**Tier:** 1, prototype. No user accounts, no user data, runs locally. Security work is limited to the
items under "Threats" below.

## Decisions (owner-approved)

| # | Decision | Choice | Date |
|---|---|---|---|
| D1 | Local model | Was: one model. **Changed 2026-11-26 after speed tests:** factory + judge on `qwen3.5:9b`, generated agents on `qwen3.5:4b` (~2x faster; judge never grades its own model = defence against self-preference). Evals answer all cases first, then judge all, so models swap once per round. + `nomic-embed-text` for search | 2026-11-26 |
| D2 | Framework | Plain Python + small libraries (ollama, pydantic, pypdf). No LangChain/LlamaIndex | 2026-11-26 |
| D3 | Interface | CLI first (PDF: "a CLI dialogue is fine", "CLI or simple UI"); web UI later as a stretch goal | 2026-11-26 |
| D4 | Practice run on a brief nobody looked at **(not in PDF, optional)** | Deferred: ask again in Phase 6 | - |
| D6 | Intake questions | Fixed checklist of the PDF's fields + guard gaps; ask only what the brief does not state; max 5 | 2026-11-26 |
| D7 | Unattended answers | Model's best guess, marked "assumed". Safety rule: uncovered topics always go to must-refuse | 2026-11-26 |
| D8 | Documents disagree | Newer document wins (date = most repeated full date on its first 2 pages); undated -> say they disagree | 2026-11-26 |
| D9 | Guard design (owner delegated) | Search -> model verdict with quotes -> code verifies quotes exist + are on-topic; tool claims checked against tool vocabulary; narrow yes/no second opinion only when code is suspicious. "Reverse brief" skipped (not in PDF, costs time) | 2026-11-26 |
| D5 | Demo topics | (1) MARPOL Annex V garbage rules: 3 IMO PDFs, expect **no tools**. (2) Port-call planner: World Port Index CSV + code-key PDF, expect CSV lookup + calculator + weather. Real public documents | 2026-11-26 |

## Requirements map (PDF core requirements, all mandatory)

| Req | What | Phase |
|---|---|---|
| 1 | Intake: read brief + folder, at most 5 questions, requirements doc (scope, audience, tone, must-answer, must-refuse) | 1 |
| 2 | Groundability guard: flag brief topics the docs cannot support, at requirements stage | 1 |
| 3 | Agent generator: declarative definition (system prompt, chunking + retrieval params, only-needed tools, output contract) | 2 |
| 4 | Eval generator: >=20 generated cases (answerable with source + key facts, must-refuse, edge: ambiguous + cross-document); commit generation prompts | 3 |
| 5 | Judge: grounded / correct / refused-when-should, defended against position, self-preference, verbosity bias | 4 |
| 6 | Critic-optimizer: classify each failure (retrieval miss / prompt defect / hallucination / wrong refusal), targeted fix, re-run, max 3 iterations, log every change with before/after score | 5 |
| 7 | Honest report: definition + per-iteration scorecard + what still fails and why | 5 |
| 8 | Generic chat runner (CLI) that loads any produced definition | 2 |
| 9 | Two full demo runs, all artifacts committed | 6 |
| - | Tool registry: 3-4 tools (CSV lookup, calculator, keyless HTTP API e.g. open-meteo, current date) | 2 |
| - | Unattended run on unseen brief + folder | all |

Stretch (PDF, optional, only after 1-9 work): human checkpoint, budget enforcement, prompt
tournament, factory-vs-human baseline, regression mode, web UI + hosting.

## Architecture (short)

One Python package `forgeai/`, run from the CLI. No server, no database. Everything a run produces
is plain files under `runs/<name>/` (JSON/YAML/Markdown) so it can be committed and read.
All model calls go through `forgeai/llm.py` (forced JSON shape, validation, timeout, retries, log).

## Failure handling

- Ollama down or model missing: refuse to start, print the exact fix command.
- Model returns invalid output: retry up to 2 times with the error shown; then use a safe default
  and record it in the run log. One bad step does not crash a run.
- Unreadable file in the folder: skip it, list it in the report.
- Weather API down or slow: tool call has a timeout and returns an error message to the agent.

## Threats (Tier 1, local tool)

- Documents may contain text that tries to instruct the model (prompt injection). The agent only
  gets the tools its definition lists; tools are read-only; HTTP tool talks to one fixed host.
- Model output is validated against a schema before it is used or written.
- No secrets needed (keyless API). `.env` is git-ignored anyway.

## Risks

- Small model unreliable: forced JSON + validation; deterministic checks wherever possible.
- Speed: measured in Phase 0 spike; results in `scripts/spike_results.md`.
- 2-day limit: all core requirements before any stretch goal; Phase 3 must be done by end of Day 1.

## Execution plan

| # | Step | Touches | Done when | Size | Status |
|---|---|---|---|---|---|
| 0.1 | Skeleton, venv, model wrapper | `forgeai/llm.py`, `requirements.txt` | spike script runs against Ollama | S | done |
| 0.2 | Demo documents + briefs + sources | `demos/*` | files present, text extracts | S | done |
| 0.3 | Speed/reliability spike | `scripts/spike_models.py` | results table written | S | done |

### Spike findings (2026-11-26)

- Ollama had to be upgraded (0.20 -> 0.40.18) to run `qwen3.5:9b`.
- `qwen3.5:9b` refuses Ollama's forced-JSON mode ("structured output is unavailable").
  `llm.py` falls back to a fill-in template in the prompt + strict pydantic validation + retry.
  First attempt showed the raw JSON schema and the model echoed it back (judge 0/3); the
  plain template fixed it.
- With the template: 12/12 correct, 0 retries. Calls take 4-10 s on short prompts.
  Embedding 30 chunks: 0.9 s.
- Weak evidence: temperature 0 makes repeats nearly identical, and test prompts were short
  (~300 tokens). Real prompts with retrieved text (~2,000 tokens) will be slower.
- Time estimate for one factory run: ~20 cases x (answer + judge) ~ 5 min per round,
  x up to 4 rounds, + intake/generation ~ 25-30 min. Too slow for a live review;
  revisit in Phase 4/5 (deterministic checks first, model judge only where needed).
| 1 | Loader + intake + groundability guard | `forgeai/docs.py`, `intake.py`, `guard.py`, `cli.py` | both demos produce `requirements.json` with gaps flagged; `--auto` runs with no input | M | done |

### Phase 1 findings (2026-11-26)

Guard went through 3 versions, each driven by a real wrong verdict on the demos:
1. v1 trusted any verified quote: "sewage" marked covered using real quotes about food waste.
2. v2 required the topic's rarest word in the quoted passage: fixed sewage, but rejected
   "food waste disposal" (rarest word "disposal" is not the subject).
3. v3: the word test only raises suspicion; a narrow yes/no second opinion (sentence verified
   in code) decides. Same pattern for tool claims ("berth availability via csv_lookup" bluff).
Also: model put raw newlines inside JSON strings 3 times in a row -> parse with strict=False.
Known weak: "grey water" judged covered from a definition-only passage (arguable).
| 2 | Generator + tools + chat runner | `generator.py`, `tools.py`, `agent.py`, `chat.py`, `lint.py` | `agent.yaml` for both demos; chat answers a question with citations | M | done |

### Phase 2 findings (2026-11-26)

- Decisions: YAML definition; tools must trace to a must-answer topic; fixed safety sections +
  model-written role/scope/style; definition linter added (owner-approved extra).
- Tool selection on the demos: MARPOL -> no tools; port-call -> weather + csv_lookup. Both lint-clean.
- Live failure: agent called weather with Mumbai coordinates from memory (19.07, 72.88). A prompt
  rule did NOT stop it. Fixed in code: tools marked `grounded_inputs` refuse numbers not found in
  question/passages/successful tool outputs. First version leaked: the error message echoed the
  guess, so the retry passed; fixed by excluding inputs and errors from the evidence. Now the
  agent chains csv_lookup -> weather with the table's coordinates.
- Speed: reading prompts is the bottleneck. qwen3.5:9b ~75 tok/s, qwen3.5:4b ~140 tok/s,
  qwen3:8b (llama.cpp runner) ~70 tok/s (no gain; removed). ~30 s per answer on 9b, ~15-20 s on 4b.
- qwen3.5:4b wrote null for unused fields -> wrapper now drops nulls for optional fields.
  4b: MARPOL 3/3 right; port: depth right, fees refused, Mumbai failed (typo "MUMBAIB" in lookup).
| 3 | Eval generator | `evalgen.py`, `prompts/` | >=20 verified cases per demo | M | done |

### Phase 3 findings (2026-11-26)

- Decisions: 24 balanced + 2 false-premise (extra, owner-approved) = 26; fact check in code.
- Prompts are files in `prompts/evalgen/`; every rendered prompt + output saved per run in
  `evalgen_prompts.jsonl`.
- Reading the first exams by hand found bad cases the code checks let through; each fix was
  tested against the real failure:
  - page headers as "key facts" -> facts found on >= 3 different pages are dropped;
  - a "false premise" that was actually true -> narrow yes/no check (claim true? drop);
  - a rewording that changed the meaning -> narrow check (same question? else drop);
  - cross-doc/table questions with mismatched names/numbers -> narrow check (do the facts
    answer it?). Owner had chosen "code check only"; these ~10 extra calls/bot were added
    because of observed failures and reported to the owner;
  - duplicates with different wording -> same/contained key facts count as duplicate;
  - questions from flattened PDF tables had wrong facts -> passages that are > 60% numbers
    and short codes are not used as exam material (table rows 0.76-0.83, prose ~0.1).
- Known limit: a question can still be semantically wrong while its facts are verbatim.
| 4 | Judge | `judge.py`, `evaluate.py` | scorecard for both demos; judge audit on known right/wrong answers | M | done |

### Phase 4 findings (2026-11-26): round 0 (baseline, before any fixes)

- First judge: MARPOL 23/26, port 18/22. Every failure read by hand: of 7 failures, 3 were
  judge bugs, not agent faults:
  - "sounds like a refusal" regex matched real answers ("do not include", "do not specify")
    -> soft refusal only for answers <= 40 words;
  - long facts with a qualifying tail were missed -> a 5+ word run of the fact, in order,
    in the answer = core present.
- Re-judged the SAME saved answers (`evaluate --rejudge`): MARPOL 26/26, port 20/22.
  Real port failures: X01 (never looked the port up), T03 (wasted tool calls, never called
  weather). Judge audit: 10/10 and 9/10.
- Known lenient spots (reported, not hidden): port A05 passes on a flawed exam case;
  MARPOL F01 contains an invented non-numeric side claim the number check cannot see.
- My own manual audit erred twice (X03 misdiagnosed; T01 judged from a truncated answer):
  the full answer must be read before blaming the agent or the judge.

### Phase 4 decisions (2026-11-26)

- Code first, 9b judge only for facts code cannot match + false premises; judge must quote the
  answer and code verifies the quote.
- Pass = refusal correct; for answers: >= half the key facts (>= 1), grounded (no invented
  citations or numbers, cites something), expected tools used (weather with table coords).
  False premise: correction quoted and verified.
- Made-up claims: number check only (free). Known limit: invented claims without numbers.
- Judge audit (owner-approved extra): 5 known-good + 5 known-bad answers per run.
- Bias defences: single-answer grading (no position bias; fact order shuffled with a stable
  seed), judge 9b != agent 4b (self-preference), per-fact credit with verified quotes + word
  limit flag (verbosity).
| 5 | Critic-optimizer + report | `critic.py`, `optimizer.py`, `report.py` | up to 3 logged iterations; report lists remaining failures | M | done |

### Phase 5 findings (2026-11-26/27)

- port-call: iteration 1 added one general tools rule -> 20/22 to 21/22 (T03 fixed), kept.
  Iteration 2 re-wrote nearly the same rule -> 20/22 (T01 regressed), reverted automatically;
  loop stopped (only remaining failure type already tried). Fix: rules > 0.5 word overlap with
  an existing lesson are rejected. Lesson: 1-case swings on ~22 cases are partly noise.
- MARPOL: 26/26 at round 0, no change made.
- Fresh exam (seed 1001, never tuned on): port 21/25 (84%) vs 21/22 tuned; MARPOL 19/26 (73%)
  vs 26/26 tuned. The 100% was mostly an easy exam.
- Hand audit of the 11 fresh failures: ~4 real agent faults (retrieval miss, grey-water answer
  instead of refusal, skipped table lookup); 4 our system's bugs (4b omitted `refused` -> crash;
  soft-refusal rule on a correct correction; csv_lookup too strict for 'C;D' columns and extra
  '|' segments, twice); ~3 arguable/flawed exam questions. All 3 bugs fixed + tested.
- The seed-1001 fresh results are NOT re-run or overwritten (now seen). Phase 6 final runs use
  a new seed nobody has looked at.

### Phase 5 decisions (2026-11-26)

- MARPOL 26/26 at round 0: keep the exam, report honestly (no goalpost moving).
- Fixes: retrieval_miss -> one search setting; other categories -> 9b writes ONE general rule
  into ONE section; rules naming exam items (names/numbers from failing questions not already
  in the prompt) are rejected as overfitting; linter must pass.
- Keep a fix if the pass count does not drop; regressions listed regardless; reverted or
  blocked fixes are not retried.
- Fresh exam (owner-approved extra): new seed (1001), never seen by the loop, run on the final
  agent of both demos.
| 6 | Demo runs + README setup | `runs/`, `README.md` | clean-room run from README works | M | doing |

### Phase 6 decisions (2026-11-27)

- One command (`python -m forgeai run`), full by default, `--quick` (20 cases, 1 round, no
  audit); run manifest (owner-approved extra); clean re-run of both demos; D4 answered: the
  owner makes a mock exam (unseen brief + docs) and runs it himself.
- After the first final run exposed 2 bugs (below): fix, then re-run both demos (owner choice).

### Phase 6 findings (2026-11-27)

- Clean-room install (fresh copy, fresh venv, README steps only) failed: `numpy` and
  `python-docx` were missing from `requirements.txt`; 9 of 10 test files could not import.
  Fixed; the clean copy then passed every test.
- Final run 1 (fresh seed 2002), MARPOL: round 0 17/26 -> 20/26 after iteration 1, then 20/26,
  20/26; fresh exam 18/26. 64 min. Lower than the dev runs because intake/guard verdicts on
  borderline topics differ between runs, so the exam differs.
- Hand audit of the 8 fresh failures: ~3 real agent faults (said the documents give no
  discharge distances; partial answers), ~4 exam faults (key facts that do not answer the
  question, e.g. a screen-size question that also expected the grinder's flow rate in
  litres/minute), 1 arguable (port-State detention marked must-refuse, but the documents
  cover it).
- Bug: the optimizer added three reworded copies of one style rule. Their word overlap was
  0.39-0.50, under the 0.5 cut-off. Fix: `is_repeat` (most of the shorter rule's words in the
  other, or the same first six words), and a change that only holds the score is kept (owner
  rule) but its failure type is not worked on again. Tested on the three real rules.
- Bug: key facts were checked for being IN the source, not for answering the question. Fix:
  one narrow yes/no per fact (`prompts/evalgen/check_fact_needed.txt`); unneeded facts are
  removed, a case with none left is dropped and logged. List numbers ('.4 ') stripped from facts.
- Speed: ~2,200 prompt tokens per agent answer at ~140 tokens/s on the 4b (about 16 of the
  ~18 s). 4 GB of swap in use: the 9b and 4b do not both fit in 16 GB.
- Seed 2002's fresh results have now been seen; the re-run uses a new fresh seed (3003).
- The port-call re-run was stopped by the owner during iteration 2 (laptop too slow): round 0
  22/26, iteration 1 kept 22/26. No report yet; it is re-run with the MARPOL demo.
- Owner tried the MARPOL bot: "who are u?" was refused with a list of what the documents
  lack. Fix: a fixed CONVERSATION section added at run time (greetings / "what can you do"
  get a 1-2 sentence intro; a refusal names what the bot covers, never guesses what the
  documents lack). Still open: "grey water regulations" is both must-answer and refused in the
  scope text (partial-topic handling); the 4b says "No" on comminuted food waste at 5 nm.
- Owner-requested terminal app (`./forge`, `forgeai/studio.py`, `bots.py`; **not in PDF,
  optional** beyond the PDF's "CLI dialogue"): create from files / folders / links, list, chat,
  test (asked each time), details, delete (demos protected). Verified with a real trial bot.

| 7 | Stretch (owner picks) | - | - | - | doing |

### Phase 7: web UI (PDF stretch goal, 2026-11-28)

Started before the core demos were re-run, at the owner's request (the PDF says stretch goals
come after the nine core requirements work).
- Streamlit 1.67.0, `./forge web`, bound to 127.0.0.1. Pages: Bots (details; the report,
  requirements, exam and changes of every bot incl. the demos; background test; delete), Create
  (upload / links / paths + brief -> interview as a form -> build), Chat.
- The interview was split into `start_intake` / `finish_intake` so the browser can show the
  questions as a form; `run_intake` (CLI, `--auto`) uses both, behaviour unchanged.
- Tests run as their own process (`forgeai/jobs.py`: `forge test NAME --yes`, log + pid file,
  one at a time, Stop = Ctrl+C), so a 25-minute test survives page reloads.
- Real browser check: built a bot from one file (interview ~3 min, 5 topics covered, no
  questions), carry-over answered with source in 13 s (first load), salary refused in 9 s,
  demo report shown, delete with typed name. Two bugs found and fixed: chat passed a text
  path (crash on first question); the bot list dropped the second click (widget rebuilt each
  run; fixed with a fixed key, regression test added).
- Not checked for real: a full background test from the browser (the start click was blocked
  by the permission check as a heavy action; unit tests cover start / one-at-a-time / stale).
- Hosting (the other half of that stretch goal): not done. Free tiers cannot run these local
  models.

### Core fixes before the demo re-run (2026-11-28)

- Grey water contradiction, cause found: the gaps question's suggested answer was "OK, refuse
  them."; the finalize step copied it into the scope ("will refuse ... grey water
  regulations") while code kept the partly covered topic in must-answer. Fix: the suggestion
  now says what happens (refuse what is not covered; answer partly covered topics only from
  the documents); code removes any scope clause that refuses a must-answer topic, in both the
  requirements and the agent's scope section (refusals still come from the must-refuse list);
  the linter now errors on it. On the real MARPOL texts: both scopes caught and cleaned; the
  linter flags the committed (old-code) MARPOL agent, as it should.
- Fact-relevance check (`check_fact_needed`) run on the real 9b, 6 fresh-exam cases, 16 facts,
  42 s: 15/16 judged right. Dropped as intended: the flow rate and holding-tank facts from the
  screen-size question, the "RECORD OF GARBAGE DISCHARGES" heading, two plastics facts from
  an e-waste question. One too strict: "between three and 12 nm" dropped for a minimum-
  distance question (the case keeps its other fact, so it stays). Cost: ~2.6 s per fact,
  about 3-4 extra minutes per exam.

### Stretch: human checkpoint (2026-11-28)

- After the interview and before the build, the requester sees the requirements (scope,
  audience, tone, answers, refuses, gaps) and approves, edits or cancels: web review page,
  terminal app, and `forgeai run` without `--auto`. `--auto` skips it ("not reviewed").
- Safety rule kept in code (`apply_review`): a topic the requester wants answered is checked
  against the documents first if the guard has not seen it; not covered -> stays refused, with
  a note. Removing topics, refusing more and rewording are the requester's call. Every change
  is logged in `review_notes`, shown in requirements.md and named in the report.
- Real browser check: removed "leave policy sections", added "public holidays" (not in the
  document) -> checked (not covered), kept refused with a warning; approved; built; the bot
  refused "Do we get public holidays off?" in 6 s. The terminal path is covered by tests
  (approve / edit / cancel) but was not run against the model.

### Online option + first-run setup (2026-11-28, owner-requested; not in the PDF)

- PDF check: it asks for "a small, imperfect open model"; it does not require local models
  and names Hugging Face only as one free-tier example. Groq with open models fits; closed
  models (GPT-4, Claude) would not. Electron dropped (not a web UI, not in the PDF).
- Hugging Face now needs a paid plan for Gradio/Docker Spaces (docs checked today), and other
  free tiers have 0.5-1 GB RAM: local models cannot be hosted for free. Hence Groq for the
  hosted copy; local stays the default (the review runs unattended, offline-safe).
- `llm.py`: `FORGE_BACKEND=groq` -> Groq's OpenAI-compatible API, JSON mode + our template,
  same validation and retries; 429 waits once if <= 30 s, else a plain "free limit reached"
  error. Defaults: factory/judge `qwen/qwen3.8-27b`, agents `openai/gpt-oss-20b` (still two
  different models). Bots built locally map to the Groq models. Groq has no embeddings:
  search is BM25-only there. Testing is blocked online (hundreds of calls vs 200K tokens/day).
- `./forge setup` (also asked the first time `forge`, `new`, `chat` or `web` runs; never for
  `run`): local -> checks Ollama, offers to pull missing models; online -> explains limits,
  checks the key with one call, saves it owner-only. Env variables win over the file.
- Verified: unit tests with a fake Groq server (call shape, key never logged, rate limit,
  keyword search); real `setup` run against the local Ollama. NOT verified: a real Groq call
  (needs the owner's key); model ids are from Groq's rate-limit page today.
- Settings now read the environment when used, not at import (so a saved choice applies).

### Stretch: budget enforcement (2026-11-29)

- `forgeai/budget.py`: a token + time budget per run (default 800K tokens, 150 min; the two
  full demo runs used 405K-567K tokens and 64-79 min), saved in `budget.json` at run start.
- Before each fix round and before the fresh exam, the cost is estimated from the last test
  round's call log; a step that would go over is skipped and the reason recorded.
- Early stopping: after `--patience` (default 2) fix rounds in a row with no gain, the loop stops.
  Patience 1 was rejected: on the final port-call run it would have stopped after round 1 and
  missed round 3's +1.
- Report: a Budget section (limits, tokens and minutes used, why it stopped, what was skipped).
- Verified on a copy of the real port-call run with a nearly spent budget: fix round 1 and the
  fresh exam were skipped with the reasons in the report. 6 new tests (146 total).

### Stretch: prompt tournament (2026-11-29)

- `forgeai/tournament.py`, `--tournament` on `run` (or `forgeai tournament --run X`): after
  round 0, the generator writes a second version of role/scope/style ("direct, short imperative
  rules"); safety sections, tools, retrieval and model are identical. It takes the same exam;
  it must pass MORE cases to win (a tie keeps the original). The winner becomes agent.yaml and
  round 0, so the fix loop starts from it. One challenger only: +1 test round (~5 min on
  MARPOL, ~17 on port-call), the owner's limit was under 30 min.
- Real check on a copy of the MARPOL run (prompt as first generated): A 18/24, B 21/24, B won
  and became the agent; lint OK. One run on 24 cases: a 3-case gap is suggestive, not proof.
- 3 new tests (149 total).

### Repository layout (2026-11-30, owner's request)

- Code, tests, prompts, demos and runs moved into `code/`; new `reports/` (both demo reports +
  index) and `video/` (the demo video). `docs/` stays at the top (GitHub Pages serves only `/`
  or `/docs`).
- Kept at the top so every existing link keeps working: `scripts/install.sh` (the one-line
  install URL), `streamlit_app.py` + `requirements.txt` (Streamlit Cloud cannot change an app's
  file path without redeploying). Each only points into `code/`. The installer moves bots from
  older installs into `code/bots`.
