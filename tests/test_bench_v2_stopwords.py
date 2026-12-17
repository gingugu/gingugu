"""The stopword switch the FTS experiment measures (bench/v2/stopwords_ab.py)."""

from __future__ import annotations

from bench.v2.stopwords_ab import strip_stopwords


def test_filler_words_are_dropped_and_content_kept_in_order():
    assert strip_stopwords("what did we say about the nightly ledger job") == "nightly ledger job"


def test_a_query_of_only_stopwords_is_left_whole():
    """Stripping it would leave nothing to match, so the query must not go empty."""
    assert strip_stopwords("what was that") == "what was that"


def test_case_is_ignored_when_matching_but_kept_in_the_output():
    assert strip_stopwords("What about Docker") == "Docker"
