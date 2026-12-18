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
    span: dict[tuple[str, int], int]  # (path, entry line) -> line the registration ends before


def _registered(sym: Symbols) -> dict:
    """``sym.refs`` less the handler each route registration hands to its framework:
    the framework calls it as its own entry, so the scope that registers it gains no
    edge to it (a plain callback to a library still does)."""
    from .symbols import MODULE, enclosing

    refs = dict(sym.refs)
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
    for sp, sq, dp, dq in sorted(_registered(sym)):
        g.refs.setdefault((sp, sq), []).append((dp, dq))
    _entry_methods(g)
    g.flows = {k: v for k, v in sym.flows.items() if v}
    g.flow_at = {}
    for (fp, fq, _), rows in g.flows.items():
        g.flow_at.setdefault((fp, fq), set()).update((r[0], r[2]) for r in rows)
    g.binds, g.relevant = {}, set()
    for key, callers in sym.pcalls.items():
        if key not in g.flows:
            continue
        for caller in callers:
            g.binds.setdefault(caller, []).append(key)
            path, qual = caller
            parts = qual.split(".")
            g.relevant.update((path, ".".join(parts[: i + 1])) for i in range(len(parts)))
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


def _bound(rows: list[tuple], ctx: Ctx) -> list[Node]:
    """The values ``rows`` bind that ``ctx`` allows: all of them with none."""
    if ctx is None:
        keep = rows
    elif ctx[0] == "s":
        keep = [r for r in rows if (r[0], r[2]) == (ctx[1], ctx[2])]
    else:
        keep = [r for r in rows if (r[0], r[1]) == (ctx[1], ctx[2])]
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


def walk(entry, g: Graph, max_via: int) -> dict[Node, tuple[int, tuple[str, ...], bool, bool]]:
    """node -> (hops, via, by_value, by_interface) of the nearest way ``entry`` reaches it."""
    start = int(entry.inline)
    first: dict[Node, tuple[int, tuple[str, ...], bool, bool]] = {}
    seen: set[tuple] = set()
    queue: deque = deque()
    for n in entry.nodes:
        for ctx in _seeds(entry, n, g):
            if (n, ctx) not in seen:
                seen.add((n, ctx))
                queue.append((n, ctx, start, (n[1],), False, False))

    def push(node: Node, ctx: Ctx, hops: int, via: tuple, byv: bool, byi: bool) -> None:
        if (node, ctx) not in seen:
            seen.add((node, ctx))
            extended = via if len(via) >= max_via else via + (node[1],)
            queue.append((node, ctx, hops, extended, byv, byi))

    while queue:
        node, ctx, hops, via, byv, byi = queue.popleft()
        first.setdefault(node, (hops, via, byv, byi))
        calls = g.get(node, ())
        for nxt in calls:
            push(nxt, ("c", *node) if nxt in g.relevant else None, hops + 1, via, byv, byi)
        for nxt in g.virt.get(node, ()):
            if nxt not in calls:
                push(nxt, ("c", *node) if nxt in g.relevant else None, hops + 1, via, byv, True)
        for nxt in g.refs.get(node, ()):
            if nxt not in calls:
                keep = ctx if _nested(nxt, node) and nxt in g.relevant else None
                push(nxt, keep, hops + 1, via, True, byi)
        for key in g.binds.get(node, ()):
            for val in _bound(g.flows[key], ctx):
                push(val, None, hops + 1, via, True, byi)
    return first
