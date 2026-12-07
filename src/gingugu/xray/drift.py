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

import json
from collections.abc import Callable
from pathlib import Path

from . import drift_diff, extract, parse_cache
from .drift_diff import NOT_LOAD_TIME as NOT_LOAD_TIME
from .extract import Extraction

TOP_K: int = 10
MAX_REF_CHARS: int = 200
GIT_TIMEOUT_S: float = 10
UNION_MAX_BYTES: int = parse_cache.MAX_BYTES
_PER_ADAPTER = 32  # the braces and key around one adapter's slots


def _cost(slot: str, raw: object) -> int:
    return len(slot) + len(json.dumps(raw)) + 6


def union(cap: int) -> Callable[[parse_cache.Raws, parse_cache.Raws], parse_cache.Raws]:
    """A cache merge for ``extract``: keep what was there and what was just used,
    least recently used first out until the file fits ``cap`` bytes.

    Recency is order: slots untouched by this build come first (oldest at the
    front), then the ones it used. Dicts keep insertion order through the JSON
    file, so the order survives a reload. A build that only hits the cache
    rewrites nothing, so a pure hit does not refresh recency."""

    def merge(before: parse_cache.Raws, used: parse_cache.Raws) -> parse_cache.Raws:
        order: list[tuple[str, str, object]] = []
        for name in sorted({*before, *used}):
            mine = used.get(name, {})
            order += [(name, s, r) for s, r in before.get(name, {}).items() if s not in mine]
        for name in sorted(used):
            order += [(name, s, r) for s, r in used[name].items()]
        head = {"header": parse_cache.header(extract.EXTRACTOR_VERSION), "raws": {}}
        fixed = len(json.dumps(head)) + _PER_ADAPTER * len({*before, *used})
        total = sum(_cost(s, r) for _, s, r in order)
        drop = 0
        while total + fixed > cap and drop < len(order):
            total -= _cost(order[drop][1], order[drop][2])
            drop += 1
        out: parse_cache.Raws = {}
        for name, slot, raw in order[drop:]:
            out.setdefault(name, {})[slot] = raw
        return out

    return merge


def snapshot(root: Path, ref: str | None, cache: Path | None) -> Extraction:
    """The graph at ``ref`` (``None``: the working tree), parsing through the
    union cache file ``cache`` when given."""
    if cache is None:
        return extract.extract(root, ref=ref)
    return extract.extract(root, parse_cache=cache, ref=ref, retain=union(UNION_MAX_BYTES))


def diff(old: Extraction, new: Extraction, top_k: int = TOP_K) -> dict:
    """``{"cycles": {"new", "broken", "grown"}, "top": {"entered", "left", "k"},
    "cross_area": [{"from", "to"}], "edges": {"added", "removed"},
    "files": {"added", "removed"}, "fan_in": [{"path", "before", "after"}]}``."""
    return drift_diff.diff(old, new, top_k)
