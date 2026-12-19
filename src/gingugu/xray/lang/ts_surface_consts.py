"""Constant route paths for TS/JS: ``app.get(NAME, h)`` and ``app.get(Cls.NAME, h)``.

A path argument is read as its literal when it is an identifier bound by a
same-file ``const NAME = '<lit>'`` (the call's scope or an enclosing one; a
``let``/``var``, a parameter or a second, different binding does not count), or
``Cls.NAME`` where a class ``Cls`` in the same file declares ``static [readonly]
NAME = '<lit>'``. A static is never borrowed from another class. Resolution
happens after the walk, so a declaration below the call is seen.
"""

from __future__ import annotations

from ..symbols_walk import MODULE
from . import ts_surface_route as tr
from .ts_symbols_types import text

_BAD = object()  # a name bound more than once to different things, or not by a literal const


def _put(table: dict, key, value) -> None:
    table[key] = value if table.get(key, value) == value else _BAD


def _lit(node) -> str | None:
    if node is None or node.type not in ("string", "template_string"):
        return None
    return tr.literal(node) or None


class Consts:
    def __init__(self) -> None:
        self._consts: dict[tuple[str, str], object] = {}
        self._statics: dict[tuple[str, str], object] = {}

    def declarator(self, node, scope: str) -> None:
        name = node.child_by_field_name("name")
        if name is None or name.type != "identifier":
            return
        decl = node.parent
        const = (
            decl is not None
            and decl.type == "lexical_declaration"
            and text(decl.children[0]) == "const"
        )
        _put(
            self._consts,
            (scope, text(name)),
            _lit(node.child_by_field_name("value")) if const else None,
        )

    def class_body(self, node, cls: str) -> None:
        simple = cls.rsplit(".", 1)[-1]
        for c in node.children:
            if c.type != "public_field_definition" or not any(
                k.type == "static" for k in c.children
            ):
                continue
            name = c.child_by_field_name("name")
            if name is not None and name.type == "property_identifier":
                _put(self._statics, (simple, text(name)), _lit(c.child_by_field_name("value")))

    def resolve(self, arg, scope: str, params: dict) -> str | None:
        """The literal ``arg`` stands for, else None."""
        if arg.type == "identifier":
            name = text(arg)
            parts = scope.split(".") if scope != MODULE else []
            for i in range(len(parts), -1, -1):
                s = ".".join(parts[:i]) or MODULE
                if name in (params.get(s) or ()):
                    return None
                if (s, name) in self._consts:
                    v = self._consts[(s, name)]
                    return None if v is _BAD else v  # type: ignore[return-value]
            return None
        obj, prop = arg.child_by_field_name("object"), arg.child_by_field_name("property")
        if arg.type == "member_expression" and obj is not None and prop is not None:
            if obj.type == "identifier" and prop.type == "property_identifier":
                v = self._statics.get((text(obj), text(prop)))
                return None if v is _BAD else v  # type: ignore[return-value]
        return None
