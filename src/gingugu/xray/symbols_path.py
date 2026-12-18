"""The Python walk's records for ``pathlib.Path`` receivers that are not a bare name.

``Path(x).write_text()``, ``(out / name).unlink()`` and ``out.with_suffix(".x").replace(y)``
have a call or an operator as the receiver, so the call walk records them as ``other``.
Here such a receiver becomes a synthetic variable ``_pathN`` with a ``pathy`` record in
``ext`` - ``["pathy", scope, name, form, x, y]`` - and the call becomes an ordinary
``x.m()`` call on it; ``v = out / "a"`` gets the same record for ``v``.

``(form, x, y)`` is the ROOT the value derives from: ``n``/``a`` a class reference
(``Path(...)``, ``pathlib.Path(...)``), ``v`` a variable (``x``) or ``f`` a field ``x.y``.
The walk only follows the propagation (a ``/`` join, a method or property of the catalogue
that returns a Path); the linker decides whether the root really is ``pathlib.Path``, so a
repo class with a ``write_text`` is no sink. Like the rest of the walk this reads one
file's bytes alone.
"""

from __future__ import annotations

import ast

from . import surface_orm as orm
from .symbols_ext_walk import MAX_EXT
from .symbols_member import Ref

VAR = "v"
ACTS, RETURNS, PROPERTIES = orm.PATH_ACTS, orm.PATH_RETURNS, orm.PATH_PROPERTIES


def root(expr: ast.expr | None) -> Ref | None:
    """The root ``(form, x, y)`` of a value that may be a Path, else None."""
    if isinstance(expr, ast.Name):
        return VAR, expr.id, ""
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Div):
        return root(expr.left)
    if isinstance(expr, ast.Attribute) and expr.attr in PROPERTIES:
        return root(expr.value)
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        return "f", expr.value.id, expr.attr  # a typed field ``x.f``: the linker reads x's type
    if isinstance(expr, ast.Call):
        fn = expr.func
        if isinstance(fn, ast.Attribute) and fn.attr in RETURNS:
            return root(fn.value)
        if isinstance(fn, ast.Name):
            return "n", fn.id, ""
        if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
            return "a", fn.value.id, fn.attr
    return None


class PathWalk:
    def __init__(self, records: list[list]) -> None:
        self.records = records  # the walk's ``ext`` list
        self._n = 0

    def _add(self, scope: str, name: str, ref: Ref) -> None:
        if len(self.records) < MAX_EXT:
            self.records.append(["pathy", scope, name, *ref])

    def derived(self, target: ast.expr, value: ast.expr, scope: str) -> None:
        """``v = out / "a"``: v derives from out. A plain ``Path(x)`` is a type record already."""
        ref = root(value)
        if isinstance(target, ast.Name) and ref is not None and _propagates(value):
            self._add(scope, target.id, ref)

    def receiver(self, fn: ast.Attribute, scope: str) -> str | None:
        """The synthetic variable standing for ``fn``'s receiver, else None."""
        if fn.attr not in ACTS or isinstance(fn.value, ast.Name):
            return None
        ref = root(fn.value)
        if ref is None:
            return None
        self._n += 1
        name = f"_path{self._n}"
        self._add(scope, name, ref)
        return name


def _propagates(value: ast.expr) -> bool:
    """A ``/`` join, a property, or a Path-returning method: not a bare name or constructor."""
    if isinstance(value, ast.Call):
        fn = value.func
        return isinstance(fn, ast.Attribute) and fn.attr in RETURNS
    return isinstance(value, (ast.BinOp, ast.Attribute))
