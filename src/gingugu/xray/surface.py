"""X7d: the attack-surface map - which entry points reach which sinks, and by what path.

Pure: a symbol graph (with the ``sinks`` and ``entries`` its linkers kept) in, a
map out. From each entry's start nodes it walks the call edges forward,
breadth first, so the path kept to every sink is a shortest one; an inline
callback also carries the sinks it calls itself (hop 0).

Database sinks also come from X7c, beside the typed ORM calls the linkers find: a line
that uses a table, joined to the definition enclosing it, is a ``db:<table>`` sink
there. Every ``conn.execute`` on an untyped connection is then still counted. A table
used inside a module constant (``Symbols.sqlc``) is a sink of every definition that
names the constant, at the line it names it.

**Both bounds, honestly.** The call graph is a lower bound, so a missing path
is not proof that none exists; a listed path exists in the code, though the
static reading cannot say whether input actually flows along it.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import surface_catalog as cat
from . import surface_flow
from .symbols import MODULE, Symbols, enclosing
from .symbols_model import Entry, Node, Sink

DB = "db"
MAX_VIA = 6  # names of a path shown; the hop count is always whole


@dataclass(frozen=True)
class Reach:
    sink: str  # catalogue name, or "db:<table>"
    category: str
    path: str  # where the sink call sits
    symbol: str  # the definition that makes it
    line: int
    hops: int  # calls from the entry's handler; 0 is the handler itself
    via: tuple[str, ...]  # the quals walked, handler first; at most MAX_VIA
    cut: bool = False  # the path is longer than ``via`` shows
    by_value: bool = False  # the path goes through a function or class used as a value
    by_interface: bool = False  # the path goes through a call on a repo interface
    mode: str = ""  # write/read/query (db), mint/read/write/delete (secret); "" for the rest


def category(name: str) -> str | None:
    return DB if name.startswith(DB + ":") else cat.category(name)


def db_sinks(sym: Symbols, uses: dict[str, list[tuple[str, int]]]) -> list[Sink]:
    """Each X7c table use as a sink of its innermost enclosing definition."""
    out: list[Sink] = []
    named: dict[str, list] = {}  # a constant's file -> (start, end, user path, scope, line)
    for cpath, start, end, upath, scope, uline in sym.sqlc:
        named.setdefault(cpath, []).append((start, end, upath, scope, uline))
    for table, locs in uses.items():
        for path, line in locs:
            users = [r for r in named.get(path, ()) if r[0] <= line <= r[1]]
            for _, _, upath, scope, uline in users:  # a constant's tables: its users' sinks
                out.append((upath, scope, f"{DB}:{table}", uline))
            if not users:
                quals = enclosing(sym, path, line, line)
                out.append((path, quals[-1] if quals else MODULE, f"{DB}:{table}", line))
    return out


def _adjacency(sym: Symbols) -> surface_flow.Graph:
    """The call graph, with the value-use maps ``reach`` follows riding on it."""
    return surface_flow.build(sym)


def _rank(r: Reach) -> tuple:
    return (cat.CATEGORIES.index(r.category), r.hops, r.path, r.line, r.sink)


def _bare(adj: dict) -> surface_flow.Graph:
    g = surface_flow.Graph(adj)
    g.refs, g.virt, g.flows, g.binds, g.flow_at, g.relevant = {}, {}, {}, {}, {}, set()
    return g


def reach(
    entry: Entry,
    adj: dict,
    at: dict[Node, list[tuple[str, int]]],
    useful: set[Node] | None = None,
) -> list[Reach]:
    """Every sink ``entry`` reaches, most dangerous and nearest first. ``useful``
    (``surface_flow.can_reach`` of the sink nodes) spares the walk what leads to none."""
    out = [
        Reach(name, category(name), entry.path, entry.handler, line, 0, (), mode=cat.mode(name))
        for name, line in entry.direct
    ]
    # A hop is one call from the handler: an inline callback's start nodes are what
    # it calls, a named handler's is the handler itself. The path is kept only as
    # its first MAX_VIA names, built as the walk goes: never a whole chain per node.
    found = surface_flow.walk(
        entry, adj if isinstance(adj, surface_flow.Graph) else _bare(adj), MAX_VIA, useful
    )
    for node, (n, via, by_value, by_iface) in found.items():
        for name, line in at.get(node, ()):
            kind = category(name)
            if kind is not None:
                cut = n + 1 - int(entry.inline) > len(via)
                out.append(
                    Reach(
                        name,
                        kind,
                        node[0],
                        node[1],
                        line,
                        n,
                        via,
                        cut,
                        by_value,
                        by_iface,
                        cat.mode(name),
                    )
                )
    return sorted(set(out), key=_rank)


def build(sym: Symbols, extra: list[Sink] = (), *, skip=lambda path: False) -> dict:
    """The map: each entry (``skip`` drops test files) with what it reaches, plus the
    sinks no entry reaches. ``extra`` adds sinks found outside the call graph."""
    adj = _adjacency(sym)
    at: dict[Node, list[tuple[str, int]]] = {}
    sinks = [s for s in [*sym.sinks, *extra] if not skip(s[0])]
    for path, caller, name, line in sinks:
        at.setdefault((path, caller), []).append((name, line))
    useful = surface_flow.can_reach(adj, set(at))  # once: every entry walks the same graph
    rows, reached = [], set()
    for e in sorted(sym.entries, key=lambda e: (e.path, e.line, e.label, e.handler)):
        if skip(e.path):
            continue
        found = reach(e, adj, at, useful)
        reached.update((r.path, r.symbol, r.sink, r.line) for r in found)
        rows.append((e, found))
    rows.sort(key=lambda row: (_rank(row[1][0]) if row[1] else (len(cat.CATEGORIES),), row[0].path))
    unreached = sorted(
        {s for s in sinks if (s[0], s[1], s[2], s[3]) not in reached},
        key=lambda s: (cat.CATEGORIES.index(category(s[2])), s[0], s[3]),
    )
    return {"entries": rows, "unreached": unreached, "sinks": len(sinks)}
