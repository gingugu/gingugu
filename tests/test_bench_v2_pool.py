"""bench v2: candidate pooling across retrievers."""

from __future__ import annotations

import pytest
from bench.v2.pool import (
    acted_retriever,
    build_pool,
    dense_retriever,
    logged_retriever,
    search_retriever,
)
from bench.v2.schema import Question

from bench.dataset import FixtureMemory, GoldenDataset
from bench.dataset import Question as V1Question
from bench.runner import FIXTURE_WEIGHTS, build_fixture_db
from gingugu.embeddings import pack


def _mem(key, title, content, age=0, ns="gingugu", conf="verified"):
    return FixtureMemory(
        key=key,
        namespace=ns,
        type="fact",
        title=title,
        content=content,
        confidence=conf,
        age_days=age,
    )


@pytest.fixture
def brain():
    ds = GoldenDataset(
        name="t",
        description="",
        questions=[V1Question(id="x", query="x", relevant=["old"])],
        memories=[
            _mem("old", "release process old", "cut the release with the script", age=30),
            _mem("new", "release process new", "cut the release with the script v2", age=1),
            _mem("crow", "release habit", "always cut the release on friday", ns="crow", age=30),
            _mem("dep", "release deprecated", "release notes", age=30, conf="deprecated"),
        ],
    )
    conn, ids = build_fixture_db(ds)
    return conn, ids


def _asked(conn, days_ago: int) -> str:
    row = conn.execute(
        "SELECT datetime('now', ?) || '+00:00' AS t", (f"-{days_ago} days",)
    ).fetchone()
    return row["t"].replace(" ", "T")


# --- build_pool ------------------------------------------------------------


def test_build_pool_interleaves_by_rank_and_records_sources():
    q = Question(id="A-1", track="A", query="q")
    retrievers = {
        "bm25": lambda q, k: ["a", "b", "c"],
        "dense": lambda q, k: ["d", "a"],
    }
    pool = build_pool(q, retrievers, k=10)
    # rank 1 of each retriever (name order), then rank 2, then rank 3
    assert list(pool) == ["a", "d", "b", "c"]
    assert pool["a"] == ["bm25", "dense"]
    assert pool["d"] == ["dense"]


def test_build_pool_truncates_each_retriever_at_k():
    q = Question(id="A-1", track="A", query="q")
    pool = build_pool(q, {"r": lambda q, k: ["a", "b", "c"][:k] + ["z"]}, k=2)
    assert list(pool) == ["a", "b"]


# --- search_retriever ------------------------------------------------------


def test_search_retriever_respects_asked_at_and_namespaces(brain):
    conn, ids = brain
    r = search_retriever(conn, embedder=None, weights=FIXTURE_WEIGHTS, decay_lambda=0.01)
    q_now = Question(id="A-1", track="A", query="release process", namespaces=("gingugu",))
    got = r(q_now, 10)
    assert ids["old"] in got and ids["new"] in got
    assert ids["crow"] not in got  # namespace filter
    assert ids["dep"] not in got  # deprecated never returned

    q_then = Question(
        id="A-2",
        track="A",
        query="release process",
        namespaces=("gingugu",),
        asked_at=_asked(conn, 10),
    )
    got_then = r(q_then, 10)
    assert ids["old"] in got_then
    assert ids["new"] not in got_then  # written after the question was asked


def test_search_retriever_no_namespaces_means_all(brain):
    conn, ids = brain
    r = search_retriever(conn, embedder=None, weights=FIXTURE_WEIGHTS, decay_lambda=0.01)
    got = r(Question(id="A-1", track="A", query="release"), 10)
    assert ids["crow"] in got


# --- dense_retriever -------------------------------------------------------


class _FakeEmbedder:
    enabled = True

    def __init__(self, vec):
        self._vec = vec

    def encode(self, text):
        return list(self._vec)

    def encode_many(self, texts):
        return [list(self._vec) for _ in texts]


def _embed(conn, mid, vec):
    conn.execute(
        "INSERT OR REPLACE INTO memory_embeddings "
        "(memory_id, model, dim, embedding, created_at, updated_at) "
        "VALUES (?, 'fake', ?, ?, '2026-01-01', '2026-01-01')",
        (mid, len(vec), pack(vec)),
    )


def test_dense_retriever_ranks_by_cosine_with_filters(brain):
    conn, ids = brain
    _embed(conn, ids["old"], [1.0, 0.0])
    _embed(conn, ids["new"], [0.9, 0.1])
    _embed(conn, ids["crow"], [1.0, 0.0])
    _embed(conn, ids["dep"], [1.0, 0.0])
    r = dense_retriever(conn, _FakeEmbedder([1.0, 0.0]))
    q = Question(id="A-1", track="A", query="anything", namespaces=("gingugu",))
    assert r(q, 10) == [ids["old"], ids["new"]]  # crow: namespace; dep: deprecated
    q_then = Question(
        id="A-2", track="A", query="anything", namespaces=("gingugu",), asked_at=_asked(conn, 10)
    )
    assert r(q_then, 10) == [ids["old"]]
    assert r(q, 1) == [ids["old"]]


def test_dense_retriever_skips_mismatched_dims(brain):
    conn, ids = brain
    _embed(conn, ids["old"], [1.0, 0.0, 0.0])
    _embed(conn, ids["new"], [1.0, 0.0])
    r = dense_retriever(conn, _FakeEmbedder([1.0, 0.0]))
    assert r(Question(id="A-1", track="A", query="q", namespaces=("gingugu",)), 10) == [ids["new"]]


# --- logged / acted --------------------------------------------------------


def test_logged_and_acted_retrievers(brain):
    conn, ids = brain
    conn.execute(
        "INSERT INTO query_log (id, session_id, tool, query, namespaces, result_ids, extra_ids, "
        "created_at) VALUES ('ql1', 's', 'recall', 'q', 'gingugu', ?, ?, '2026-12-01')",
        (f'["{ids["old"]}"]', f'["{ids["crow"]}"]'),
    )
    for i, (act, mid) in enumerate(
        [("fetch", ids["new"]), ("forget", ids["dep"]), ("update", ids["old"])]
    ):
        conn.execute(
            "INSERT INTO query_acts (id, session_id, act, memory_id, query_id, rank, created_at) "
            "VALUES (?, 's', ?, ?, 'ql1', 1, ?)",
            (f"a{i}", act, mid, f"2026-12-01T00:0{i}:00"),
        )
    q = Question(id="A-1", track="A", query="q", source="query_log:ql1")
    assert logged_retriever(conn)(q, 10) == [ids["old"], ids["crow"]]
    # forget is not a relevance signal; order is by act time, deduped
    assert acted_retriever(conn)(q, 10) == [ids["new"], ids["old"]]

    no_source = Question(id="C-1", track="C", query="q")
    assert logged_retriever(conn)(no_source, 10) == []
    assert acted_retriever(conn)(no_source, 10) == []
