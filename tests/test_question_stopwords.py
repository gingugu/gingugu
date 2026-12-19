"""Question words are filler too (rebuild #4 phase 1 - DESIGN, red until built).

``QUERY_STOPWORDS`` dropped "what did we say about" but kept the words a question
is made of: "how", "many", "much", "when", "me", "get". OR-ed into the FTS query
they match nearly every memory's prose. Measured on bench v2 (2026-12-18, on top
of phrase promotion, every unjudged hit judged - 523 pairs): A/B/C MRR +0.015
[+0.008,+0.021], nDCG@10 +0.013 [+0.009,+0.017]; real user prompts (track B)
MRR +0.033 [+0.017,+0.051]. Cost: Track D MRR -0.008, LongMemEval flat.

Design: ``chunking.FILLER_WORDS`` is the old list, ``chunking.QUESTION_WORDS`` the
new words, and ``QUERY_STOPWORDS`` their union - read by the FTS query and by piece
choice. Phrase promotion keeps ``FILLER_WORDS`` for its pair filter: that is the
configuration measured, and "how many" is a real phrase.
"""

from __future__ import annotations

from gingugu import chunking, phrase_rank
from gingugu.models import MemoryType
from gingugu.search import build_match_query, search

MEASURED = set("""how many much when where who whom why me am get got you your yours they them their
    there these those some just very also ever m ve s t ll d re""".split())


def test_the_question_words_are_the_measured_list():
    assert chunking.QUESTION_WORDS == MEASURED


def test_query_stopwords_are_filler_plus_question_words():
    assert chunking.QUERY_STOPWORDS == chunking.FILLER_WORDS | chunking.QUESTION_WORDS
    assert {"what", "did", "say", "about"} <= chunking.FILLER_WORDS


def test_question_words_leave_the_match_query():
    assert build_match_query("how many sports have I played competitively") == (
        '"sports" OR "played" OR "competitively"'
    )


def test_a_query_of_only_question_words_still_matches_on_them():
    assert build_match_query("how many") == '"how" OR "many"'


def test_piece_choice_ignores_question_words():
    assert chunking.query_terms("how much did the board inbox cost me") == {
        "board",
        "inbox",
        "cost",
    }


def test_phrase_pairs_still_filter_on_filler_only():
    """'how many' is a real phrase: phrase promotion was measured on the old list."""
    assert phrase_rank.query_bigrams("how many sports") == {("how", "many"), ("many", "sports")}


def test_a_question_word_dense_memory_no_longer_outranks_the_topic(store, namespaces):
    ns = namespaces.get_or_create("qwords")
    topic = store.create(
        namespace_id=ns.id, type=MemoryType.FACT, title="swimming",
        content="I swam competitively in college.",
    )  # fmt: skip
    store.create(
        namespace_id=ns.id, type=MemoryType.FACT, title="how many and how much",
        content="how many, how much, when, where, how many times, how much more, when again",
    )  # fmt: skip
    hits = search(
        store.conn, query="how many times did I swim competitively", namespace_id=ns.id,
        limit=5, weights={"relevance": 1.0, "freshness": 0.0, "access": 0.0, "confidence": 0.0},
    )  # fmt: skip
    assert hits and hits[0].id == topic.id


def test_bench_rig_measured_this_list():
    from bench.v2.phase1_stop import EXTENDED

    assert chunking.QUERY_STOPWORDS == EXTENDED
