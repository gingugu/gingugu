"""The surface edit note's "before": the checkout as it stood just before this edit.

The symbol cache is the graph as last written, which can predate a pull, a branch
switch or another session's edits. Diffing it whole against a fresh rebuild
reports every change since then as this edit's, on whatever file is edited next.
An edit changes one file, so the tree just before it is the fresh graph with that
file's own rows - its definitions, outgoing calls, sinks, entries and table uses -
taken from the cache instead. Drift elsewhere is then on both sides and cancels.
"""

from __future__ import annotations

from collections import deque

from .symbols import Symbols


def reach_of(adj: dict, starts) -> set:
    """Every node reachable from ``starts``, the starts included."""
    seen, queue = set(starts), deque(starts)
    while queue:
        for nxt in adj.get(queue.popleft(), ()):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def as_before(cached: Symbols, after: Symbols, rel: str) -> Symbols:
    """``after`` with ``rel``'s rows as ``cached`` holds them."""
    defs = {p: qs for p, qs in after.defs.items() if p != rel}
    if rel in cached.defs:
        defs[rel] = cached.defs[rel]
    edges = {k: n for k, n in after.edges.items() if k[0] != rel}
    edges.update({k: n for k, n in cached.edges.items() if k[0] == rel})
    return Symbols(
        defs=defs,
        edges=edges,
        virtual={
            **{k: n for k, n in after.virtual.items() if k[0] != rel},
            **{k: n for k, n in cached.virtual.items() if k[0] == rel},
        },
        capped=[c for c in after.capped if c[0] != rel] + [c for c in cached.capped if c[0] == rel],
        sinks=[s for s in after.sinks if s[0] != rel] + [s for s in cached.sinks if s[0] == rel],
        entries=[e for e in after.entries if e.path != rel]
        + [e for e in cached.entries if e.path == rel],
        **_values_before(cached, after, rel),
    )


def _values_before(cached: Symbols, after: Symbols, rel: str) -> dict:
    """The value-use maps, ``rel``'s rows (by the file that uses the value) as cached."""
    refs = {k: n for k, n in after.refs.items() if k[0] != rel}
    refs.update({k: n for k, n in cached.refs.items() if k[0] == rel})
    mapped = {k: n for k, n in after.mapped.items() if k[0] != rel}
    mapped.update({k: n for k, n in cached.mapped.items() if k[0] == rel})
    flows: dict = {}
    for src, keep in ((after.flows, lambda r: r[0] != rel), (cached.flows, lambda r: r[0] == rel)):
        for param, rows in src.items():
            flows.setdefault(param, []).extend(r for r in rows if keep(r))
    pcalls: dict = {}
    for src, keep in (
        (after.pcalls, lambda n: n[0] != rel),
        (cached.pcalls, lambda n: n[0] == rel),
    ):
        for param, nodes in src.items():
            pcalls.setdefault(param, []).extend(n for n in nodes if keep(n))
    escapes = {n: at for n, at in after.escapes.items() if at[0] != rel}
    escapes.update({n: at for n, at in cached.escapes.items() if at[0] == rel})
    return {
        "refs": refs,
        "mapped": mapped,
        "flows": {p: r for p, r in flows.items() if r},
        "pcalls": {p: n for p, n in pcalls.items() if n},
        "escapes": escapes,
    }


def uses_before(cached: dict, after: dict, rel: str) -> dict:
    """The table uses (``table -> [(path, line)]``) with ``rel``'s as cached."""
    out: dict[str, list] = {}
    for uses, keep in ((after, lambda p: p != rel), (cached, lambda p: p == rel)):
        for table, locs in uses.items():
            out.setdefault(table, []).extend(loc for loc in locs if keep(loc[0]))
    return {t: locs for t, locs in out.items() if locs}
