"""X7d: what a symbol linker keeps for the attack-surface map while it links.

Every language's linker already decides, call by call, whether a call resolves to
a definition, leaves the repo (external), or cannot be proven. It hands each
verdict here:

- an external call whose dotted name the catalogue lists becomes a *sink*
  (``surface_catalog.sink``); any other external target is never stored;
- a ``sql`` walk record becomes the sink ``sql.built`` where it sits;
- an ``entries`` walk record becomes an :class:`Entry`: a decorated definition
  is its own start node; a handler passed by name is resolved by the linker
  exactly as a call of that form from that scope would be; an inline callback
  starts from what the calls inside its line span resolved to, and keeps the
  sinks it calls itself.

Per file: ``file`` before the file's calls, ``call`` for each, ``close`` after.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from . import surface_catalog as cat
from . import surface_const_py as const
from . import surface_mounts as sm
from . import surface_route as sr
from .symbols_model import Entry, Node, Sink
from .symbols_walk import MODULE
from .validate import is_valid_path

Resolve = Callable[[list], Node | None]  # a call-shaped record -> (path, qual) or None
# (rel, scope, form, x, y) -> the router value that expression is, or None. Forms:
# "n" a name, "a" x.y, "m" a dotted module (Django include), "r" a module specifier.
Value = Callable[[str, str, str, str, str], "sm.Ref | None"]
MAX_PER_FILE = 2000  # entry and mount records linked per file


def _is_nest(e: Entry) -> bool:
    return e.kind == "http" and "." not in e.label and e.label in cat.TS_DECOS


def placeable(e: Entry) -> bool:
    """Whether every path an entry names passes the brain's own path rule."""
    return is_valid_path(e.path) and all(is_valid_path(p) for p, _ in e.nodes)


class Collector:
    def __init__(
        self,
        lang: str,
        defs: dict[str, dict],
        file_route: Callable[[str], str | None] | None = None,
    ) -> None:
        self.lang, self.defs, self.file_route = lang, defs, file_route
        self.sinks: list[Sink] = []
        self.entries: list[Entry] = []
        self._recs: list[list] = []
        self._spans: dict[str, list[tuple[int, int, set, list]]] = {}  # scope -> inline spans
        self._mount_recs: list[list] = []
        self._refs: list[sm.Ref | None] = []  # per entry: the router it is registered on
        self._mounts: list[sm.Mount] = []
        self._own: dict[sm.Ref, tuple[str, str]] = {}  # router -> (own prefix, "o" | "oa")
        self._file_own: list = []
        self._globals: list[tuple[str, str]] = []  # (path, prefix): Nest setGlobalPrefix

    def file(self, rel: str, raw: dict) -> None:
        # Capped per file: a generated or hostile file cannot make linking unbounded.
        recs = [r for r in raw.get("entries", []) if cat.entry_kind(self.lang, r[1])]
        self._recs = recs[:MAX_PER_FILE]
        self._mount_recs = list(raw.get("mounts", []))[:MAX_PER_FILE]
        self._spans = {}
        self._file_own = list(raw.get("own", []))[:MAX_PER_FILE]
        for r in self._recs:
            if r[2] == "i":
                self._spans.setdefault(r[0], []).append((r[6], r[7], set(), []))
        for scope, line in raw.get("sql", []):
            self._sink(rel, scope, cat.SQL_BUILT, line)

    def _inline(self, scope: str, line: int):
        return [s for s in self._spans.get(scope, ()) if s[0] <= line <= s[1]]

    def _sink(self, rel: str, scope: str, name: str, line: int) -> None:
        self.sinks.append((rel, scope, name, line))
        for span in self._inline(scope, line):
            span[3].append((name, line))

    def call(self, rel: str, rec: list, node: Node | None, ext: str | None) -> None:
        """One linked call record: ``node`` when it resolved in the repo, ``ext``
        the dotted name of the external (or global) target it named, else None."""
        if node is not None:
            for span in self._inline(rec[0], rec[4]):
                span[2].add(node)
        elif ext is not None and cat.sink(self.lang, ext) is not None:
            self._sink(rel, rec[0], ext, rec[4])

    def close(
        self,
        rel: str,
        resolve: Resolve,
        value: Value | None = None,
        consts: Callable[[str], str | None] | None = None,
        methods: Callable[[Node, tuple[str, ...]], list[Node]] | None = None,
    ) -> None:
        """The file's entries, now its calls are in. ``resolve`` answers a handler
        passed by name as the linker answers a call record of that shape; ``value``
        names the router a receiver or a mounted expression is (``surface_mounts``);
        ``consts`` the string constant a route placeholder names (``surface_const_py``):
        a placeholder it cannot give is no route. ``methods(class_node, names)`` gives the
        methods of those names a class defines or inherits from a repo base: a class an entry
        resolves to has no call edges to them, so the entry starts at them instead."""
        spans = {scope: list(found) for scope, found in self._spans.items()}
        for scope, label, form, x, y, line, start, end, method, route, recv in self._recs:
            kind = cat.entry_kind(self.lang, label)
            route = const.substitute(route, consts or (lambda _name: None))
            method = sr.methods(method.split("|")) if "|" in method else method  # in order
            if self.file_route and form == "d" and scope == MODULE and label in cat.NEXT_VERBS:
                route = self.file_route(rel)  # a route file's own export: the path is the route
                if route is None:
                    continue
            if form == "i":
                span = next(s for s in spans[scope] if (s[0], s[1]) == (start, end))
                nodes, direct = tuple(sorted(span[2])), tuple(sorted(set(span[3])))
                e = Entry(rel, label, kind, line, scope, nodes, direct, True, method, route)
            else:
                if form == "d":
                    node = (rel, x) if x in self.defs.get(rel, {}) else None
                else:
                    node = resolve([scope, form, x, y, line])
                handler = node[1] if node else (x if form in ("d", "n") else f"{x}.{y}")
                nodes = (node,) if node else ()
                if node and methods is not None and self.lang == "python":
                    names = cat.view_actions(label, route)
                    nodes = tuple(methods(node, names)) if names else nodes
                e = Entry(rel, label, kind, line, handler, nodes, (), False, method, route)
            self.entries.append(e)
            self._refs.append(self._recv_ref(rel, scope, recv, value))
        if value is not None:
            for name, prefix, form in self._file_own:  # the router's own prefix, set here
                ref = value(rel, MODULE, "n", name, "")
                if ref is not None:
                    self._own[ref] = (prefix, form)
            for rec in self._mount_recs:
                self._mount(rel, rec, resolve, value)
        self._recs, self._spans, self._mount_recs = [], {}, []

    @staticmethod
    def _recv_ref(rel: str, scope: str, recv: str, value: Value | None) -> sm.Ref | None:
        """The router an entry is registered on: a parameter of its scope, a named
        value the linker resolves, or - no receiver - the scope's routers at large."""
        if recv.startswith("#"):
            return (rel, scope, recv)
        if not recv:
            return (rel, scope, "")
        return value(rel, scope, "n", recv, "") if value is not None else None

    def _mount(self, rel: str, rec: list, resolve: Resolve, value: Value) -> None:
        scope, line, parent, prefix, form, x, y, arg = rec
        if form == "g":
            self._globals.append((rel, prefix))
            return
        if form in ("cn", "ca", "pn", "pa"):  # a call: the function that builds or takes it
            node = resolve([scope, form[1], x, y, line])
            child = None
            if node is not None:
                child = (node[0], node[1], sm.ANY if form[0] == "c" else f"#{arg}")
        else:
            child = value(rel, scope, form, x, y)
        if child is None:
            return
        up = self._recv_ref(rel, scope, parent, value) if parent else None
        self._mounts.append(sm.Mount(up, prefix, child, rel, line))

    def _with_own(self) -> list[sm.Mount]:
        """The mounts as Flask composes Blueprints: a child's own prefix goes in where its
        register call gave no ``url_prefix`` (a ``url_prefix`` replaces it), and a parent's
        own prefix is left to the parent's mount when something mounts the parent (the walk
        baked it into the child's mount prefix), so it is counted once."""
        up = sm.Index(self._mounts)
        out = []
        for m in self._mounts:
            par = self._own.get(m.parent) if m.parent else None
            baked = par[0] if par and m.parent[0] == m.path else ""  # same file: in m.prefix
            rest = m.prefix
            if baked and up.parents(m.parent) and m.prefix.startswith(baked.rstrip("/")):
                rest = m.prefix[len(baked.rstrip("/")) :]  # the parent's own is added above
            own = self._own.get(m.child)
            if (
                own is not None
                and own[1] == "o"
                and rest in ("", baked if rest == m.prefix else "")
            ):
                rest = sr.join(rest, own[0])  # no url_prefix on the register call
            out.append(m if rest == m.prefix else m._replace(prefix=rest))
        return out

    def finish(self) -> None:
        """Every file is linked: put each entry's route under the mounts above it."""
        out = []
        idx = sm.Index(self._mounts)  # once: every entry looks its router up in it
        idx_own = sm.Index(self._with_own())  # for a Blueprint made in another file
        for e, ref in zip(self.entries, self._refs, strict=True):
            routes = [e.route]
            if ref is not None and e.route:  # one entry per URL a mounted router answers at
                found = sm.prefixes(ref, idx)
                own, tail = self._own.get(ref), e.route
                if own is not None and ref[0] == e.path:  # the walk baked the own prefix in
                    pre = own[0].rstrip("/") + "/"
                    tail = e.route[len(pre) - 1 :] if e.route.startswith(pre) else ""
                    own = own if own[1] == "o" and tail else None  # replaceable only if stripped
                if own is None:
                    routes = list(dict.fromkeys(sm.route(p, e.route) for p in found))
                elif own[1] == "o":  # Flask: a registered url_prefix replaces the own one
                    found = sm.prefixes(ref, idx_own) if idx.parents(ref) else [own[0]]
                    routes = list(dict.fromkeys(sm.route(p, tail) for p in found))
                else:  # a router's own prefix sits inside whatever mounts it
                    inner = sm.route(own[0], tail)
                    routes = list(dict.fromkeys(sm.route(p, inner) for p in found))
            if e.route and self.lang == "typescript" and _is_nest(e):
                for where, prefix in sorted(self._globals):
                    if sm.under(e.path, sm.project_dir(where)):
                        routes = [sm.route(prefix, r) for r in routes]
                        break
            out.extend(replace(e, route=r) if r != e.route else e for r in routes)
        self.entries = out
