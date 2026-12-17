"""The FTS query drops filler words (decision 2026-12-17, rebuild #4 lead 1).

``build_match_query`` ORs every token, so "what did we say about X" matched
nearly every memory on its filler and let wordy memories crowd out the topic.
Measured on bench v2 (2026-12-15 snapshot, paired 95% CIs, on top of RRF
k=10 / semantic 0.75): real user prompts (track B) nDCG@10 +0.036, R@10 +0.057;
agent queries (track A) unchanged; nothing regressed. The list is production's
own ``chunking.QUERY_STOPWORDS``, already used to pick a memory's piece.
"""

from __future__ import annotations

from gingugu.models import MemoryType
from gingugu.search import build_match_query, search


def test_filler_words_leave_the_match_query():
    assert build_match_query("what did we say about the nightly ledger") == (
        '"nightly" OR "ledger"'
    )


def test_a_query_of_only_stopwords_still_matches_on_them():
    """Dropping them would leave nothing to search: keep the query whole."""
    assert build_match_query("what was that") == '"what" OR "was" OR "that"'


def test_stopwords_are_matched_case_insensitively_and_content_keeps_its_case():
    assert build_match_query("What about Docker") == '"Docker"'


def test_an_empty_query_still_has_no_match():
    assert build_match_query("   ") is None


def test_a_wordy_memory_no_longer_outranks_the_topic(store, namespaces):
    """Before: the filler-dense note matched every word of the question."""
    ns = namespaces.get_or_create("filler")
    topic = store.create(
        namespace_id=ns.id,
        type=MemoryType.FACT,
        title="ledger reconciliation",
        content="The nightly ledger reconciliation job runs at 02:00.",
    )
    store.create(
        namespace_id=ns.id,
        type=MemoryType.FACT,
        title="what did we say about it",
        content="what did we say about that, what did we say about this, what did we say",
    )
    hits = search(
        store.conn,
        query="what did we say about the ledger",
        namespace_id=ns.id,
        limit=5,
        weights={"relevance": 1.0, "freshness": 0.0, "access": 0.0, "confidence": 0.0},
    )
    assert hits and hits[0].id == topic.id
