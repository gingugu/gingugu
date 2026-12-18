"""The linker half of ``factory_records``, shared by the TS/JS and Go linkers.

Per file: ``promote`` before ``Collector.file`` (a factory with no entry of its own
becomes one, when it resolves), ``attach`` after ``Collector.close`` (a wrapper
around a handler found inside it becomes one more start node of that entry).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from ..surface_link import Collector
from ..symbols_model import Node
from . import factory_records as fr

Resolve = Callable[[list], Node | None]  # a call-shaped record -> (path, qual) or None


def promote(raw: dict, resolve: Resolve) -> tuple[dict, list[tuple[list, Node]]]:
    """``(raw with the promoted factories as entry records, [(factory, wrapper node)])``.
    A factory that does not resolve to a repo definition is dropped."""
    found = raw.get("factories", [])
    if not found:
        return raw, []
    entries = raw["entries"]
    promoted: list[list] = []
    wrappers: list[tuple[list, Node]] = []
    for f in found:
        node = resolve([f[0], f[2], f[3], f[4], f[5]])
        if node is None:
            continue
        if any(fr.same_site(e, f) for e in entries):
            wrappers.append((f, node))
        else:
            promoted.append(fr.as_entry(f))
    return ({**raw, "entries": entries + promoted} if promoted else raw), wrappers


def attach(col: Collector, start: int, wrappers: list[tuple[list, Node]]) -> None:
    """Add each wrapper to the entries (from ``start`` on) of its registration."""
    for f, node in wrappers:
        for i in range(start, len(col.entries)):
            e = col.entries[i]
            if (e.label, e.line, e.method, e.route) == (f[1], f[5], f[6], f[7]):
                if node not in e.nodes:
                    col.entries[i] = replace(e, nodes=(*e.nodes, node))
