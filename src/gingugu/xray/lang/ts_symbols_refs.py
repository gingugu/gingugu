"""The TS/JS symbol walk's value-use records (the shapes ``symbols_refs`` documents).

A function or class used as a value - an argument, an array or object element, a
return value, the right side of an assignment - leaves no call edge:

- refs:   ``[scope, form, x, y, line, ctx, site, pos, kw]``; form "n" is a name,
  "a" is ``x.y`` on a bare name, "s" is ``this.y`` in a class (``x`` the class).
  ``ctx`` is "arg", "elem", "ret" (``return`` or an arrow body), "assign" or "new"
  (the constructor of a ``new`` that is itself an argument). ``site`` indexes this
  file's ``calls``; ``pos`` is the argument's position (an object or array literal
  that is an argument counts as that argument); ``kw`` is always "" (JS has none).
- params: ``[qual, [names...]]``, the positional parameters of a def in order
  (a destructured or rest parameter holds its place as ``_``).

Anonymous functions open no scope, so a callback's refs belong to the def around it.
Loops, never recursion: a hostile file can nest as deep as it likes.
"""

from __future__ import annotations

from ..symbols_refs import MAX_REFS, NOWHERE
from ..symbols_walk import MODULE
from .ts_symbols_types import text

_LOOK = ("parenthesized_expression", "as_expression", "satisfies_expression", "non_null_expression")


def _ident(name: str) -> bool:
    return len(name) <= 512 and name.isidentifier()


class TsRefs:
    def __init__(self) -> None:
        self.refs: list[list] = []
        self.params: list[list] = []
        self.dropped = 0
        self._done: set[int] = set()  # literals already read through their parent

    def function(self, fn, qual: str, cls: str | None, named: bool) -> None:
        """A function node: its parameters (a def only), and an arrow's expression body."""
        if named:
            self.define(qual, fn)
        body = fn.child_by_field_name("body")
        if fn.type == "arrow_function" and body is not None and body.type != "statement_block":
            self.returned(body, qual or MODULE, cls)

    def define(self, qual: str, fn) -> None:
        single = fn.child_by_field_name("parameter")
        group = fn.child_by_field_name("parameters")
        found = ([single] if single is not None else []) + (
            [c for c in group.named_children if c.type != "comment"] if group is not None else []
        )
        names = []
        for p in found[:255]:
            if p.type == "assignment_pattern":
                p = p.child_by_field_name("left") or p
            if p.type in ("required_parameter", "optional_parameter"):
                p = p.child_by_field_name("pattern") or p
            name = text(p) if p.type == "identifier" else "_"
            names.append(name if _ident(name) else "_")
        if names:
            self.params.append([qual, names])

    def call(self, node, scope: str, cls: str | None, site: int) -> None:
        args = node.child_by_field_name("arguments")
        if args is None or args.type != "arguments":
            return
        for i, arg in enumerate(a for a in args.named_children if a.type != "comment"):
            self.value(arg, "arg", scope, cls, (site, i, ""))

    def assigned(self, value, scope: str, cls: str | None) -> None:
        if value is not None:
            self.value(value, "assign", scope, cls, NOWHERE)

    def returned(self, value, scope: str, cls: str | None) -> None:
        if value is not None:
            self.value(value, "ret", scope, cls, NOWHERE)

    def stray(self, node, scope: str, cls: str | None) -> None:
        """A literal no call, return or assignment took: its elements are ``elem``."""
        if node.id not in self._done:
            self.value(node, "elem", scope, cls, NOWHERE)

    def value(self, expr, ctx: str, scope: str, cls: str | None, at: tuple) -> None:
        work = [(expr, ctx)]
        while work:
            e, c = work.pop()
            t = e.type
            if t in _LOOK:
                inner = next(iter(e.named_children), None)
                if inner is not None:
                    work.append((inner, c))
            elif t in ("object", "array"):
                self._done.add(e.id)
                sub = "arg" if c == "arg" else "elem"
                for item in e.named_children:
                    work.append((self._item(item), sub))
            elif t == "ternary_expression":
                for f in ("consequence", "alternative"):
                    kid = e.child_by_field_name(f)
                    if kid is not None:
                        work.append((kid, c))
            elif t == "new_expression" and c == "arg":
                kid = e.child_by_field_name("constructor")
                if kid is not None:
                    work.append((kid, "new"))
            elif t in ("identifier", "shorthand_property_identifier"):
                self._add(scope, "n", text(e), "", e, c, at)
            elif t == "member_expression":
                obj, prop = e.child_by_field_name("object"), e.child_by_field_name("property")
                if prop is None or obj is None or prop.type != "property_identifier":
                    continue
                if obj.type == "this" and cls is not None:
                    self._add(scope, "s", cls, text(prop), e, c, at)
                elif obj.type == "identifier":
                    self._add(scope, "a", text(obj), text(prop), e, c, at)

    @staticmethod
    def _item(item):
        """The value an object or array element holds (a ``pair``'s value), else the
        element itself; a spread, a method or a computed key holds none."""
        if item.type == "pair":
            return item.child_by_field_name("value") or item
        return item

    def _add(self, scope: str, form: str, x: str, y: str, node, ctx: str, at: tuple) -> None:
        if not (_ident(x) and (y == "" or _ident(y))) or x == "undefined":
            return  # a name the cache would refuse
        if len(self.refs) >= MAX_REFS:
            self.dropped += 1
        else:
            self.refs.append([scope, form, x, y, node.start_point[0] + 1, ctx, *at])
