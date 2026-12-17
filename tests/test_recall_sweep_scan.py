"""The involuntary-recall sweep scores every memory in one vectorized pass.

The gate compares these similarities against fixed thresholds (bar 0.78,
margin 0.15 over the sweep median), so the scan must return exactly what the
per-memory loop returned: same float64 arithmetic, 0.0 for a vector of another
width (another model, another space), built-in floats.
"""

from __future__ import annotations

import random

import pytest

from gingugu import recall_sweep
from gingugu.embeddings import pack
from gingugu.models import MemoryType
from gingugu.recall_gate import GateConfig
from gingugu.recall_sweep import sweep
from gingugu.storage import MemoryStore
from tests.test_true_hybrid import KeywordEmbedder

ALL_TYPES = GateConfig(types=frozenset(t.value for t in MemoryType))


def _reference(query: list[float], blob: bytes) -> float:
    """The per-memory loop the scan replaced (recall_sweep._cosine, pre-2026-12-17)."""
    import struct

    vec = struct.unpack(f"{len(blob) // 4}f", blob)
    if len(query) != len(vec):
        return 0.0
    dot = sum(a * b for a, b in zip(query, vec, strict=True))
    norm = sum(b * b for b in vec)
    qn = sum(x * x for x in query) ** 0.5
    if not norm or not qn:
        return 0.0
    return dot / (qn * norm**0.5)


@pytest.fixture
def brain(store, namespaces):
    ns = namespaces.get_or_create("sweep")
    estore = MemoryStore(store.conn, embedder=KeywordEmbedder())
    rng = random.Random(3)
    words = ("alpha", "beta", "gamma", "delta", "filler")
    for i in range(30):
        text = " ".join(rng.choice(words) for _ in range(rng.randint(1, 9)))
        estore.create(namespace_id=ns.id, type=MemoryType.FACT, title=f"m{i}", content=text)
    return store.conn


def _blobs(conn) -> dict[str, bytes]:
    return dict(conn.execute("SELECT memory_id, embedding FROM memory_embeddings"))


def test_every_similarity_equals_the_per_memory_loop(brain):
    query = [1.0, 2.0, 0.5, 0.0]
    blobs = _blobs(brain)
    cands = sweep(brain, query, ["sweep"], config=ALL_TYPES)
    assert len(cands) == 30
    for c in cands:
        assert c.similarity == pytest.approx(_reference(query, blobs[c.id]), abs=1e-12)


def test_similarities_are_builtin_floats(brain):
    cands = sweep(brain, [1.0, 0.0, 0.0, 0.0], ["sweep"], config=ALL_TYPES)
    assert all(type(c.similarity) is float for c in cands)


def test_a_vector_of_another_width_scores_zero(brain):
    victim = next(iter(_blobs(brain)))
    brain.execute(
        "UPDATE memory_embeddings SET embedding = ? WHERE memory_id = ?",
        (pack([1.0, 2.0, 3.0]), victim),
    )
    cands = {c.id: c for c in sweep(brain, [1.0, 2.0, 3.0, 4.0], ["sweep"], config=ALL_TYPES)}
    assert cands[victim].similarity == 0.0
    assert any(c.similarity > 0.0 for c in cands.values())


def test_a_zero_query_scores_every_memory_zero(brain):
    cands = sweep(brain, [0.0, 0.0, 0.0, 0.0], ["sweep"], config=ALL_TYPES)
    assert cands and all(c.similarity == 0.0 for c in cands)


def test_the_per_memory_cosine_is_gone():
    """One scan path, not two that can drift apart."""
    assert not hasattr(recall_sweep, "_cosine")
