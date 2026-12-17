"""Paired bootstrap confidence intervals for bench deltas.

Two retrievers answer the SAME questions, so their per-question scores are
paired: resampling questions (not scores) keeps each question's difficulty on
both sides of the delta. Without an interval a 0.03 MRR gap on a few hundred
questions is unreadable - this is what turns "flat" and "better" into claims.
"""

from __future__ import annotations

import random
from collections.abc import Sequence


def paired_bootstrap(
    a: Sequence[float], b: Sequence[float], *, n: int = 2000, seed: int = 0, alpha: float = 0.05
) -> tuple[float, float, float]:
    """(mean(a - b), lower, upper): a 1-alpha percentile interval over questions."""
    if len(a) != len(b):
        raise ValueError("paired scores must cover the same questions")
    if not a:
        return (0.0, 0.0, 0.0)
    diffs = [x - y for x, y in zip(a, b, strict=True)]
    m = len(diffs)
    delta = sum(diffs) / m
    rng = random.Random(seed)
    means = sorted(sum(diffs[rng.randrange(m)] for _ in range(m)) / m for _ in range(n))
    lo = means[int(alpha / 2 * n)]
    hi = means[min(n - 1, int((1 - alpha / 2) * n))]
    return (delta, lo, hi)
