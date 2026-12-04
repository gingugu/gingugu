"""``code_xray`` action ``drift`` and ``gingugu xray drift``: X4 drift for a range.

``A..B`` compares ``merge-base(A, B)`` with ``B``; a single ref compares that
ref with the working tree. Answered where the checkout is, like ``brief``: the
brain is never asked, and the answer holds no client path.
"""

from __future__ import annotations

ACTIONS = ("drift",)
MAX_LIMIT = 100
MAX_CHARS = 8800
CAVEAT = (
    "Import-based: a cycle is load-time imports only (not lazy or TYPE_CHECKING); "
    "a rename shows as a removed file plus an added one."
)


def answer(path: str | None, rev_range: str | None, limit: int = 20) -> dict:
    """Drift over ``rev_range``. Raises ``ValueError`` for a missing or unsafe
    range and ``XrayError`` for an unknown ref."""
    raise NotImplementedError("X4 drift: answer")


def render(data: dict, name: str) -> str:
    """The text form, headed ``GINGUGU X-RAY DRIFT:``; every name quoted."""
    raise NotImplementedError("X4 drift: render")
