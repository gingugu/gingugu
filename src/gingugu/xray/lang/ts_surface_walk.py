"""X7d for TS/JS: entry records and built-SQL records, fed by the symbol walk.

``Surface`` sees every call, declarator and class body the symbol walk visits
and adds, in source order, the two records of ``surface_records``:

- entry: a route or registration call (``app.get("/x", h)``, ``server.tool(...)``)
  whose first argument is a string or template literal; each function-shaped
  argument after it is an inline handler (form "i"), and a name-shaped last
  argument is a handler by name ("n", "a", or "s" for ``this.y`` in a class). A
  NestJS decorator on a method is a "d" entry for that method.
- sql: a ``SQL_METHODS`` call whose first argument is a built string (a template
  with substitutions, or a ``+`` chain with a non-literal operand) with a part
  not known safe. A bare identifier is judged by its declarators in the same scope
  once the file is walked, so a later declaration is seen; a parameter is opaque.

Walks are loops, never recursion: a hostile file can nest as deep as it likes.
"""

from __future__ import annotations

import re

from .. import surface_catalog as cat
from .. import surface_route as sr
from ..symbols_walk import is_qual
from . import ts_surface_factory as fac
from . import ts_surface_next as tn
from . import ts_surface_route as tr
from .ts_surface_built import has_question, is_plus
from .ts_surface_built import parts as built_parts
from .ts_surface_consts import Consts
from .ts_surface_mounts import MountScan
from .ts_symbols_types import text

_FUNCS = ("arrow_function", "function_expression", "function")
_PATHS = ("string", "template_string", "identifier", "member_expression")
_UPPER = re.compile(r"[A-Z][A-Z0-9_]*\Z")


def _chain(node) -> str | None:
    """``a.b.c`` (``this`` may head it) as a dotted string, else None."""
    parts: list[str] = []
    while node is not None and node.type == "member_expression":
        prop = node.child_by_field_name("property")
        if prop is None or prop.type != "property_identifier":
            return None
        parts.append(text(prop))
        node = node.child_by_field_name("object")
    if node is None or node.type not in ("identifier", "this"):
        return None
    parts.append(text(node))
    return ".".join(reversed(parts))


def _ident(name: str) -> bool:
    return is_qual(name) and "." not in name


class Surface:
    """Collects entry and SQL candidates during the walk; ``result`` settles them."""

    def __init__(self) -> None:
        self.entries: list[list] = []
        self.factories: list[list] = []  # see factory_records
        self._fpending: list[tuple[list, str]] = []
        self._sql: list[tuple[int, str, int, object]] = []
        self._decls: dict[tuple[str, str], list] = {}
        self._memo: dict[tuple[str, str], bool] = {}  # filled only in ``result``, post-walk
        self.mounts = MountScan()
        self._consts = Consts()
        self._late: list[tuple] = []  # entries whose path is a constant, settled in ``result``

    def result(self) -> tuple[list[list], list[list], list[list]]:
        """The ``entries``, ``sql`` and ``mounts`` records, once the whole file is walked."""
        for late in self._late:
            self._settle(*late)
        flagged = [(pos, s, line) for pos, s, line, arg in self._sql if self._unsafe(arg, s)]
        mounts = self.mounts.finish(self.entries)
        return self.entries, [[s, line] for _, s, line in sorted(flagged)], mounts

    def declarator(self, node, scope: str) -> None:
        self.mounts.declarator(node, scope)
        self._consts.declarator(node, scope)
        name, value = node.child_by_field_name("name"), node.child_by_field_name("value")
        if name is not None and name.type == "identifier":
            self._decls.setdefault((scope, text(name)), []).append(value)

    def export(self, node) -> None:
        """A top-level ``export`` of a method-named function: a "d" entry, route
        left "" (the path-derived route is the linker's, the cache keys on content)."""
        for verb, line in tn.method_exports(node):
            self.entries.append(["<module>", verb, "d", verb, "", line, 0, 0, verb, "", ""])

    def class_body(self, node, cls: str) -> None:
        """NestJS-style decorators precede the method they decorate."""
        self._consts.class_body(node, cls)
        pending: list = []
        prefix = tr.controller_prefix(node)
        for c in node.children:
            if c.type == "decorator":
                pending.append(c)
            elif c.type == "method_definition":
                name = c.child_by_field_name("name")
                for d in pending + [x for x in c.children if x.type == "decorator"]:
                    label = self._deco_label(d)
                    if label and name is not None and _ident(text(name)):
                        line = d.start_point[0] + 1
                        qual = f"{cls}.{text(name)}"
                        meth, route = sr.method_of(label), tr.nest_route(d, prefix)
                        self.entries.append(
                            [cls, label, "d", qual, "", line, 0, 0, meth, route, ""]
                        )
                pending = []
            elif c.is_named and c.type != "comment":
                pending = []

    @staticmethod
    def _deco_label(deco) -> str | None:
        expr = deco.named_children[0] if deco.named_children else None
        if expr is not None and expr.type == "call_expression":
            expr = expr.child_by_field_name("function")
        label = _chain(expr) if expr is not None else None
        return label if label and cat.entry_kind("typescript", label) else None

    def call(self, node, scope: str, cls: str | None) -> None:
        fn, args = node.child_by_field_name("function"), node.child_by_field_name("arguments")
        if fn is None or args is None or args.type != "arguments":
            return  # a tagged template has a template_string for "arguments"
        line = node.start_point[0] + 1
        if fn.type == "member_expression":
            m = fn.child_by_field_name("property")
            if m is not None and text(m) in cat.SQL_METHODS["typescript"] and args.named_children:
                self._sql.append((node.start_byte, scope, line, args.named_children[0]))
        label = _chain(fn)
        self.mounts.site(label, args.named_children, scope, line)
        label = self._use_as_all(label, args.named_children)
        if label and cat.entry_kind("typescript", label):
            self._entry(label, args.named_children, scope, cls, line)
        elif label and self.mounts.maybe(label):  # a router only if the file declares it so
            start, fstart = len(self.entries), len(self.factories)
            root = label.split(".")[0]
            self._entry(label, args.named_children, scope, cls, line, root)
            self.mounts.pending(self.entries[start:], root)
            self._fpending.extend((f, root) for f in self.factories[fstart:])
        elif fn.type == "member_expression":
            chain = tr.chained(node)
            for verb, call in chain[2] if chain else []:
                ve = tr.verb_entry(chain[0], verb)
                cargs = call.child_by_field_name("arguments")
                if ve and cargs is not None:
                    pos = call.child_by_field_name("function").child_by_field_name("property")
                    self._handlers(
                        ve[0],
                        cargs.named_children,
                        scope,
                        cls,
                        pos.start_point[0] + 1,
                        ve[1],
                        tr.rooted(chain[1]),
                        self.mounts.recv([chain[0]], scope),
                    )

    @staticmethod
    def _use_as_all(label: str | None, args: list) -> str | None:
        """``X.use('/p', inline handler)`` answers ``/p`` for any method: read as ``X.all``."""
        args = [a for a in args if a.type != "comment"]
        if not label or not label.endswith(".use") or len(args) < 2 or args[-1].type not in _FUNCS:
            return label
        return label[:-3] + "all" if args[0].type in _PATHS else label

    def _entry(self, label, args, scope, cls, line, root: str | None = None) -> None:
        args = [a for a in args if a.type != "comment"]
        if len(args) < 2:
            return
        verb = "." in label and cat.entry_kind("typescript", "router." + label.rsplit(".", 1)[1])
        if args[0].type == "array" and verb == "http":  # app.METHOD([p1, p2], h): one per path
            routes = [tr.rooted(r) for r in tr.array_routes(args[0])]
        elif args[0].type in ("string", "template_string"):
            route = tr.literal(args[0]) or ""
            routes = [tr.rooted(route) if verb == "http" else route]  # declared routers too
        elif args[0].type in ("identifier", "member_expression"):
            self._late.append((label, args, scope, cls, line, root))  # a constant? see result
            return
        else:
            return
        self._emit(label, args, scope, cls, line, routes)

    def _emit(self, label, args, scope, cls, line, routes) -> None:
        recv = self.mounts.entry(label, scope)
        for route in routes:
            self._handlers(label, args[1:], scope, cls, line, sr.method_of(label), route, recv)

    def _settle(self, label, args, scope, cls, line, root) -> None:
        """A constant path (see ``ts_surface_consts``), now the whole file is walked."""
        lit = self._consts.resolve(args[0], scope, self.mounts.params_of())
        if not lit:
            return
        verb = "." in label and cat.entry_kind("typescript", "router." + label.rsplit(".", 1)[1])
        start, fstart = len(self.entries), len(self.factories)
        self._emit(label, args, scope, cls, line, [tr.rooted(lit) if verb == "http" else lit])
        if root is not None:
            self.mounts.pending(self.entries[start:], root)
            self._fpending.extend((f, root) for f in self.factories[fstart:])

    def _handlers(self, label, args, scope, cls, line, method, route, recv="") -> None:
        """One entry per inline handler, plus the last name-shaped one."""
        args = [a for a in args if a.type != "comment"]
        for a in args:
            if a.type in _FUNCS:
                span = (a.start_point[0] + 1, a.end_point[0] + 1)
                self.entries.append([scope, label, "i", "", "", line, *span, method, route, recv])
        last = args[-1] if args else None
        ref = fac.handler_ref(last, cls) if last is not None else None
        if ref is not None:
            self.entries.append([scope, label, *ref, line, 0, 0, method, route, recv])
        elif last is not None and last.type == "call_expression":
            self._wrapped(last, label, scope, cls, (line, method, route, recv))

    def _wrapped(self, call, label: str, scope: str, cls: str | None, site: tuple) -> None:
        """A handler argument that is a call: the handler inside it, and the callee."""
        line, method, route, recv = site
        found = fac.unwrap(call, cls)
        if found is not None:
            form, x, y, start, end = found
            self.entries.append([scope, label, form, x, y, line, start, end, method, route, recv])
        via = fac.callee(call, cls)
        if via is not None:
            self.factories.append([scope, label, *via, line, method, route, recv])

    def factory_records(self) -> list[list]:
        """The ``factories`` records, once ``result`` has settled which receivers are routers."""
        gone = {id(f) for f, name in self._fpending if name not in self.mounts.routers}
        for f, name in self._fpending:
            if id(f) not in gone:
                f[1], f[8] = f"router.{f[1].rsplit('.', 1)[-1]}", self.mounts.recv([name], f[0])
        return [f for f in self.factories if id(f) not in gone]

    def _unsafe(self, arg, scope: str) -> bool:
        try:
            return self._built_unsafe(arg, scope)
        except RecursionError:  # a crafted alias chain: flag the call, never lose the file
            return True

    def _built_unsafe(self, arg, scope: str) -> bool:
        if arg.type == "identifier":
            name = text(arg)
            return any(
                v is not None and built_parts(v) is not None and not self._safe(v, scope, {name})
                for v in self._decls.get((scope, name), [])
            )
        parts = built_parts(arg)
        return parts is not None and not all(self._safe(p, scope, set()) for p in parts)

    def _safe(self, node, scope: str, seen: set[str]) -> bool:
        """Whether one part of a built string (or a built value) is known safe."""
        stack = [node]
        while stack:
            n = stack.pop()
            if n.type == "parenthesized_expression" and n.named_children:
                stack.append(n.named_children[0])
            elif n.type == "string" or has_question(n):
                continue
            elif n.type == "template_string" or (n.type == "binary_expression" and is_plus(n)):
                stack.extend(built_parts(n) or [])
            elif n.type == "identifier":
                if not (_UPPER.match(text(n)) or self._local_safe(text(n), scope, seen)):
                    return False
            elif n.type == "member_expression":
                prop = n.child_by_field_name("property")
                if prop is None or not _UPPER.match(text(prop)):
                    return False
            else:
                return False
        return True

    def _local_safe(self, name: str, scope: str, seen: set[str]) -> bool:
        """Every declaration of ``name`` in ``scope`` is safe. Judged once per name
        (``x2 = x1 + x1`` doubling chains stay linear); a name still being judged
        reads False, so a cycle is unsafe."""
        key = (scope, name)
        if key in self._memo:
            return self._memo[key]
        decls = self._decls.get(key)
        if not decls or name in seen:
            return False
        self._memo[key] = False
        ok = all(v is not None and self._safe(v, scope, seen | {name}) for v in decls)
        self._memo[key] = ok
        return ok
