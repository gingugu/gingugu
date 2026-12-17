"""Vectorized semantic scan (decision 2026-12-17: numpy is a real dependency).

The semantic pool scored every stored embedding with a pure-Python cosine:
about 6,100 calls per search on a 6,354-memory brain, 81% of search() time.
One float64 matrix product replaces the loop. Measured on bench v2: 539 ms ->
74 ms per search, identical top-10 on real queries. These tests pin that the
scan returns exactly what the per-row ``cosine`` returned, so no ranking moves.
"""

from __future__ import annotations

import random
import tomllib
from pathlib import Path

import pytest

from gingugu import embeddings as emb
from gingugu import semantic_pool
from gingugu.models import MemoryType
from gingugu.search import search
from gingugu.storage import MemoryStore
from gingugu.vector_scan import cosine_many
from tests.test_true_hybrid import KeywordEmbedder


def _vecs(n: int, dim: int, seed: int) -> list[list[float]]:
    rng = random.Random(seed)
    return [[rng.uniform(-1, 1) for _ in range(dim)] for _ in range(n)]


def test_each_score_equals_the_per_row_cosine():
    query = _vecs(1, 384, 1)[0]
    rows = _vecs(50, 384, 2)
    # Stored vectors are float32 blobs: compare against what unpack gives back.
    blobs = [emb.pack(v) for v in rows]
    got = cosine_many(query, blobs)
    want = [emb.cosine(query, emb.unpack(b)) for b in blobs]
    assert got == pytest.approx(want, abs=1e-12)


def test_scores_are_builtin_floats():
    """A numpy scalar reaching the MCP serializer was stringified once (0.x)."""
    got = cosine_many([1.0, 0.0], [emb.pack([1.0, 0.0]), emb.pack([0.0, 1.0])])
    assert all(type(s) is float for s in got)
    assert got == [1.0, 0.0]


def test_degenerate_vectors_score_zero_like_cosine():
    assert cosine_many([0.0, 0.0], [emb.pack([1.0, 2.0])]) == [0.0]
    assert cosine_many([1.0, 2.0], [emb.pack([0.0, 0.0])]) == [0.0]


def test_an_override_replaces_its_row():
    """A long memory is scored on its chosen piece, not its head vector."""
    blobs = [emb.pack([1.0, 0.0]), emb.pack([1.0, 0.0])]
    got = cosine_many([0.0, 1.0], blobs, overrides={1: [0.0, 3.0]})
    assert got == pytest.approx([0.0, 1.0])


def test_no_rows_is_no_scores():
    assert cosine_many([1.0, 0.0], []) == []


def test_numpy_is_a_declared_dependency():
    root = Path(__file__).resolve().parent.parent
    deps = tomllib.loads((root / "pyproject.toml").read_text())["project"]["dependencies"]
    assert any(d.split(">")[0].split("=")[0].strip() == "numpy" for d in deps)


def test_semantic_ranking_is_unchanged_by_the_scan(store, namespaces, monkeypatch):
    """The pool ranks the same with the vectorized scan as with per-row cosine."""
    ns = namespaces.get_or_create("scan")
    estore = MemoryStore(store.conn, embedder=KeywordEmbedder())
    for i, text in enumerate(
        ["alpha alpha beta", "beta gamma", "gamma delta delta", "alpha delta", "beta beta"]
    ):
        estore.create(namespace_id=ns.id, type=MemoryType.FACT, title=f"m{i}", content=text)

    def ranked():
        return [
            m.id
            for m in search(
                store.conn,
                query="alpha beta",
                namespace_id=ns.id,
                limit=5,
                weights={"relevance": 1.0, "freshness": 0.0, "access": 0.0, "confidence": 0.0},
                embedder=KeywordEmbedder(),
            )
        ]

    fast = ranked()

    def per_row(query, blobs, overrides=None):
        overrides = overrides or {}
        return [emb.cosine(query, overrides.get(i) or emb.unpack(b)) for i, b in enumerate(blobs)]

    monkeypatch.setattr(semantic_pool, "cosine_many", per_row)
    assert ranked() == fast


def test_a_malformed_stored_vector_is_skipped_not_fatal(store, namespaces):
    ns = namespaces.get_or_create("bad-blob")
    estore = MemoryStore(store.conn, embedder=KeywordEmbedder())
    good = estore.create(namespace_id=ns.id, type=MemoryType.FACT, title="g", content="alpha beta")
    bad = estore.create(namespace_id=ns.id, type=MemoryType.FACT, title="b", content="alpha")
    store.conn.execute(
        "UPDATE memory_embeddings SET embedding = ? WHERE memory_id = ?", (b"\x00\x01", bad.id)
    )
    hits = search(
        store.conn,
        query="alpha beta",
        namespace_id=ns.id,
        limit=5,
        weights={"relevance": 1.0, "freshness": 0.0, "access": 0.0, "confidence": 0.0},
        embedder=KeywordEmbedder(),
    )
    assert good.id in [m.id for m in hits]
