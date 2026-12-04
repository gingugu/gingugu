"""X4 drift: what a change did to the architecture, from two snapshot graphs.

A past commit is read straight from git objects (``scan.read_tree``) and fed to
the unchanged extraction pipeline (``extract.extract(path, ref=...)``); nothing
is checked out, and nothing is sent to the brain. ``diff`` is pure math over
two graphs - load-time cycles, top-k by PageRank, first edges between areas,
and edge/file/fan-in deltas - never a model's judgment.

Past parses live in their own **union** cache file: the hook's parse cache
prunes to today's sources on every save, so history kept there would be evicted
by the next hook build. The union file is capped at ``UNION_MAX_BYTES`` by
evicting the least recently used slots.

Design: .ai/plans/status.md board row 7 (X4 drift), approved 2026-12-03.
"""

from __future__ import annotations

from pathlib import Path

from . import parse_cache
from .extract import Extraction

TOP_K: int = 10
MAX_REF_CHARS: int = 200
GIT_TIMEOUT_S: float = 10
UNION_MAX_BYTES: int = parse_cache.MAX_BYTES
# Edge kinds that do not run at import time: never part of a load-time cycle.
NOT_LOAD_TIME: tuple[str, ...] = ("lazy", "type_checking")


def snapshot(root: Path, ref: str | None, cache: Path | None) -> Extraction:
    """The graph at ``ref`` (``None``: the working tree), parsing through the
    union cache file ``cache`` when given."""
    raise NotImplementedError("X4 drift: snapshot")


def diff(old: Extraction, new: Extraction, top_k: int = TOP_K) -> dict:
    """``{"cycles": {"new", "broken", "grown"}, "top": {"entered", "left", "k"},
    "cross_area": [{"from", "to"}], "edges": {"added", "removed"},
    "files": {"added", "removed"}, "fan_in": [{"path", "before", "after"}]}``."""
    raise NotImplementedError("X4 drift: diff")
