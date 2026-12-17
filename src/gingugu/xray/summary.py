"""``code_xray summary=True``: any answer reduced to its scalars and its headline.

A full ``surface`` answer was 125 KB; the agent often needs only ``totals`` and
``text``. ``shrink`` keeps top-level scalars plus ``totals``, ``text``, ``caveat``,
``freshness`` and ``snapshot``, and drops every other list or object. A failure
comes back unchanged. The default answer is not touched.
"""

from __future__ import annotations

KEEP = ("totals", "text", "caveat", "freshness", "snapshot")


def shrink(answer: dict) -> dict:
    """``answer`` without its rows; ``summary: True`` marks an answer that was shrunk."""
    if not isinstance(answer, dict) or answer.get("ok") is not True:
        return answer
    out = {
        k: v
        for k, v in answer.items()
        if k in KEEP or v is None or isinstance(v, (str, int, float, bool))
    }
    return {**out, "summary": True}
