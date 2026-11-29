"""Split documents into chunks and search them.

Search is "hybrid": two rankings are combined.
- meaning: embeddings (vectors) from a local embedding model, compared by cosine similarity;
- keywords: BM25, the classic word-overlap score (good at exact terms like "sewage", "Reg. 4").
The two rankings are merged with Reciprocal Rank Fusion (RRF): a chunk ranked high by
either method ends up near the top. Chunk size, overlap and top-k are parameters, so the
agent generator (Phase 2) and the optimizer (Phase 5) can change them.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from .docs import Corpus

DOC_PREFIX, QUERY_PREFIX = "search_document: ", "search_query: "  # nomic-embed-text convention
EMBED_BATCH = 32
RRF_K = 60


@dataclass
class Chunk:
    id: str
    doc: str
    page: int | None
    text: str


@dataclass
class Hit:
    chunk: Chunk
    score: float


def make_chunks(corpus: Corpus, chunk_words: int = 180, overlap: int = 40) -> list[Chunk]:
    """Word-window chunks inside each page, so every chunk has one page number."""
    if overlap >= chunk_words:
        raise ValueError("overlap must be smaller than chunk_words")
    chunks: list[Chunk] = []
    step = chunk_words - overlap
    for doc in corpus.documents:
        for page_no, text in enumerate(doc.pages, start=1):
            words = text.split()
            if not words:
                continue
            for start in range(0, max(len(words) - overlap, 1), step):
                piece = " ".join(words[start:start + chunk_words])
                chunks.append(Chunk(id=f"c{len(chunks) + 1}", doc=doc.name,
                                    page=page_no if doc.info.kind == "pdf" else None, text=piece))
    return chunks


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25:
    def __init__(self, texts: list[str], k1: float = 1.5, b: float = 0.75):
        self.docs = [Counter(_tokens(t)) for t in texts]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg = (sum(self.lens) / len(self.lens)) if self.lens else 0
        df = Counter(w for d in self.docs for w in d)
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}
        self.k1, self.b = k1, b

    def scores(self, query: str) -> list[float]:
        q = _tokens(query)
        out = []
        for d, ln in zip(self.docs, self.lens):
            s = 0.0
            for w in q:
                if w in d:
                    tf = d[w]
                    s += self.idf[w] * tf * (self.k1 + 1) / (
                        tf + self.k1 * (1 - self.b + self.b * ln / (self.avg or 1)))
            out.append(s)
        return out


class Index:
    """Chunks + their vectors + a keyword index. Cached on disk so runs can reuse it."""

    def __init__(self, chunks: list[Chunk], vectors: np.ndarray):
        self.chunks = chunks
        self.vectors = vectors
        self.bm25 = BM25([c.text for c in chunks])
        self.by_id = {c.id: c for c in chunks}

    @classmethod
    def build(cls, corpus: Corpus, llm, cache_dir: Path | None = None,
              chunk_words: int = 180, overlap: int = 40) -> "Index":
        chunks = make_chunks(corpus, chunk_words, overlap)
        key = _cache_key(chunks, llm.s.embed_model)
        if cache_dir and (cache_dir / "index_meta.json").exists():
            meta = json.loads((cache_dir / "index_meta.json").read_text())
            if meta.get("key") == key:
                return cls(chunks, np.load(cache_dir / "index_vectors.npy"))
        vecs = []
        for i in range(0, len(chunks) if getattr(llm, "can_embed", True) else 0, EMBED_BATCH):
            vecs += llm.embed([DOC_PREFIX + c.text for c in chunks[i:i + EMBED_BATCH]])
        matrix = _normalise(np.array(vecs, dtype=np.float32)) if vecs else np.zeros((0, 1))
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)
            np.save(cache_dir / "index_vectors.npy", matrix)
            (cache_dir / "index_meta.json").write_text(json.dumps({"key": key}))
            (cache_dir / "chunks.json").write_text(
                json.dumps([asdict(c) for c in chunks], indent=1, ensure_ascii=False))
        return cls(chunks, matrix)

    def search(self, query: str, llm, k: int = 6) -> list[Hit]:
        if not self.chunks:
            return []
        kw = np.array(self.bm25.scores(query))
        rankings = [np.argsort(-kw)]
        if getattr(llm, "can_embed", True) and len(self.vectors) == len(self.chunks):
            qv = _normalise(np.array(llm.embed([QUERY_PREFIX + query]), dtype=np.float32))[0]
            rankings.insert(0, np.argsort(-(self.vectors @ qv)))
        # online backend without embeddings (Groq): keyword ranking only
        fused = np.zeros(len(self.chunks))
        for ranking in rankings:
            for rank, idx in enumerate(ranking):
                fused[idx] += 1.0 / (RRF_K + rank + 1)
        top = np.argsort(-fused)[:k]
        return [Hit(self.chunks[i], float(fused[i])) for i in top]


def _normalise(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)


def _cache_key(chunks: list[Chunk], model: str) -> str:
    h = hashlib.sha256(model.encode())
    for c in chunks:
        h.update(c.id.encode() + c.doc.encode() + c.text.encode())
    return h.hexdigest()
