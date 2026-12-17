"""Per-question scoring and per-track aggregation for bench v2.

Rank metrics are averaged over ANSWERABLE questions only: a question with no
relevant memory anywhere (chit-chat, a topic the brain never covered) scores 0
for every retriever and would just dilute the signal. How many questions were
answerable is reported alongside, so the exclusion is visible.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .metrics import answerable, mrr, ndcg_at_k, recall_at_k, unjudged_at_k
from .schema import Question

Row = tuple[Question, Mapping[str, int], Sequence[str]]


def score_question(
    grades: Mapping[str, int], retrieved: Sequence[str], ks: tuple[int, ...] = (1, 5, 10)
) -> dict[str, float]:
    out = {"mrr": mrr(grades, retrieved), "ndcg@10": ndcg_at_k(grades, retrieved, 10)}
    for k in ks:
        out[f"recall@{k}"] = recall_at_k(grades, retrieved, k)
    out["unjudged@10"] = float(unjudged_at_k(grades, retrieved, 10))
    return out


def _block(rows: list[Row]) -> dict[str, float]:
    good = [score_question(g, r) for _, g, r in rows if answerable(g)]
    block: dict[str, float] = {
        "questions": len(rows),
        "answerable": len(good),
        "answerable_rate": len(good) / len(rows) if rows else 0.0,
    }
    if good:
        for key in good[0]:
            block[key] = sum(s[key] for s in good) / len(good)
    else:
        for key in score_question({}, []):
            block[key] = 0.0
    return block


def aggregate(rows: list[Row]) -> dict[str, dict[str, float]]:
    """Return {"all": block, "<track>": block, ...} for the tracks present."""
    out = {"all": _block(rows)}
    for track in sorted({q.track for q, _, _ in rows}):
        out[track] = _block([r for r in rows if r[0].track == track])
    return out
