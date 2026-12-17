"""Graded retrieval metrics for bench v2.

Grades are 0..2 from the judge, keyed by memory id. A memory the judge never
saw is unjudged and counts as 0 gain, so a retriever is never rewarded for a
result nobody labelled; ``unjudged_at_k`` reports how much of the top-k that is.
Pure arithmetic, no randomness.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

RELEVANT = 2


def _dcg(gains: Sequence[int]) -> float:
    return sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(gains))


def ndcg_at_k(grades: Mapping[str, int], retrieved: Sequence[str], k: int) -> float:
    """nDCG with gain 2^g - 1 and log2 discount; 0.0 when nothing is relevant."""
    ideal = _dcg(sorted(grades.values(), reverse=True)[:k])
    if ideal == 0:
        return 0.0
    return _dcg([grades.get(m, 0) for m in retrieved[:k]]) / ideal


def first_relevant_rank(
    grades: Mapping[str, int], retrieved: Sequence[str], min_grade: int = RELEVANT
) -> int | None:
    for rank, mid in enumerate(retrieved, 1):
        if grades.get(mid, 0) >= min_grade:
            return rank
    return None


def mrr(grades: Mapping[str, int], retrieved: Sequence[str], min_grade: int = RELEVANT) -> float:
    rank = first_relevant_rank(grades, retrieved, min_grade)
    return 1.0 / rank if rank else 0.0


def recall_at_k(
    grades: Mapping[str, int], retrieved: Sequence[str], k: int, min_grade: int = RELEVANT
) -> float:
    relevant = {m for m, g in grades.items() if g >= min_grade}
    if not relevant:
        return 0.0
    return len(relevant & set(retrieved[:k])) / len(relevant)


def unjudged_at_k(grades: Mapping[str, int], retrieved: Sequence[str], k: int) -> int:
    return sum(1 for m in retrieved[:k] if m not in grades)


def answerable(grades: Mapping[str, int], min_grade: int = RELEVANT) -> bool:
    """True when at least one memory is relevant; otherwise rank metrics are moot."""
    return any(g >= min_grade for g in grades.values())
