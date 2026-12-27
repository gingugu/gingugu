"""The Python walk's call records for receivers that are not a bare name.

``x.f.m()`` on a bare name and ``self.f.m()`` are ``symbols_member`` forms; a ``Path``
receiver is ``symbols_path``'s. Here a call on a CALL - ``f().m()``, ``f().a.m()``,
``mod.f().m()``, ``f().a.b.m()`` - gets a synthetic variable ``_callN``: a ``made`` record in
``ext`` (``name = f()``), so the linker types it by ``f``'s return annotation exactly as it does
``v = f(); v.m()``. Each attribute after the first is one more ``made`` (form ``d``, the field of
the previous variable), at most ``MAX_HOPS``; ``v.a.b.m()`` on a variable starts the same way. The
call becomes an ordinary ``a`` or ``f`` call on the last ``_callN``.
Nothing is typed from a name: an unannotated ``f`` leaves the call unresolved.
"""

from __future__ import annotations

import ast

from . import symbols_member as member
from .symbols_ext_walk import MAX_EXT, callee
from .symbols_path import PathWalk

MAX_HOPS = 4  # attributes between the call and the method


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
        return self._chain(fn, scope, cls, line)

    def _made(self, scope: str, ref: tuple) -> str | None:
        if len(self.records) >= MAX_EXT:
            return None
        self._n += 1
        self.records.append(["made", scope, f"_call{self._n}", *ref])
        return f"_call{self._n}"

    def _chain(self, fn: ast.Attribute, scope: str, cls: str | None, line: int) -> list | None:
        """``f().m()``, ``f().a.b.m()`` and ``v.a.b.m()``: the spine's attributes, root out."""
        attrs: list[str] = []
        root = fn.value
        while isinstance(root, ast.Attribute):
            attrs.append(root.attr)
            root = root.value
        attrs.reverse()
        if len(attrs) > MAX_HOPS:
            return None
        if isinstance(root, ast.Call):
            ref = callee(root.func, cls)
            var = self._made(scope, ref) if ref is not None else None
        elif isinstance(root, ast.Name) and len(attrs) >= 2 and root.id not in ("self", "cls"):
            var = root.id
        else:
            return None
        for hop in attrs[:-1]:  # each further attribute is typed one field at a time
            var = self._made(scope, ("d", var, hop)) if var is not None else None
        if var is None:
            return None
        if not attrs:
            return [scope, "a", var, fn.attr, line]
        return [scope, "f", var, f"{attrs[-1]}.{fn.attr}", line]
