"""The symbol graph's shape and its cache form: definitions, call edges, and (X7d)
the attack-surface records the linkers keep beside them.

``sinks`` and ``entries`` are what ``surface_link`` collects while a linker runs:
a call that reaches a catalogued external sink (or runs a built query), and an
entry point with the nodes its handler starts from. Every name in them is
rendered into the agent's context, so ``from_json`` takes only names the
catalogue wrote, identifier chains and the brain's own path rule.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .symbols_check import (
    _count,
    _is_def,
    _is_edge,
    _is_entry,
    _is_sink,
    _qual,
    _use_ok,
)
from .validate import is_valid_path

Def = tuple[str, int, int]  # (kind, line, end)
Key = tuple[str, str, str, str]  # (src path, src symbol, dst path, dst symbol)
Node = tuple[str, str]  # (path, qual)
Sink = tuple[str, str, str, int]  # (path, caller qual, catalogue name, line)
Param = tuple[str, str, str]  # (fn path, fn qual, parameter name)
SqlConst = tuple[str, int, int, str, str, int]  # (const path, start, end, user path, scope, line)
Capped = tuple[str, str, str, int]  # (path, caller qual, method, implementers)
Flow = tuple[str, str, int, str, str]  # (site path, site qual, site line, value path, value qual)


@dataclass(frozen=True)
class Entry:
    path: str
    label: str  # the decorator or registrar, as written
    kind: str  # surface_catalog.KINDS
    line: int
    handler: str  # the handler's qual; an inline callback's: the scope it sits in
    nodes: tuple[Node, ...]  # where its reach starts; empty when unresolved
    direct: tuple[tuple[str, int], ...] = ()  # sinks an inline callback calls itself
    inline: bool = False
    method: str = ""  # surface_route: "" or "GET", "GET|POST"...
    route: str = ""  # the route, tool name or command it answers to; "" unknown


@dataclass
class Symbols:
    defs: dict[str, dict[str, Def]] = field(default_factory=dict)
    edges: dict[Key, int] = field(default_factory=dict)  # -> call sites
    resolved: int = 0
    external: int = 0
    unresolved: int = 0
    sinks: list[Sink] = field(default_factory=list)
    entries: list[Entry] = field(default_factory=list)
    # Value use (see ``symbols_flow``): `edges` stay calls only.
    refs: dict[Key, int] = field(default_factory=dict)  # scope -> the def used as a value
    flows: dict[Param, list[Flow]] = field(default_factory=dict)  # a def bound to a parameter
    pcalls: dict[Param, list[Node]] = field(default_factory=dict)  # who calls that parameter
    escapes: dict[Node, tuple[str, int]] = field(default_factory=dict)  # class -> external site
    sqlc: list[SqlConst] = field(default_factory=list)  # who names a module's SQL constant
    # The part of ``refs`` that is no path for reach (a template func map: the library calls an
    # entry only when a template names it). Still a use for ``unused``; ``surface_flow`` drops it.
    mapped: dict[Key, int] = field(default_factory=dict)
    # Interface dispatch (see ``symbols_virtual``): calls on a repo interface, kept apart from
    # ``edges`` (which are calls the source names) and labelled "by interface" on every path.
    virtual: dict[Key, int] = field(default_factory=dict)  # caller -> an implementer's method
    capped: list[Capped] = field(default_factory=list)  # calls with more implementers than the cap
    failed: tuple[str, ...] = ()  # languages whose linking raised: their call graph is missing


def link_failed(sym: Symbols, out: dict) -> dict:
    """``out`` marked incomplete, with the languages that failed to link, if any.

    A clean graph leaves ``out`` untouched (no ``link_failed`` key); a failed one adds the
    key, sets ``complete`` False and prefixes ``text`` with a warning, so a missing call
    graph is never read as an empty answer.
    """
    if not sym.failed:
        return out
    langs = ", ".join(sym.failed)
    warn = (
        f"WARNING: the {langs} call graph failed to link; its callers, reach and "
        "unused rows are missing (see the server log)"
    )
    marked = {**out, "link_failed": list(sym.failed), "complete": False}
    if "text" in marked:
        marked["text"] = f"{warn}\n{marked['text']}"
    return marked


def to_json(sym: Symbols) -> dict:
    return {
        "defs": {p: {q: list(d) for q, d in qs.items()} for p, qs in sym.defs.items()},
        "edges": [[*k, n] for k, n in sym.edges.items()],
        "resolved": sym.resolved,
        "external": sym.external,
        "unresolved": sym.unresolved,
        "sinks": [list(s) for s in sym.sinks],
        "entries": [
            [e.path, e.label, e.kind, e.line, e.handler, [list(n) for n in e.nodes]]
            + [[list(d) for d in e.direct], e.inline, e.method, e.route]
            for e in sym.entries
        ],
        "refs": [[*k, n] for k, n in sym.refs.items()],
        "flows": [[*p, *f] for p, fs in sym.flows.items() for f in fs],
        "pcalls": [[*p, *n] for p, ns in sym.pcalls.items() for n in ns],
        "escapes": [[*n, *at] for n, at in sym.escapes.items()],
        "sqlc": [list(r) for r in sym.sqlc],
        "mapped": [[*k, n] for k, n in sym.mapped.items()],
        "virtual": [[*k, n] for k, n in sym.virtual.items()],
        "capped": [list(c) for c in sym.capped],
        "failed": list(sym.failed),
    }


def _entry(e: list) -> Entry:
    nodes = tuple((n[0], n[1]) for n in e[5])
    direct = tuple((d[0], d[1]) for d in e[6])
    return Entry(e[0], e[1], e[2], e[3], e[4], nodes, direct, e[7], e[8], e[9])


def from_json(data: object) -> Symbols | None:
    """The cache form back, or None for any shape ``to_json`` never writes (untrusted)."""
    keys = {"defs", "edges", "resolved", "external", "unresolved", "sinks", "entries"}
    use = {
        "refs",
        "flows",
        "pcalls",
        "escapes",
        "sqlc",
        "virtual",
        "capped",
        "failed",
        "mapped",
    }  # older graphs lack these
    if not isinstance(data, dict) or not keys <= set(data) <= keys | use:
        return None
    data = {**{k: [] for k in use}, **data}
    defs, edges, sinks, entries = data["defs"], data["edges"], data["sinks"], data["entries"]
    if not all(isinstance(v, list) for v in (edges, sinks, entries)) or not isinstance(defs, dict):
        return None
    if not all(_count(data[k]) for k in ("resolved", "external", "unresolved")):
        return None
    for path, qs in defs.items():
        if not is_valid_path(path):  # rendered to the agent: the brain's own path rule
            return None
        if not isinstance(qs, dict) or not all(_qual(q) and _is_def(d) for q, d in qs.items()):
            return None
    if not (all(map(_is_edge, edges)) and all(map(_is_sink, sinks))):
        return None
    if not all(map(_is_entry, entries)):
        return None
    if not _use_ok(data):
        return None
    failed = data["failed"]
    if not (isinstance(failed, list) and all(isinstance(f, str) and f.isalnum() for f in failed)):
        return None
    return Symbols(
        defs={p: {q: (d[0], d[1], d[2]) for q, d in qs.items()} for p, qs in defs.items()},
        edges={(e[0], e[1], e[2], e[3]): e[4] for e in edges},
        resolved=data["resolved"],
        external=data["external"],
        unresolved=data["unresolved"],
        sinks=[(s[0], s[1], s[2], s[3]) for s in sinks],
        entries=[_entry(e) for e in entries],
        refs={(e[0], e[1], e[2], e[3]): e[4] for e in data["refs"]},
        flows=_group(data["flows"], lambda f: (f[3], f[4], f[5], f[6], f[7])),
        pcalls=_group(data["pcalls"], lambda p: (p[3], p[4])),
        escapes={(e[0], e[1]): (e[2], e[3]) for e in data["escapes"]},
        sqlc=[(r[0], r[1], r[2], r[3], r[4], r[5]) for r in data["sqlc"]],
        virtual={(e[0], e[1], e[2], e[3]): e[4] for e in data["virtual"]},
        capped=[(c[0], c[1], c[2], c[3]) for c in data["capped"]],
        mapped={(e[0], e[1], e[2], e[3]): e[4] for e in data["mapped"]},
        failed=tuple(failed),
    )


def _group(rows: list, tail) -> dict:
    out: dict = {}
    for r in rows:
        out.setdefault((r[0], r[1], r[2]), []).append(tail(r))
    return out
