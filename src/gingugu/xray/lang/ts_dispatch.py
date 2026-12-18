"""TS/JS interface dispatch: a call on an interface or abstract class reaches its implementers.

A repo type's supertypes are what it ``extends`` and ``implements`` (``bases`` and
``impls``), as written. A call ``x.m()`` whose receiver is typed as a repo type that has
subtypes, and which does not itself define or inherit ``m`` (an interface method, an
``abstract`` one), links to ``m`` of every type below it, found on the type or inherited.
``symbols_virtual`` records the links, apart from call edges.
"""

from __future__ import annotations

from collections import deque

from ..symbols_model import Node
from . import ts_symbols_fields

MAX_DESCENDANTS = 512
MODULE = "<module>"


class TsDispatch:
    def __init__(self, linker) -> None:
        self.L = linker
        self.children: dict[tuple[str, str], list[tuple[str, str]]] = {}
        for rel, raw in linker.raws.items():
            heritage = [*raw.get("bases", ()), *raw.get("impls", ())]
            for cls, form, x, y in heritage:
                scope = cls.rpartition(".")[0] or MODULE
                got = linker._class(rel, scope, (form, x, y), 0)
                if isinstance(got, tuple) and got[0] == "sym":
                    self.children.setdefault((got[1], got[2]), []).append((rel, cls))

    def _below(self, top: tuple[str, str]) -> list[tuple[str, str]]:
        seen, queue = {top}, deque([top])
        while queue and len(seen) <= MAX_DESCENDANTS:
            for child in self.children.get(queue.popleft(), ()):
                if child not in seen:
                    seen.add(child)
                    queue.append(child)
        seen.discard(top)
        return sorted(seen)

    def dispatch(self, cls: object, meth: str) -> list[Node] | None:
        """The methods ``meth`` resolves to on each type below ``cls``; None when ``cls`` is
        no repo type with subtypes."""
        if (
            not (isinstance(cls, tuple) and cls[0] == "sym")
            or (cls[1], cls[2]) not in self.children
        ):
            return None
        out: list[Node] = []
        for path, qual in self._below((cls[1], cls[2])):
            got = ts_symbols_fields.method(self.L, path, qual, meth)
            if got is not None and (got[1], got[2]) != (cls[1], f"{cls[2]}.{meth}"):
                out.append((got[1], got[2]))
        return out

    def call(self, rel: str, rec: list) -> list[Node] | None:
        """``x.m()`` on a typed variable, or a ``chains`` record ``x.f.m()`` / ``this.f.m()``
        whose last receiver is typed as a repo type."""
        if not self.children:
            return None
        L, caller, form, x, y = self.L, rec[0], rec[1], rec[2], rec[3]
        if form == "a":
            found, ref, scope = L._typed(rel, caller, x)
            return self.dispatch(L._class(rel, scope, ref, 0) if found and ref else None, y)
        if form not in ("f", "t"):
            return None
        recv = ("sym", rel, x) if form == "t" else L.orm._var(rel, caller, x)
        field, _, meth = y.partition(".")
        return self.dispatch(L.orm._field(recv, field), meth)
