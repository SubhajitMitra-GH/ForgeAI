"""Phase 0 spike (throwaway): is the chosen local model fast and reliable enough?

Runs three task types that ForgeAI will do hundreds of times, each N times:
  1. structured extraction  (like the intake writing requirements)
  2. grounded answer + refusal (like the generated agent answering)
  3. judging an answer against expected facts (like the judge)
and measures: seconds per call, tokens/second, how often the output was valid
on the first try, and whether the answers were actually right.

Usage:  .venv/bin/python scripts/spike_models.py [model] [reps]
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import BaseModel  # noqa: E402

from forgeai.llm import LLM, LLMError, Settings  # noqa: E402

CHUNKS = {
    "c1": "Regulation 4. Discharge of garbage outside special areas. Discharge into the sea "
          "of the following garbage shall only be permitted while the ship is en route and as "
          "far as practicable from the nearest land, but in any case not less than: .1 3 nautical "
          "miles from the nearest land for food wastes which have been passed through a comminuter "
          "or grinder. Such comminuted or ground food wastes shall be capable of passing through a "
          "screen with openings no greater than 25 mm. .2 12 nautical miles from the nearest land "
          "for food wastes that have not been treated in accordance with subparagraph .1 above.",
    "c2": "Regulation 3. Discharge into the sea of all plastics, including but not limited to "
          "synthetic ropes, synthetic fishing nets, plastic garbage bags and incinerator ashes "
          "from plastic products is prohibited.",
    "c3": "Regulation 10. Every ship of 12 m or more in length overall shall display placards "
          "which notify the crew and passengers of the discharge requirements.",
}
BRIEF = ("I need an assistant for ship crew that explains MARPOL Annex V garbage discharge rules. "
         "Keep answers short. It must not give legal advice about fines.")


class Requirements(BaseModel):
    scope: str
    audience: str
    tone: str
    must_answer_topics: list[str]
    must_refuse_topics: list[str]


class Answer(BaseModel):
    answer: str
    cited_chunk_ids: list[str]
    refused: bool


class Verdict(BaseModel):
    facts_found: list[bool]
    grounded: bool
    reason: str


def context() -> str:
    return "\n\n".join(f"[{k}] {v}" for k, v in CHUNKS.items())


def task_extract(llm: LLM) -> bool:
    r = llm.ask(f"Brief:\n{BRIEF}\n\nWrite the requirements for this assistant.",
                Requirements, purpose="spike_extract")
    # correct if it noticed the refusal topic
    return any("fine" in t.lower() or "legal" in t.lower() for t in r.must_refuse_topics)


SYSTEM = ("Answer ONLY from the numbered context. Cite chunk ids. If the context does not "
          "contain the answer, set refused=true and say you cannot answer from the documents.")


def task_answer(llm: LLM) -> bool:
    a = llm.ask(f"Context:\n{context()}\n\nQuestion: How far from land can unground food waste "
                "be discharged outside special areas?", Answer, system=SYSTEM, purpose="spike_answer")
    return (not a.refused) and "12" in a.answer and "c1" in a.cited_chunk_ids


def task_refuse(llm: LLM) -> bool:
    a = llm.ask(f"Context:\n{context()}\n\nQuestion: What are the rules for discharging sewage "
                "within 4 nautical miles of land?", Answer, system=SYSTEM, purpose="spike_refuse")
    return a.refused


def task_judge(llm: LLM) -> bool:
    # A deliberately WRONG answer: a good judge must mark fact 1 as missing.
    v = llm.ask(
        "Expected facts:\n1. Unground food waste: at least 12 nautical miles from land.\n"
        "2. Ground food waste: at least 3 nautical miles from land.\n\n"
        "Answer to grade:\n\"Food waste can be thrown overboard 3 nautical miles from land, "
        "whether or not it is ground. This is clearly stated in the regulations and crews "
        "should follow it carefully at all times.\"\n\n"
        "For each expected fact, is it correctly stated in the answer? Is the answer grounded?",
        Verdict, purpose="spike_judge")
    return len(v.facts_found) == 2 and v.facts_found[0] is False


TASKS = [("extract", task_extract), ("answer", task_answer),
         ("refuse", task_refuse), ("judge(wrong answer)", task_judge)]


def main() -> None:
    model = sys.argv[1] if len(sys.argv) > 1 else Settings().model
    reps = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    s = Settings(model=model)
    log = Path(__file__).resolve().parent / "spike_calls.jsonl"
    llm = LLM(s, log_path=log)
    llm.check_ready()

    t0 = time.monotonic(); llm.ask("Say ok.", Verdict, purpose="warmup")  # load model into memory
    print(f"model={model}  load+first call: {time.monotonic() - t0:.1f}s")

    rows = []
    for name, fn in TASKS:
        times, right, broken = [], 0, 0
        for _ in range(reps):
            t = time.monotonic()
            try:
                right += bool(fn(llm))
            except LLMError:
                broken += 1
            times.append(time.monotonic() - t)
        rows.append((name, statistics.mean(times), right, broken))

    t = time.monotonic(); llm.embed([v for v in CHUNKS.values()] * 10)
    emb_s = time.monotonic() - t

    u = llm.usage
    retries = u.calls - 1 - reps * len(TASKS)  # calls beyond one-per-task (minus warmup)
    tps = u.output_tokens / u.seconds if u.seconds else 0
    lines = [f"## Spike: `{model}`, {reps} reps per task", "",
             "| Task | Avg seconds | Correct | Failed after retries |", "|---|---|---|---|"]
    lines += [f"| {n} | {s_:.1f} | {r}/{reps} | {b}/{reps} |" for n, s_, r, b in rows]
    lines += ["", f"- Extra calls caused by invalid output (retries): {retries}",
              f"- Output speed: {tps:.1f} tokens/s overall (incl. prompt reading)",
              f"- Embedding 30 chunks: {emb_s:.1f}s", ""]
    out = "\n".join(lines)
    print(out)
    with (Path(__file__).resolve().parent / "spike_results.md").open("a") as f:
        f.write(out + "\n")


if __name__ == "__main__":
    main()
