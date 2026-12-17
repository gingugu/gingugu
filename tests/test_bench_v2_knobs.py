"""bench v2 diagnosis rig: the knob replica of search() and paired bootstrap CIs.

The replica is only an instrument if, at production defaults, it IS production.
These tests pin that on a small corpus with a deterministic embedder; the
attribution run re-checks it on every real question before reporting.
"""

from __future__ import annotations

import random

from bench.v2.ci import paired_bootstrap
from bench.v2.knobs import DEFAULT, Knobs, _fuse, prepare, rank
from gingugu import search as search_mod
from gingugu.config import _DEFAULT_WEIGHTS
from gingugu.models import MemoryType
from gingugu.storage import MemoryStore
from tests.test_true_hybrid import KeywordEmbedder

WORDS = ("alpha", "beta", "gamma", "delta", "ship", "sail", "rope", "deck")


def _corpus(store: MemoryStore, ns_id: str, n: int = 60) -> None:
    rng = random.Random(7)
    estore = MemoryStore(store.conn, embedder=KeywordEmbedder())
    for i in range(n):
        body = " ".join(rng.choice(WORDS) for _ in range(rng.randint(3, 30)))
        estore.create(namespace_id=ns_id, type=MemoryType.FACT, title=f"m{i}", content=body)


def test_fuse_at_defaults_is_production_fusion():
    rng = random.Random(3)
    for _ in range(50):
        ids = [f"m{i}" for i in range(30)]
        bm25 = {m: i + 1 for i, m in enumerate(rng.sample(ids, 20))}
        sem = {m: i + 1 for i, m in enumerate(rng.sample(ids, 15))}
        assert _fuse(bm25, sem, DEFAULT) == search_mod._fuse_ranks(bm25, sem)
    assert _fuse({"a": 1}, {}, DEFAULT) == search_mod._fuse_ranks({"a": 1}, None)


def test_replica_at_defaults_returns_what_production_returns(store, namespaces):
    ns_id = namespaces.get_or_create("test-ns").id
    _corpus(store, ns_id)
    emb = KeywordEmbedder()
    w = dict(_DEFAULT_WEIGHTS)
    for query in ("alpha ship", "rope", "gamma delta deck", "sail beta alpha", "zzz alpha"):
        prod = search_mod.search(
            store.conn, query=query, namespace_id=ns_id, limit=10, weights=w, embedder=emb
        )
        prep = prepare(store.conn, query=query, namespace_id=ns_id, embedder=emb, depth=200)
        got = rank(store.conn, prep, DEFAULT, weights=w, decay_lambda=0.01).final
        assert got == [m.id for m in prod], query


def test_knobs_change_the_ranking(store, namespaces):
    ns_id = namespaces.get_or_create("test-ns").id
    _corpus(store, ns_id)
    emb = KeywordEmbedder()
    w = dict(_DEFAULT_WEIGHTS)
    prep = prepare(store.conn, query="alpha ship", namespace_id=ns_id, embedder=emb, depth=200)
    base = rank(store.conn, prep, DEFAULT, weights=w, decay_lambda=0.01)
    no_sem = rank(store.conn, prep, Knobs(w_sem=0.0), weights=w, decay_lambda=0.01)
    assert base.final != no_sem.final
    assert set(base.bm25_rank) == set(no_sem.bm25_rank)


def test_trace_records_every_stage(store, namespaces):
    ns_id = namespaces.get_or_create("test-ns").id
    _corpus(store, ns_id)
    emb = KeywordEmbedder()
    prep = prepare(store.conn, query="alpha", namespace_id=ns_id, embedder=emb, depth=200)
    t = rank(store.conn, prep, DEFAULT, weights=dict(_DEFAULT_WEIGHTS), decay_lambda=0.01)
    top = t.final[0]
    assert top in t.fused_rank and top in t.composite_rank
    assert len(t.bm25_rank) <= max(DEFAULT.cohort, 10)


def test_paired_bootstrap_sees_a_real_difference_and_not_noise():
    rng = random.Random(1)
    a = [rng.random() for _ in range(400)]
    better = [x + 0.1 for x in a]
    d, lo, hi = paired_bootstrap(better, a, n=500, seed=2)
    assert abs(d - 0.1) < 1e-9 and lo > 0.09 and hi < 0.11
    noisy = [x + rng.gauss(0, 0.2) for x in a]
    d, lo, hi = paired_bootstrap(noisy, a, n=500, seed=2)
    assert lo < 0 < hi or abs(d) < 0.05


def test_paired_bootstrap_is_deterministic_and_paired():
    a, b = [1.0, 0.0, 1.0, 0.0], [1.0, 0.0, 1.0, 0.0]
    assert paired_bootstrap(a, b, n=200, seed=5) == (0.0, 0.0, 0.0)
    x, y = [0.3, 0.9, 0.1], [0.2, 0.5, 0.0]
    assert paired_bootstrap(x, y, n=200, seed=5) == paired_bootstrap(x, y, n=200, seed=5)


def test_a_miss_is_bucketed_by_the_first_stage_that_lost_it():
    from bench.v2.knobs import Trace
    from bench.v2.phase0_d import bucket

    def t(bm25=None, sem=None, fused=None, comp=None):
        return Trace([], bm25 or {}, sem or {}, fused or {}, comp or {})

    assert bucket("x", [], t()) == "not_in_fts"
    assert bucket("x", ["a"] * 50 + ["x"], t()) == "fts_beyond_pool"
    assert bucket("x", ["x"], t(bm25={"x": 3}, fused={"x": 14})) == "fusion_out"
    assert bucket("x", ["a"] * 20 + ["x"], t(bm25={"x": 21}, fused={"x": 15})) == "pool_not_lifted"
    assert bucket("x", ["x"], t(bm25={"x": 2}, fused={"x": 4}, comp={"x": 12})) == "composite_out"


def test_track_d_report_carries_paired_cis_against_hybrid():
    from bench.v2.probes import paired_cis
    from bench.v2.schema import Question

    qs = [Question(id=f"q{i}", track="D", query="x", namespaces=(), asked_at=None,
                   source="probe:head:t") for i in range(6)]  # fmt: skip
    labels = {q.id: {f"t{q.id}": 2} for q in qs}
    hybrid = {q.id: [f"t{q.id}"] for q in qs}
    worse = {q.id: ["other", f"t{q.id}"] for q in qs}
    cis = paired_cis(qs, labels, {"hybrid": hybrid, "bm25": worse}, base="hybrid")
    delta, lo, hi = cis["bm25"]["mrr"]
    assert delta == -0.5 and lo == hi == -0.5


def test_rrf_grid_crosses_k_with_semantic_weight_around_base():
    from bench.v2.sweep import BASE, configs

    grid = configs("rrf")
    assert grid[BASE] == DEFAULT
    assert grid["rrf_k=5,w_sem=0.5"] == Knobs(rrf_k=5, w_sem=0.5)
    ks = {c.rrf_k for n, c in grid.items() if n != BASE}
    assert ks == {1, 3, 5, 10, 15, 20}
    assert len(grid) == 1 + 6 * 3
    assert configs() == configs("knobs"), "the default grid is unchanged"


def test_abc_knobs_scores_every_config_on_the_same_answerable_questions():
    from bench.v2.abc_knobs import _per_question, label, parse_candidate
    from bench.v2.schema import Question

    assert parse_candidate("5,0.5") == Knobs(rrf_k=5, w_sem=0.5)
    assert label(DEFAULT) == "k=10,w_sem=0.75"
    qs = [
        Question(id="a", track="A", query="x", namespaces=(), asked_at=None, source="s"),
        Question(id="b", track="B", query="y", namespaces=(), asked_at=None, source="s"),
        Question(id="n", track="B", query="z", namespaces=(), asked_at=None, source="s"),
    ]
    grades = {"a": {"m1": 2}, "b": {"m2": 2}, "n": {"m3": 1}}
    per = _per_question(qs, grades, {"a": ["m1"], "b": ["m9", "m2"], "n": ["m3"]})
    assert per["all"]["mrr"] == [1.0, 0.5], "the unanswerable question is left out"
    assert per["A"]["mrr"] == [1.0] and per["B"]["mrr"] == [0.5]
