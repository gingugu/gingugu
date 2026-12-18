"""Verbatim-phrase promotion: the keyword pool's answer to "where did we say X?".

The FTS query ORs the query's words, so BM25 is blind to adjacency: a memory
holding "nightly ledger reconciliation job" verbatim scores no better than one
with those words scattered, and the semantic half of the fusion is noise on
that kind of lookup. Measured on bench v2 (2026-12-18, Track D live): BM25 had
the target at #1 on 313 probes and the fused ranking lost it on 105.

So the top ``PHRASE_DEPTH`` FTS rows are re-ordered before the pool is cut: a
row holding EVERY one of the query's adjacent word pairs moves to the front,
and every row keeps its BM25 order within its group. It is a re-order, never a
new score, and a query with no such holder ranks exactly as before.

Why every pair, and why at least ``MIN_PAIRS``: promoting on any single pair, or
on half of them, also lifted Track D but cost real queries (judged tracks A/B/C,
MRR -0.05 to -0.08 on any pair, track A -0.010 on half), because a shared pair
like "the board" is weak evidence against BM25's own #1. Every pair at depth 200:
Track D MRR +0.101 [+0.083, +0.118]; A/B/C and LongMemEval unchanged.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from .chunking import QUERY_STOPWORDS

PHRASE_DEPTH = 200
MIN_PAIRS = 2

_WORD = re.compile(r"\w+", re.UNICODE)


def _words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]


def query_bigrams(query: str) -> set[tuple[str, str]]:
    """The query's adjacent word pairs, lower-cased, minus pairs of two filler words."""
    words = _words(query)
    return {
        (a, b)
        for a, b in zip(words, words[1:], strict=False)
        if not (a in QUERY_STOPWORDS and b in QUERY_STOPWORDS)
    }


def phrase_hits(grams: set[tuple[str, str]], text: str) -> int:
    """How many distinct pairs of ``grams`` ``text`` holds verbatim (repeats count once)."""
    if not grams:
        return 0
    words = _words(text)
    return len(grams & set(zip(words, words[1:], strict=False)))


def _text(row: Mapping[str, Any]) -> str:
    return f"{row['title'] or ''} {row['content'] or ''}"


def _holds_all(grams: set[tuple[str, str]], words: set[str], text: str) -> bool:
    """Whether ``text`` holds every pair. Tokenizing is the cost, so a row missing
    any pair word even as a substring - a necessary condition - is ruled out first.
    Measured: tokenizing all 200 rows was ~29 ms a search; the screen leaves few."""
    low = text.lower()
    if not all(w in low for w in words):
        return False
    return phrase_hits(grams, text) == len(grams)


def reorder(rows: Sequence[Any], query: str, depth: int = PHRASE_DEPTH) -> list[Any]:
    """BM25-ordered ``rows`` with every-pair holders in the top ``depth`` moved first.

    Rows past ``depth`` are never moved. A query with fewer than ``MIN_PAIRS``
    pairs, or no row holding all of them, comes back in its original order.
    """
    grams = query_bigrams(query)
    if len(grams) < MIN_PAIRS:
        return list(rows)
    head = list(rows[:depth])
    words = {w for pair in grams for w in pair}
    full = [_holds_all(grams, words, _text(r)) for r in head]
    if not any(full):
        return list(rows)
    promoted = [r for r, f in zip(head, full, strict=True) if f]
    rest = [r for r, f in zip(head, full, strict=True) if not f]
    return promoted + rest + list(rows[depth:])
