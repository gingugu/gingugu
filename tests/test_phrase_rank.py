"""Verbatim-phrase promotion in the keyword pool (rebuild #4 phase 1 - DESIGN, red until built).

BM25 over an OR-query is blind to adjacency: a memory holding "nightly ledger
reconciliation job" verbatim scores no better than one with the same words
scattered, and the semantic half is noise on that kind of lookup (bench v2
Track D, live: BM25's #1 lost at fusion on 105 of 313 probes).

The design is a lexical re-rank, never a new score. The top ``PHRASE_DEPTH``
FTS rows are scanned; a row holding EVERY one of the query's adjacent word pairs
(pairs of two filler words excluded; at least ``MIN_PAIRS`` of them) moves to the
front, in BM25 order; everything else keeps its BM25 order; THEN the pool is cut.
A query with no verbatim holder ranks exactly as before.

Why "every pair": promoting on ANY pair, or on half of them, buys Track D
+0.20..0.25 MRR but costs the judged real queries (A/B/C MRR -0.05..-0.08 at any
pair, track A -0.010 [-0.016,-0.004] at half). All pairs, depth 200: Track D
MRR +0.101 [+0.083,+0.118], A/B/C unchanged within +/-0.001 (zero new unjudged
hits). Measured with bench/v2/phase1_entrants.py + phase1_abc.py.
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


def _rows(*contents: str) -> list[dict]:
    return [{"id": chr(97 + i), "title": "", "content": c} for i, c in enumerate(contents)]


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


def test_only_a_row_holding_every_pair_is_promoted_and_order_is_stable(phrase_rank):
    rows = _rows(
        "ledger job board",  # a: two of three pairs - partial, stays put
        "the ledger job board",  # b: all three pairs -> promoted
        "nothing",  # c
        "board then the ledger job board",  # d: all three -> promoted, after b
        "the ledger job board",  # e: past the depth - untouched
    )
    out = phrase_rank.reorder(rows, "the ledger job board", depth=4)
    assert [r["id"] for r in out] == ["b", "d", "a", "c", "e"]


def test_a_query_with_fewer_than_min_pairs_never_reorders(phrase_rank):
    """Two words make one pair: too weak to override BM25 (and a no-op on A/B/C)."""
    assert phrase_rank.MIN_PAIRS == 2
    rows = _rows("ledger then job", "the ledger job", "ledger job")
    assert phrase_rank.reorder(rows, "ledger job", depth=200) == rows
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
        # Every word, never a pair: no two query words are adjacent here.
        _mk(store, ns, f"note {i}", "ledger ledger ledger and job job job and moved moved")
    target = _mk(
        store, ns, "a long note",
        "unrelated words here. " * 40 + "the ledger job moved to friday.",
    )  # fmt: skip
    hits = _search_mod.search(
        store.conn, query="ledger job moved", namespace_id=ns.id, limit=10, weights=REL_ONLY
    )
    assert target.id in [h.id for h in hits[:3]]


def test_bench_replica_runs_production_phrase_promotion(phrase_rank):
    """The knobs replica's defaults must be production, or every bench number lies."""
    from bench.v2.knobs import DEFAULT

    assert DEFAULT.phrase_depth == phrase_rank.PHRASE_DEPTH == 200
    assert DEFAULT.phrase_min == 1.0


def test_the_substring_screen_never_decides_a_promotion(phrase_rank):
    """The words-as-substrings check only rules rows OUT; tokens still decide.

    "ledgers jobboard" holds every pair word as a substring but no pair as
    tokens, so it must not be promoted; "Ledger, JOB board" holds them all.
    """
    rows = _rows("nothing here", "the ledgers jobboard", "the Ledger, JOB board")
    out = phrase_rank.reorder(rows, "the ledger job board", depth=200)
    assert [r["id"] for r in out] == ["c", "a", "b"]
