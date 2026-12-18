"""The Python walk's call records for receivers that are not a bare name.

``x.f.m()`` on a bare name and ``self.f.m()`` are ``symbols_member`` forms; a ``Path``
receiver is ``symbols_path``'s. Here a call on a CALL - ``f().m()``, ``f().a.m()``,
``mod.f().m()`` - gets a synthetic variable ``_callN``: a ``made`` record in ``ext``
(``name = f()``), so the linker types it by ``f``'s return annotation exactly as it does
``v = f(); v.m()``, and the call becomes an ordinary ``a`` or ``f`` call on ``_callN``.
Nothing is typed from a name: an unannotated ``f`` leaves the call unresolved.
"""

from __future__ import annotations

import ast

from . import symbols_member as member
from .symbols_ext_walk import MAX_EXT
from .symbols_path import PathWalk


class Chains:
    def __init__(self, paths: PathWalk, records: list[list]) -> None:
        self.paths = paths
        self.records = records  # the walk's ``ext`` list
        self._n = 0

    def call(self, fn: ast.Attribute, scope: str, cls: str | None, line: int) -> list | None:
        """The call record for ``fn`` (a call's ``.func``) when its receiver is not a name."""
        if rec := member.member_call(fn, scope, cls, line):
            return rec
        if pv := self.paths.receiver(fn, scope):  # Path(x).write_text()
            return [scope, "a", pv, fn.attr, line]
        return self._chain(fn, scope, line)

    def _chain(self, fn: ast.Attribute, scope: str, line: int) -> list | None:
        inner = fn.value
        if isinstance(inner, ast.Call):
            form, tail, made = "a", fn.attr, inner
        elif isinstance(inner, ast.Attribute) and isinstance(inner.value, ast.Call):
            form, tail, made = "f", f"{inner.attr}.{fn.attr}", inner.value
        else:
            return None
        ref = _callee(made.func)
        if ref is None or len(self.records) >= MAX_EXT:
            return None
        self._n += 1
        name = f"_call{self._n}"
        self.records.append(["made", scope, name, *ref])
        return [scope, form, name, tail, line]


def _callee(fn: ast.expr) -> member.Ref | None:
    """``f(...)`` or ``mod.f(...)``: the callee as a ``made`` record names it."""
    if isinstance(fn, ast.Name):
        return "n", fn.id, ""
    if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
        if fn.value.id not in ("self", "cls"):
            return "a", fn.value.id, fn.attr
    return None
