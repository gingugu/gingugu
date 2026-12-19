"""Reach through value use: the walk behind ``surface.reach``.

``Symbols.edges`` are calls. This adds what ``symbols_flow`` links as values:

- ``refs``: a scope uses a def as a value (a callback, a returned closure, a class
  handed to a library, which carries its methods out with it);
- ``flows`` + ``pcalls``: a def bound to a parameter at a call site, and the defs
  that call that parameter.

The walk state is ``(node, ctx)``, one level of context, and only where it can
matter (a def that calls a parameter, or one enclosing such a def); everywhere else
``ctx`` is ``None``, so the states stay near one per node:

- a call edge ``n -> F``: ``ctx`` is the caller ``("c", n)``;
- an entry that is a factory call seeds ``("s", path, line)``, the call site;
- a value edge to a def nested in the current one keeps ``ctx`` (the closure a
  factory returns still knows what the factory was given); any other value edge
  starts fresh (``None``);
- a def that calls parameter ``p`` reaches the values bound to ``p`` where ``ctx``
  says it was entered from; with no ``ctx``, every value any site binds (the union).

A path through a value edge is ``by_value``: it can run, not that it must. ``virtual``
edges (a call on a repo interface, linked to each implementer) are followed like calls and
mark the path ``by_interface``: one of the implementers runs, not necessarily this one.
"""

from __future__ import annotations

from collections import deque

from . import symbols_stored
from .symbols_model import Entry, Node, Symbols

Ctx = tuple | None
MAX_SPAN = 40  # lines a registration may span when no later entry bounds it


class Graph(dict):
    """The call adjacency (a plain ``dict`` for the walks that read only calls), plus
    the value-use maps ``surface.reach`` follows."""

    refs: dict[Node, list[Node]]
    virt: dict[Node, list[Node]]  # a call on an interface -> each implementer's method
    flows: dict[tuple, list[tuple]]
    binds: dict[Node, list[tuple]]
    flow_at: dict[Node, set[tuple[str, int]]]
    relevant: set[Node]
    classes: set[Node]  # TS/JS classes: named as a value, one runs none of its own code
    span: dict[tuple[str, int], int]  # (path, entry line) -> line the registration ends before
    union: frozenset = frozenset()  # (caller, param key): called through self, no call context


_TS_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")


def _registered(sym: Symbols) -> dict:
    """``sym.refs`` less the handler each route registration hands to its framework:
    the framework calls it as its own entry, so the scope that registers it gains no
    edge to it (a plain callback to a library still does), and less ``sym.mapped``."""
    from .symbols import MODULE, enclosing

    refs = dict(sym.refs)
    for key, n in sym.mapped.items():  # a template func map: used, but no path for reach
        if key in refs:
            refs[key] -= n
            if refs[key] <= 0:
                del refs[key]
    for e in sym.entries:
        if e.inline or not e.nodes:
            continue
        quals = enclosing(sym, e.path, e.line, e.line)
        scope = quals[-1] if quals else MODULE
        for n in e.nodes:
            key = (e.path, scope, n[0], n[1])
            if key in refs and refs[key] <= 1:
                del refs[key]
            elif key in refs:
                refs[key] -= 1
    return refs


def _spans(sym: Symbols) -> dict[tuple[str, int], int]:
    lines: dict[str, list[int]] = {}
    for e in sym.entries:
        lines.setdefault(e.path, []).append(e.line)
    out = {}
    for path, ls in lines.items():
        ls = sorted(set(ls))
        for i, ln in enumerate(ls):
            out[(path, ln)] = ls[i + 1] if i + 1 < len(ls) else ln + MAX_SPAN
    return out


def build(sym: Symbols) -> Graph:
    g = Graph()
    for sp, sq, dp, dq in sorted(sym.edges):
        g.setdefault((sp, sq), []).append((dp, dq))
    g.refs, g.virt = {}, {}
    for sp, sq, dp, dq in sorted(sym.virtual):
        g.virt.setdefault((sp, sq), []).append((dp, dq))
    g.span = _spans(sym)
    g.classes = {
        (p, q)
        for p, d in sym.defs.items()
        if p.endswith(_TS_EXT)
        for q, row in d.items()
        if row[0] == "class"
    }
    for sp, sq, dp, dq in sorted(_registered(sym)):
        g.refs.setdefault((sp, sq), []).append((dp, dq))
    _entry_methods(g)
    g.flows = {k: v for k, v in sym.flows.items() if v}
    g.flow_at = {}
    for (fp, fq, _), rows in g.flows.items():
        g.flow_at.setdefault((fp, fq), set()).update((r[0], r[2]) for r in rows)
    g.binds, g.relevant, union = {}, set(), set()
    for key, callers in sym.pcalls.items():
        if key not in g.flows:
            continue
        for caller in callers:
            g.binds.setdefault(caller, []).append(key)
            if symbols_stored.union_call(caller[1], key[1]) and caller[0] == key[0]:
                union.add((caller, key))
            path, qual = caller
            parts = qual.split(".")
            g.relevant.update((path, ".".join(parts[: i + 1])) for i in range(len(parts)))
    g.union = frozenset(union)
    return g


def _entry_methods(g: Graph) -> None:
    """A class that carries its methods out (``ThreadingHTTPServer(addr, Handler)``)
    is read at its entry points: a method a sibling method calls is reached through
    that sibling (``do_GET > _serve_api``), not as if the library called it directly.
    A method no entry point of the class leads to keeps its own edge."""
    for src, outs in g.refs.items():
        own = [d for d in outs if d[0] == src[0] and d[1].startswith(src[1] + ".")]
        if not own:
            continue
        called: dict[Node, set[Node]] = {}  # method -> the siblings that call it
        for m in own:
            for dst in g.get(m, ()):
                if dst in own and dst != m:
                    called.setdefault(dst, set()).add(m)
        roots = [m for m in own if m not in called]
        seen, queue = set(roots), deque(roots)
        while queue:
            for dst in g.get(queue.popleft(), ()):
                if dst in called and dst not in seen:
                    seen.add(dst)
                    queue.append(dst)
        drop = {m for m in own if m in called and m in seen}
        if drop:
            g.refs[src] = [d for d in outs if d not in drop]


def _nested(inner: Node, outer: Node) -> bool:
    return inner[0] == outer[0] and inner[1].startswith(outer[1] + ".")


def _bound(rows: list[tuple], ctx: Ctx, owner: str = "") -> list[Node]:
    """The values ``rows`` bind that ``ctx`` allows: all of them with none. A caller that
    supplies nothing gets the parameter's default (a lambda, see ``symbols_stored``)."""
    if ctx is None:
        keep = rows
    elif ctx[0] == "s":
        keep = [r for r in rows if (r[0], r[2]) == (ctx[1], ctx[2])]
    else:
        keep = [r for r in rows if (r[0], r[1]) == (ctx[1], ctx[2])]
    if ctx is not None and not keep:
        keep = [r for r in rows if symbols_stored.is_default(r, owner)]
    return [(r[3], r[4]) for r in keep]


def from_node(node: Node) -> Entry:
    """A stand-in entry that starts at ``node``, for the reach below a definition."""
    return Entry(node[0], "", "", 0, node[1], (node,))


def reached(entry, g: Graph, max_via: int = 6) -> dict:
    """The nodes ``entry`` reaches, as ``walk`` (the one walk every consumer uses)."""
    return walk(entry, g, max_via)


def _seeds(entry, n: Node, g: Graph) -> list[Ctx]:
    """The call sites inside the entry's registration that call ``n`` as a factory."""
    if n not in g.relevant:
        return [None]
    end = g.span.get((entry.path, entry.line), entry.line + 1)
    sites = sorted(
        ln for path, ln in g.flow_at.get(n, ()) if path == entry.path and entry.line <= ln < end
    )
    return [("s", entry.path, ln) for ln in sites] or [None]


def _succ(g: Graph, node: Node) -> tuple:
    """``node``'s outgoing steps as ``(next, kind, ctx)``, in the order ``walk`` takes
    them, built once per node for the whole graph (every entry walks the same nodes).
    ``kind``: 0 a call, 1 an interface call, 2 a value use (``ctx`` is then whether a
    nested closure keeps the caller's ctx); else ``ctx`` is the one a call passes on."""
    cache = g.__dict__.setdefault("_succ", {})
    out = cache.get(node)
    if out is None:
        here = ("c", *node)
        calls = g.get(node, ())
        seen = set(calls)
        steps = [(n, 0, here if n in g.relevant else None) for n in calls]
        steps += [
            (n, 1, here if n in g.relevant else None) for n in g.virt.get(node, ()) if n not in seen
        ]
        steps += [
            (n, 2, _nested(n, node) and n in g.relevant)
            for n in g.refs.get(node, ())
            if n not in seen
        ]
        cache[node] = out = tuple(steps)
    return out


def can_reach(g: Graph, targets: set[Node]) -> set[Node]:
    """Every node with some route to one of ``targets``, over every edge ``walk`` can
    take whatever the ctx: a node outside it can lead ``walk`` to none of them."""
    back: dict[Node, list[Node]] = {}
    for edges in (g, g.virt, g.refs):
        for node, outs in edges.items():
            for d in outs:
                back.setdefault(d, []).append(node)
    for node, keys in g.binds.items():
        for key in keys:
            for r in g.flows[key]:
                back.setdefault((r[3], r[4]), []).append(node)
    found, queue = set(targets), deque(targets)
    while queue:
        for src in back.get(queue.popleft(), ()):
            if src not in found:
                found.add(src)
                queue.append(src)
    return found


def walk(
    entry, g: Graph, max_via: int, useful: set[Node] | None = None
) -> dict[Node, tuple[int, tuple[str, ...], bool, bool]]:
    """node -> (hops, via, by_value, by_interface) of the nearest way ``entry`` reaches it.
    With ``useful`` (``can_reach``), a node outside it is not entered: it is not in the
    result, and nothing below it is either - the caller wants only nodes inside it."""
    start = int(entry.inline)
    first: dict[Node, tuple[int, tuple[str, ...], bool, bool]] = {}
    seen: set[tuple] = set()
    queue: deque = deque()
    for n in entry.nodes:
        for ctx in _seeds(entry, n, g):
            if (n, ctx) not in seen:
                seen.add((n, ctx))
                queue.append((n, ctx, start, (n[1],), False, False, False))

    while queue:
        node, ctx, hops, via, byv, byi, leaf = queue.popleft()
        first.setdefault(node, (hops, via, byv, byi))
        hops += 1
        for nxt, kind, c in () if leaf else _succ(g, node):
            if useful is not None and nxt not in useful:
                continue
            if kind == 2:
                c = ctx if c else None
            if (nxt, c) in seen:
                continue
            seen.add((nxt, c))
            ext = via if len(via) >= max_via else via + (nxt[1],)
            queue.append(
                (
                    nxt,
                    c,
                    hops,
                    ext,
                    byv or kind == 2,
                    byi or kind == 1,
                    kind == 2 and nxt in g.classes,
                )
            )
        for key in g.binds.get(node, ()):
            for val in _bound(g.flows[key], None if (node, key) in g.union else ctx, key[1]):
                if (useful is None or val in useful) and (val, None) not in seen:
                    seen.add((val, None))
                    ext = via if len(via) >= max_via else via + (val[1],)
                    queue.append((val, None, hops, ext, True, byi, False))
    return first
