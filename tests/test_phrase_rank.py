"""Phrase re-rank of the keyword pool (rebuild #4, phase 1 - DESIGN, red until built).

BM25 over an OR-query is blind to adjacency: a memory holding "nightly ledger
reconciliation job" verbatim scores no better than one with the same words
scattered, and the semantic half is noise on that kind of lookup (bench v2
Track D: BM25's #1 lost at fusion on 105 of 313 probes). The fix is a lexical
re-rank, never a new score: the top ``PHRASE_DEPTH`` FTS rows are stably
re-sorted by how many of the query's adjacent word pairs they hold verbatim
(pairs of two filler words excluded), THEN cut to the pool. Ties keep BM25
order, so a query with no phrase evidence ranks exactly as before.

Measured with the knobs replica (bench/v2/phase1_entrants.py, paired 95% CIs;
numbers in the design memory and the fork report).
"""

from __future__ import annotations

import pytest

from gingugu import search as _search_mod
from gingugu.models import MemoryType


@pytest.fixture
def phrase_rank():
    """Imported per test so each one fails red on its own until the module exists."""
    import importlib

    return importlib.import_module("gingugu.phrase_rank")


REL_ONLY = {"relevance": 1.0, "freshness": 0.0, "access": 0.0, "confidence": 0.0}


def test_query_bigrams_keep_pairs_with_a_content_word(phrase_rank):
    grams = phrase_rank.query_bigrams("what did we say about the nightly ledger job")
    assert ("nightly", "ledger") in grams
    assert ("ledger", "job") in grams
    assert ("the", "nightly") in grams  # one content word is enough
    assert ("what", "did") not in grams  # two filler words carry nothing
    assert ("about", "the") not in grams


def test_query_bigrams_are_case_insensitive_and_empty_for_one_word(phrase_rank):
    assert phrase_rank.query_bigrams("Ledger Job") == {("ledger", "job")}
    assert phrase_rank.query_bigrams("ledger") == set()


def test_phrase_hits_counts_distinct_pairs_held_verbatim(phrase_rank):
    grams = phrase_rank.query_bigrams("nightly ledger reconciliation job")
    assert phrase_rank.phrase_hits(grams, "the nightly ledger reconciliation job ran") == 3
    assert phrase_rank.phrase_hits(grams, "job reconciliation ledger nightly") == 0
    # distinct pairs, not occurrences: repetition cannot buy rank
    assert phrase_rank.phrase_hits(grams, "nightly ledger, nightly ledger, nightly ledger") == 1


def test_reorder_is_stable_and_leaves_rows_past_the_depth_alone(phrase_rank):
    rows = [
        {"id": "a", "title": "", "content": "ledger then job"},
        {"id": "b", "title": "", "content": "the ledger job"},
        {"id": "c", "title": "", "content": "nothing"},
        {"id": "d", "title": "", "content": "ledger job"},
        {"id": "e", "title": "", "content": "ledger job"},  # past depth: untouched
    ]
    out = phrase_rank.reorder(rows, "ledger job", depth=4)
    assert [r["id"] for r in out] == ["b", "d", "a", "c", "e"]


def test_reorder_without_phrase_evidence_is_the_identity(phrase_rank):
    rows = [{"id": str(i), "title": "", "content": f"ledger {i}"} for i in range(5)]
    assert phrase_rank.reorder(rows, "ledger", depth=200) == rows


def _mk(store, ns, title, content):
    return store.create(namespace_id=ns.id, type=MemoryType.FACT, title=title, content=content)


def test_the_verbatim_phrase_outranks_its_scattered_words(store, namespaces):
    ns = namespaces.get_or_create("phrase")
    target = _mk(store, ns, "handoff", "Also: the nightly ledger reconciliation job is paused.")
    for i in range(4):
        _mk(
            store, ns, f"noise {i}",
            "ledger notes. reconciliation later. job board. nightly build. " * 3,
        )  # fmt: skip
    hits = _search_mod.search(
        store.conn, query="nightly ledger reconciliation job", namespace_id=ns.id,
        limit=5, weights=REL_ONLY,
    )  # fmt: skip
    assert hits and hits[0].id == target.id


def test_a_phrase_holder_past_the_keyword_pool_is_rescued(store, namespaces):
    """BM25 rank > SEMANTIC_COHORT (40) is outside the pool today; the phrase brings it in."""
    ns = namespaces.get_or_create("phrase-deep")
    for i in range(60):
        # Every word, never the pair: "ledger" and "job" are never adjacent here.
        _mk(store, ns, f"note {i}", "ledger ledger ledger ledger and job job job job")
    target = _mk(
        store, ns, "a long note",
        "unrelated words here. " * 40 + "the ledger job moved to friday.",
    )  # fmt: skip
    hits = _search_mod.search(
        store.conn, query="ledger job", namespace_id=ns.id, limit=10, weights=REL_ONLY
    )
    assert target.id in [h.id for h in hits[:3]]


def test_bench_replica_runs_production_phrase_depth(phrase_rank):
    """The knobs replica's defaults must be production, or every bench number lies."""
    from bench.v2.knobs import DEFAULT

    assert DEFAULT.phrase_depth == phrase_rank.PHRASE_DEPTH
