"""The Go symbol walk's value-use records (the shapes ``symbols_refs`` documents).

A function, method or type used as a value - an argument, a composite literal's
element, a return value, the right side of an assignment - leaves no call edge:

- refs:   ``[scope, form, x, y, line, ctx, site, pos, kw]``; form "n" is a name,
  "a" is ``x.y`` on a bare name (``pkg.F``, ``recv.method``). Go has no ``self``
  form: a receiver is a typed local. ``ctx`` is "arg", "elem", "ret", "assign" or
  "new" (the type of a composite literal that is an argument: ``&T{}``). ``site``
  indexes this file's ``calls``, ``pos`` is the argument's position, ``kw`` is "".
- params: ``[qual, [names...]]``, a function's or method's parameters in order, the
  receiver excluded (an unnamed parameter holds its place as ``_``).

A function literal opens no scope, so its refs and calls belong to the function
around it. Loops, never recursion.
"""

from __future__ import annotations

from ..symbols_refs import MAX_REFS, NOWHERE


def _txt(n) -> str:
    return n.text.decode("utf-8", "replace") if n is not None and n.text else ""


def _ident(name: str) -> bool:
    return len(name) <= 512 and name.isidentifier()


class GoRefs:
    def __init__(self) -> None:
        self.refs: list[list] = []
        self.params: list[list] = []
        self.dropped = 0
        self._done: set[int] = set()  # literals already read through their parent

    def define(self, qual: str, plist) -> None:
        names: list[str] = []
        for c in plist.named_children if plist is not None else ():
            if c.type not in ("parameter_declaration", "variadic_parameter_declaration"):
                continue
            found = [_txt(n) for n in c.children_by_field_name("name")] or ["_"]
            names.extend(n if _ident(n) else "_" for n in found)
        if names:
            self.params.append([qual, names[:255]])

    def call(self, node, scope: str, site: int) -> None:
        args = node.child_by_field_name("arguments")
        if args is None:
            return
        for i, arg in enumerate(a for a in args.named_children if a.type != "comment"):
            self.value(arg, "arg", scope, (site, i, ""))

    def assigned(self, values, scope: str) -> None:
        for v in values:
            self.value(v, "assign", scope, NOWHERE)

    def returned(self, node, scope: str) -> None:
        for v in node.named_children if node is not None else ():
            if v.type == "expression_list":
                for item in v.named_children:
                    self.value(item, "ret", scope, NOWHERE)
            else:
                self.value(v, "ret", scope, NOWHERE)

    def stray(self, node, scope: str) -> None:
        """A literal no call, return or assignment took: its elements are ``elem``."""
        if node.id not in self._done:
            self.value(node, "elem", scope, NOWHERE)

    def value(self, expr, ctx: str, scope: str, at: tuple) -> None:
        work = [(expr, ctx)]
        while work:
            e, c = work.pop()
            t = e.type
            if t == "parenthesized_expression" or t == "literal_element":
                inner = next(iter(e.named_children), None)
                if inner is not None:
                    work.append((inner, c))
            elif t == "unary_expression":
                if e.children and e.children[0].type == "&":
                    inner = e.child_by_field_name("operand")
                    if inner is not None:
                        work.append((inner, c))
            elif t in ("composite_literal", "literal_value"):
                self._literal(e, c, scope, at, work)
            elif t == "identifier":
                self._add(scope, "n", _txt(e), "", e, c, at)
            elif t == "selector_expression":
                op, field = e.child_by_field_name("operand"), e.child_by_field_name("field")
                if op is not None and field is not None and op.type == "identifier":
                    self._add(scope, "a", _txt(op), _txt(field), e, c, at)

    def _literal(self, e, c: str, scope: str, at: tuple, work: list) -> None:
        self._done.add(e.id)
        body = e
        if e.type == "composite_literal":
            body = e.child_by_field_name("body")
            if c == "arg":
                self._type(e.child_by_field_name("type"), scope, e, at)
        sub = "arg" if c == "arg" else "elem"
        for item in body.named_children if body is not None else ():
            if item.type == "keyed_element":
                item = item.child_by_field_name("value") or item
            work.append((item, sub))

    def _type(self, ty, scope: str, node, at: tuple) -> None:
        """A composite literal handed to a call is an instance of its type: "new"."""
        from .go_symbols_walk import base_type

        found = base_type(ty)
        if found is None:
            return
        qual, name = found
        self._add(scope, "a" if qual else "n", qual or name, name if qual else "", node, "new", at)

    def _add(self, scope: str, form: str, x: str, y: str, node, ctx: str, at: tuple) -> None:
        if not (_ident(x) and (y == "" or _ident(y))) or x == "_":
            return  # a name the cache would refuse
        if len(self.refs) >= MAX_REFS:
            self.dropped += 1
        else:
            self.refs.append([scope, form, x, y, node.start_point[0] + 1, ctx, *at])
