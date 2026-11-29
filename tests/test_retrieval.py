import pytest

from forgeai.docs import load_folder
from forgeai.retrieval import BM25, Index, make_chunks
from tests.fakes import FakeLLM


def _corpus(tmp_path):
    (tmp_path / "a.txt").write_text(" ".join(f"w{i}" for i in range(300)))
    (tmp_path / "b.txt").write_text("Sewage may not be discharged. Food waste 12 nautical miles.")
    return load_folder(tmp_path)


def test_chunks_overlap_and_have_unique_ids(tmp_path):
    chunks = make_chunks(_corpus(tmp_path), chunk_words=100, overlap=20)
    a = [c for c in chunks if c.doc == "a.txt"]
    assert len(a) == 4  # starts at 0, 80, 160, 240
    assert a[0].text.split()[-20:] == a[1].text.split()[:20]  # 20-word overlap
    assert len({c.id for c in chunks}) == len(chunks)
    with pytest.raises(ValueError):
        make_chunks(_corpus(tmp_path), chunk_words=10, overlap=10)


def test_bm25_prefers_exact_term():
    s = BM25(["food waste rules", "sewage discharge rules", "plastics"]).scores("sewage")
    assert s[1] > s[0] and s[1] > s[2]


def test_search_finds_the_right_chunk_and_caches(tmp_path):
    corpus = _corpus(tmp_path)
    llm = FakeLLM()
    idx = Index.build(corpus, llm, cache_dir=tmp_path / "idx", chunk_words=100, overlap=20)
    assert idx.search("sewage discharge", llm, k=1)[0].chunk.doc == "b.txt"
    assert (tmp_path / "idx" / "index_vectors.npy").exists()
    again = Index.build(corpus, llm, cache_dir=tmp_path / "idx", chunk_words=100, overlap=20)
    assert again.vectors.shape == idx.vectors.shape
