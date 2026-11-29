"""A fake model for tests: deterministic, instant, no Ollama needed."""

from __future__ import annotations

import hashlib
import re
from types import SimpleNamespace

from forgeai.llm import Usage


class FakeLLM:
    """`answers` maps purpose -> object (or list of objects, returned in order)."""

    def __init__(self, answers: dict | None = None):
        self.answers = answers or {}
        self.s = SimpleNamespace(embed_model="fake-embed", model="fake", agent_model="fake-agent")
        self.usage = Usage()
        self.prompts: list[tuple[str, str]] = []

    def ask(self, prompt, schema, *, system=None, purpose="general", temperature=0.0):
        self.prompts.append((purpose, prompt))
        a = self.answers[purpose]
        if isinstance(a, list):
            return a.pop(0)
        return a

    def embed(self, texts):
        """Bag-of-words hashed into 64 dims: similar words -> similar vectors."""
        out = []
        for t in texts:
            v = [0.0] * 64
            for w in re.findall(r"[a-z0-9]+", t.lower()):
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 64] += 1.0
            out.append(v)
        return out
