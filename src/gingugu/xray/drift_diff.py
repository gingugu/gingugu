"""X4 drift: the pure math behind ``drift.diff`` - two graphs in, one answer out.

No git, no disk, no model. Every list is sorted, so the same two graphs always
give the same answer.
"""

from __future__ import annotations

from collections import defaultdict

from . import rank
from .extract import Edge, Extraction

# Edge kinds that do not run at import time: never part of a load-time cycle.
NOT_LOAD_TIME: tuple[str, ...] = ("lazy", "type_checking")
_DECIMALS = 12  # PageRank ties are broken by path; float dust must not break them


def _real(g: Extraction) -> list[Edge]:
    """The imports a person wrote. An implicit edge (a submodule to the parent
    package initializer that runs for it) is in every package: counting it would
    make each package a cycle and double every edge delta."""
    return [e for e in g.edges if not e.implicit]


def _sccs(nodes: list[str], succ: dict[str, list[str]]) -> list[list[str]]:
    """Strongly connected components of two or more nodes (iterative Tarjan)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on: set[str] = set()
    found: list[list[str]] = []
    counter = 0
    for root in nodes:
        if root in index:
            continue
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on.add(root)
        work = [(root, iter(succ.get(root, ())))]
        while work:
            node, it = work[-1]
            advanced = False
            for nxt in it:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter
                    counter += 1
                    stack.append(nxt)
                    on.add(nxt)
                    work.append((nxt, iter(succ.get(nxt, ()))))
                    advanced = True
                    break
                if nxt in on:
                    low[node] = min(low[node], index[nxt])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                comp = []
                while True:
                    member = stack.pop()
                    on.discard(member)
                    comp.append(member)
                    if member == node:
                        break
                if len(comp) > 1:
                    found.append(sorted(comp))
    return sorted(found)


def load_time_cycles(g: Extraction) -> list[list[str]]:
    """Cycles over module-level imports only: lazy and TYPE_CHECKING edges are out."""
    succ: dict[str, list[str]] = defaultdict(list)
    for e in _real(g):
        if e.kind not in NOT_LOAD_TIME:
            succ[e.src].append(e.dst)
    return _sccs(sorted(f.path for f in g.files), succ)


def cycle_drift(old: Extraction, new: Extraction) -> dict:
    """New, broken and grown cycles. An old cycle that a bigger one contains is
    grown, never new; one that shares no file with any new cycle is broken."""
    before, after = load_time_cycles(old), load_time_cycles(new)
    out: dict[str, list] = {"new": [], "broken": [], "grown": []}
    for cyc in after:
        mine = set(cyc)
        touched = [b for b in before if mine & set(b)]
        if not touched:
            out["new"].append(cyc)
        else:
            biggest = max(touched, key=lambda b: (len(b), b))
            if len(cyc) > len(biggest) and set(biggest) <= mine:
                out["grown"].append({"before": biggest, "after": cyc})
    for cyc in before:
        if not any(set(cyc) & set(a) for a in after):
            out["broken"].append(cyc)
    out["grown"].sort(key=lambda r: (r["before"], r["after"]))
    return out


def _top(g: Extraction, k: int) -> list[str]:
    links = [rank.Link(e.src, e.dst, e.certain, e.implicit) for e in g.edges]
    paths = sorted(f.path for f in g.files)
    ranks = rank.pagerank(paths, links)
    return sorted(paths, key=lambda p: (-round(ranks[p], _DECIMALS), p))[: max(0, k)]


def area(path: str) -> str:
    """The directory at depth two (``pkg/x`` for ``pkg/x/sub/a.py``)."""
    return "/".join(path.split("/")[:-1][:2])


def _area_pairs(g: Extraction) -> set[tuple[str, str]]:
    pairs = {(area(e.src), area(e.dst)) for e in _real(g)}
    return {(a, b) for a, b in pairs if a and b and a != b}


def _fan_in(g: Extraction) -> dict[str, int]:
    importers: dict[str, set[str]] = defaultdict(set)
    for e in _real(g):
        importers[e.dst].add(e.src)
    return {p: len(s) for p, s in importers.items()}


def diff(old: Extraction, new: Extraction, top_k: int) -> dict:
    """See ``drift.diff``."""
    was, now = {f.path for f in old.files}, {f.path for f in new.files}
    old_edges = {(e.src, e.dst): e for e in _real(old)}
    new_edges = {(e.src, e.dst): e for e in _real(new)}

    def rows(keys, source) -> list[dict]:
        return [{"src": s, "dst": d, "kind": source[(s, d)].kind} for s, d in sorted(keys)]

    before_top, after_top = _top(old, top_k), _top(new, top_k)
    fan_old, fan_new = _fan_in(old), _fan_in(new)
    grown = [
        {"path": p, "before": fan_old.get(p, 0), "after": fan_new.get(p, 0)}
        for p in sorted(was & now)
        if fan_new.get(p, 0) > fan_old.get(p, 0)
    ]
    grown.sort(key=lambda r: (-(r["after"] - r["before"]), r["path"]))
    return {
        "cycles": cycle_drift(old, new),
        "top": {
            "entered": [p for p in after_top if p not in before_top],
            "left": [p for p in before_top if p not in after_top],
            "k": top_k,
        },
        "cross_area": [
            {"from": a, "to": b} for a, b in sorted(_area_pairs(new) - _area_pairs(old))
        ],
        "edges": {
            "added": rows(new_edges.keys() - old_edges.keys(), new_edges),
            "removed": rows(old_edges.keys() - new_edges.keys(), old_edges),
        },
        "files": {"added": sorted(now - was), "removed": sorted(was - now)},
        "fan_in": grown,
    }
