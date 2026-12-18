"""Queries over a linked symbol graph: who calls a definition, what encloses a line."""

from __future__ import annotations

from collections import deque

from .symbols_model import Symbols


def _row(path: str, qual: str, sites: int, by_iface: bool) -> dict:
    row = {"path": path, "symbol": qual, "sites": sites}
    return {**row, "by_interface": True} if by_iface else row


def callers(sym: Symbols, path: str, qual: str, *, limit: int | None = None, offset: int = 0):
    """Who calls ``qual`` in ``path``, directly and transitively; None if unknown.
    A scope that uses it as a value counts, as does a def that calls a parameter it
    is passed as.

    ``limit``/``offset`` page the lists; totals and ``reach_files`` are whole."""
    found = sym.defs.get(path, {}).get(qual)
    if found is None:
        return None
    rev: dict[tuple[str, str], dict[tuple[str, str], int]] = {}
    for (sp, sq, dp, dq), sites in sym.edges.items():
        rev.setdefault((dp, dq), {})[(sp, sq)] = sites
    # A def used as a value is "called" by the scope that uses it, and by whatever
    # calls the parameter it is bound to (context-free: any binding of that parameter).
    for (sp, sq, dp, dq), uses in sym.refs.items():
        rev.setdefault((dp, dq), {}).setdefault((sp, sq), uses)
    for param, bound in sym.flows.items():
        for *_, vp, vq in bound:
            for caller in sym.pcalls.get(param, ()):
                rev.setdefault((vp, vq), {}).setdefault(caller, 1)
    # A call on a repo interface reaches its implementers: a caller, labelled as such.
    virt: set[tuple[tuple[str, str], tuple[str, str]]] = set()
    for (sp, sq, dp, dq), sites in sym.virtual.items():
        if (sp, sq) not in rev.get((dp, dq), {}):
            rev.setdefault((dp, dq), {})[(sp, sq)] = sites
            virt.add(((dp, dq), (sp, sq)))
    seed = (path, qual)
    hops = {seed: 0}
    queue = deque([seed])
    while queue:
        node = queue.popleft()
        for src in rev.get(node, ()):
            if src not in hops:
                hops[src] = hops[node] + 1
                queue.append(src)
    direct = sorted(rev.get(seed, {}).items())
    reach = sorted((n for n in hops if n != seed), key=lambda n: (hops[n], n))
    end = None if limit is None else offset + limit
    return {
        "path": path,
        "symbol": qual,
        "kind": found[0],
        "line": found[1],
        "end": found[2],
        "direct": [
            _row(p, q, s, ((path, qual), (p, q)) in virt) for (p, q), s in direct[offset:end]
        ],
        "direct_total": len(direct),
        "reach": [{"path": p, "symbol": q, "hops": hops[(p, q)]} for p, q in reach[offset:end]],
        "reach_total": len(reach),
        "reach_files": sorted({p for p, _ in reach}),
    }


def enclosing(sym: Symbols, path: str, start: int, end: int) -> list[str]:
    """The innermost definitions in ``path`` that lines ``start``-``end`` touch."""
    defs = sym.defs.get(path, {})
    hit = sorted(q for q, (_, line, last) in defs.items() if line <= end and last >= start)
    # "." sorts below every identifier character, so a definition's descendants
    # follow it directly: one look at the next name, not a scan of all of them.
    inner = [
        q for i, q in enumerate(hit) if i + 1 == len(hit) or not hit[i + 1].startswith(q + ".")
    ]
    return sorted(inner, key=lambda q: (defs[q][1], q))


def label(qual: str, cap: int = 120) -> str:
    """A qualified name as the agent reads it: identifiers only, but of any length."""
    return qual if len(qual) <= cap else qual[: cap - 3] + "..."
