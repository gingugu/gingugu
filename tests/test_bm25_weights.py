"""BM25 column weights for the keyword pool (rebuild #4 phase 2 - DESIGN, red until built).

``memories_fts`` indexes title, content and about. ``bm25(memories_fts)`` weighs
them equally, so a memory whose title or ``about`` - the author's own line saying what the
memory is FOR - names the query's topic scores no better than one that mentions
the word in passing deep in its body.

Measured on bench v2 (2026-12-18, judged A/B/C with 0 unjudged hits, 539 new
Sonnet pairs; Track D live; LongMemEval M), weights (title, content, about):
- (2, 1, 2), chosen: A/B/C nDCG@10 +0.008 [+0.005,+0.011], R@10 +0.011
  [+0.003,+0.018]; agent queries (A) nDCG +0.009, R@10 +0.013; prompts (B) nDCG
  +0.008. Cost: Track D MRR -0.018 [-0.028,-0.008] (verbatim probes, after phrase
  promotion's +0.101). LongMemEval recall_all@10 +0.006 (title; no about there).
- (1, 1, 2): nDCG +0.002, R@10 +0.005, Track D flat - the conservative fallback.
Deeper pools (60/80/120) lift prompt recall but cost Track D -0.015..-0.031 and
up to +8.6 ms; IDF pruning of long queries is dead (MRR -0.019..-0.029); entrant
cap 10 is flat (dead fix #5 holds).

Only ``search()``'s keyword pool changes; involuntary recall's sweep keeps its own
unweighted order.
"""

from __future__ import annotations

from gingugu import search as search_mod
from gingugu.models import MemoryType

REL_ONLY = {"relevance": 1.0, "freshness": 0.0, "access": 0.0, "confidence": 0.0}


def test_the_weights_are_the_measured_ones():
    assert search_mod.BM25_WEIGHTS == (2.0, 1.0, 2.0)  # title, content, about


def test_the_pool_query_uses_the_weights():
    assert search_mod.bm25_expr() == "bm25(memories_fts, 2.0, 1.0, 2.0)"


def _mk(store, ns, title, content, about=None):
    return store.create(
        namespace_id=ns.id, type=MemoryType.FACT, title=title, content=content, about=about
    )


def test_a_memory_about_the_topic_outranks_a_passing_mention(store, namespaces):
    """Same words, same length: the one whose `about` names the topic comes first."""
    ns = namespaces.get_or_create("about-weight")
    body = "notes on the week, deploys, reviews and the usual chores. " * 3
    mention = _mk(store, ns, "weekly notes", body + "the ledger came up once.", "weekly notes")
    owner = _mk(store, ns, "weekly notes", body + "the weekly notes came up once.", "ledger")
    hits = search_mod.search(
        store.conn, query="ledger", namespace_id=ns.id, limit=5, weights=REL_ONLY
    )
    ids = [h.id for h in hits]
    assert ids.index(owner.id) < ids.index(mention.id)


def test_a_memory_titled_for_the_topic_outranks_a_passing_mention(store, namespaces):
    ns = namespaces.get_or_create("title-weight")
    body = "notes on the week, deploys, reviews and the usual chores. " * 3
    mention = _mk(store, ns, "weekly notes", body + "the ledger came up once.")
    owner = _mk(store, ns, "ledger notes", body + "the weekly came up once.")
    hits = search_mod.search(
        store.conn, query="ledger", namespace_id=ns.id, limit=5, weights=REL_ONLY
    )
    ids = [h.id for h in hits]
    assert ids.index(owner.id) < ids.index(mention.id)


def test_bench_replica_defaults_to_production_weights():
    from bench.v2.knobs import DEFAULT_BM25_WEIGHTS

    assert DEFAULT_BM25_WEIGHTS == search_mod.BM25_WEIGHTS
