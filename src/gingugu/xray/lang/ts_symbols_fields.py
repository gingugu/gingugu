"""``this.f.m()`` through a class property: the repo method ``f``'s class defines or inherits.

The walk records the call as a ``chains`` record (form "t", ``y`` = ``f.m``) and the property's
type as a ``types`` record keyed ``(class, f)``: a declaration (``private f: T``, ``f = new T()``),
a constructor parameter property, or ``this.f = new T()`` in a method of the class. A property
typed two different ways is ambiguous and resolves to nothing, as a variable does.
"""

from __future__ import annotations

MAX_BASES = 16


def _method(linker, path: str, qual: str, meth: str) -> tuple | None:
    """``("sym", path, qual.meth)`` on the class, else on the nearest repo base that has it."""
    todo, seen = [(path, qual)], {(path, qual)}
    while todo and len(seen) <= MAX_BASES:
        p, q = todo.pop(0)
        if f"{q}.{meth}" in linker._defs(p):
            return ("sym", p, f"{q}.{meth}")
        for _, form, x, y in linker.orm._bases.get((p, q), ()):
            got = linker._class(p, q.rpartition(".")[0] or "<module>", (form, x, y), 0)
            if isinstance(got, tuple) and (got[1], got[2]) not in seen:
                seen.add((got[1], got[2]))
                todo.append((got[1], got[2]))
    return None


def resolve(linker, rel: str, rec: list) -> tuple | None:
    """The method symbol a ``chains`` record of form "t" calls, else None."""
    if rec[1] != "t":
        return None
    cls, field, _, meth = rec[2], *rec[3].partition(".")
    ref = linker._table(rel)[1].get((cls, field))
    if not isinstance(ref, tuple):
        return None
    target = linker._class(rel, cls, ref, 0)
    if not isinstance(target, tuple) or target[0] != "sym":
        return None
    return _method(linker, target[1], target[2], meth)
