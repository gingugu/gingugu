"""X8c: compromise reach - what a compromised package can reach, file by file.

Pure: the package rows of ``dep_tool`` (with the lock index) and the symbol graph
in, an answer out. The symbol graph records no call INTO a package, so everything
is file-granular: the carriers (the package itself, plus every declared package
whose lockfile closure pulls it in), the files importing any of them, and the
entry points whose call-graph reach touches one of those files, nearest first,
with the shortest path. What sits inside those files (sinks, env reads, table
uses) is ``dep_reach_hand``.

Also ``exposed_entries`` for every row of the plain package list: one breadth-first
walk per entry, not per row.

**Graph position, not a bound.** Code a package runs at import has the whole
process's reach, so nothing here limits what a compromised package can do.
"""

from __future__ import annotations

import re
from collections import deque

from . import dep_scan, surface, surface_reach
from . import surface_route as sr
from .brief import _safe
from .dep_locks import Index
from .lang import is_test
from .symbols import Symbols, label
from .symbols_model import Entry, Node

ECOSYSTEMS = ("python", "npm", "go")
MAX_NAME = 214
MAX_LIST = 200  # per list in the answer; the totals are always whole
_NAME = re.compile(r"[A-Za-z0-9._@/-]+")
CAVEAT = (
    "Graph position, not a bound: code a package runs at import has the whole process's "
    "reach, whichever file imports it. Files are matched by import, so a package used "
    "only dynamically is missed, and a call path ends at the importing file because the "
    "symbol graph records no call into a package. Exposure is a lower bound for the same "
    "reason as the surface map. Test files are left out of exposure and in-hand. "
    "Names and line numbers only."
)


def parse(symbol: str) -> tuple[str | None, str]:
    """(ecosystem prefix or None, name). ValueError for a prefix that names no
    ecosystem or a name no registry allows."""
    eco, name = None, symbol
    if ":" in symbol:
        eco, name = symbol.split(":", 1)
        if eco not in ECOSYSTEMS:
            raise ValueError(f"unknown ecosystem prefix {eco[:20]!r}; use {', '.join(ECOSYSTEMS)}")
    ok = bool(name) and len(name) <= MAX_NAME and _NAME.fullmatch(name) is not None
    if not ok or any(seg in ("", ".", "..") for seg in name.split("/")):
        raise ValueError(f"{symbol[:60]!r} is not a package name")
    return eco, name


def _spell(eco: str, name: str) -> str:
    return dep_scan.normalize(name) if eco == "python" else name


def _matches(row: dict, eco: str, name: str) -> bool:
    return row["ecosystem"] == eco and name in (row["_key"][1], row["_lock"])


def resolve(eco: str | None, name: str, rows: list[dict], idx: Index) -> tuple[str, str, bool]:
    """(ecosystem, name, found); ValueError when a bare name lives in several ecosystems."""
    here = []
    for e in [eco] if eco else ECOSYSTEMS:
        n = _spell(e, name)
        if idx.versions(e, n) or any(_matches(r, e, n) for r in rows):
            here.append((e, n))
    if len(here) > 1:
        forms = ", ".join(f"{e}:{n}" for e, n in here)
        raise ValueError(f"{name[:60]!r} exists in more than one ecosystem; say which: {forms}")
    if here:
        return (*here[0], True)
    e = eco or "python"
    return e, _spell(e, name), False


def carriers(eco: str, name: str, rows: list[dict], idx: Index) -> list[tuple[dict, int]]:
    """(row, lock depth to the package): its own rows at 0, then every declared row
    whose lock closure holds it; by depth, then name."""
    out = []
    for r in rows:
        if r["ecosystem"] != eco:
            continue
        if _matches(r, eco, name):
            out.append((r, 0))
        elif r["declared_in"] and name in idx.closure(eco, r["_lock"]):
            out.append((r, idx.depth(eco, [r["_lock"]], name) or 1))
    return sorted(out, key=lambda c: (c[1], c[0]["name"]))


def entries(sym: Symbols) -> list[Entry]:
    """Every non-test entry point, in a fixed order."""
    keep = (e for e in sym.entries if not is_test(e.path))
    return sorted(keep, key=lambda e: (e.path, e.line, e.label, e.handler))


def exposed_entries(rows: list[dict], sym: Symbols, is_source) -> None:
    """Fill ``exposed_entries`` on every row: the entries touching its source importers."""
    adj = surface._adjacency(sym)
    touched = [
        {n[0] for n in surface_reach.reach_of(adj, e.nodes)} | {e.path} for e in entries(sym)
    ]
    for r in rows:
        files = {f for f in r["_files"] if is_source(f)}
        r["exposed_entries"] = sum(not t.isdisjoint(files) for t in touched)


def _first_hit(e: Entry, adj: dict, files: set[str]) -> dict | None:
    """Where ``e``'s reach first meets one of ``files``, hops as ``surface.reach``."""
    if e.path in files:
        return {"file": e.path, "hops": 0, "via": [label(e.handler)], "via_cut": False}
    start = int(e.inline)
    hops = {n: start for n in e.nodes}
    via: dict[Node, tuple[str, ...]] = {n: (n[1],) for n in e.nodes}
    queue = deque(e.nodes)
    while queue:
        node = queue.popleft()
        if node[0] in files:
            cut = hops[node] + 1 - start > len(via[node])
            names = [label(q) for q in via[node]]
            return {"file": node[0], "hops": hops[node], "via": names, "via_cut": cut}
        for nxt in adj.get(node, ()):
            if nxt not in hops:
                hops[nxt] = hops[node] + 1
                prefix = via[node]
                via[nxt] = prefix if len(prefix) >= surface.MAX_VIA else prefix + (nxt[1],)
                queue.append(nxt)
    return None


def exposed(sym: Symbols, files: set[str]) -> list[dict]:
    """The entries whose reach touches ``files``, nearest first."""
    adj, out = surface._adjacency(sym), []
    for e in entries(sym):
        hit = _first_hit(e, adj, files)
        if hit:
            out.append(
                {
                    "name": sr.label(e.kind, e.method, e.route, e.label),
                    "kind": e.kind,
                    "path": _safe(e.path),
                    "line": e.line,
                    "handler": label(e.handler),
                    **hit,
                    "file": _safe(hit["file"]),
                }
            )
    return sorted(out, key=lambda x: (x["hops"], x["path"], x["line"]))
