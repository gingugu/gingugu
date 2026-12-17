"""The knob sweep: one variable at a time around production, with paired CIs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .ci import paired_bootstrap
from .knobs import DEFAULT, Knobs

BASE = "base"


def configs(grid: str = "knobs") -> dict[str, Knobs]:
    """``knobs``: one variable at a time. ``rrf``: RRF k x semantic weight.

    The ``rrf`` grid exists because the one-at-a-time sweep found k still
    improving at its smallest value (10) and never tried k with w_sem together.
    """
    if grid == "rrf":
        out = {BASE: DEFAULT}
        for k in (1, 3, 5, 10, 15, 20):
            for w in (0.5, 0.75, 1.0):
                out[f"rrf_k={k},w_sem={w}"] = Knobs(rrf_k=k, w_sem=w)
        return out
    out = {BASE: DEFAULT}
    for v in (10, 20, 30, 100):
        out[f"rrf_k={v}"] = Knobs(rrf_k=v)
    for v in (0.0, 0.25, 0.5, 0.75, 1.5):
        out[f"w_sem={v}"] = Knobs(w_sem=v)
    for v in (20, 60, 80):
        out[f"cohort={v}"] = Knobs(cohort=v)
    for v in (0, 10, 20):
        out[f"entrant_cap={v}"] = Knobs(entrant_cap=v)
    for v in (0.45, 0.5, 0.6, 0.65):
        out[f"floor={v}"] = Knobs(floor=v)
    return out


MAX_COHORT = 80


def summarize(
    scores: Mapping[str, Mapping[str, Sequence[float]]], metrics: Sequence[str], seed: int = 0
) -> dict[str, dict[str, dict[str, float]]]:
    """{config: {metric: {mean, delta, lo, hi}}}; deltas are config minus base, paired."""
    out: dict[str, dict[str, dict[str, float]]] = {}
    base = scores[BASE]
    for name, per in scores.items():
        out[name] = {}
        for m in metrics:
            vals = per[m]
            d, lo, hi = paired_bootstrap(vals, base[m], seed=seed)
            out[name][m] = {
                "mean": round(sum(vals) / len(vals), 4) if vals else 0.0,
                "delta": round(d, 4),
                "lo": round(lo, 4),
                "hi": round(hi, 4),
            }
    return out
