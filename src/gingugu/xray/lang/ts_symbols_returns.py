"""What a TS/JS member/call path gives: ``qr.manager``, ``this.ds.getRepository('T')``.

The linker half of the ``e`` type reference and the ``e`` chain (``ts_symbols_types.path_of``).
A path starts at a base - ``this`` (the enclosing class), a name, or ``name()`` (a repo
function's declared return) - and each segment is a property (``a``) or a method call
(``a()``). A type is ``("sym", path, qual)`` (a repo class), ``("ext", dotted)`` or
``("obj", path)`` (the object literal ``path`` exports by default: a repo wrapper). A step is
typed from what is declared or catalogued - a field's annotation, a method's declared return,
``surface_orm.RETURNS`` / ``TS_FIELDS`` for an external class, the ORM base a repo class
extends - and never from the method's name: an unknown step ends the path.
"""

from __future__ import annotations

from .. import surface_orm as orm
from . import ts_symbols_fields
from .ts_symbols_types import RETURNED

MODULE = "<module>"
SELF = "this"  # a RETURNS value: the method gives back the receiver
Type = tuple


class TsReturns:
    def __init__(self, orm_types) -> None:
        self.o = orm_types
        self.L = orm_types.L
        self._busy: set[tuple[str, str]] = (
            set()
        )  # a function whose returns are being typed (a cycle)

    def _this(self, rel: str, scope: str) -> Type | None:
        """The class a ``this`` in ``scope`` means: the innermost class that encloses it."""
        defs, parts = self.L._defs(rel), scope.split(".")
        for i in range(len(parts) - 1, 0, -1):
            qual = ".".join(parts[:i])
            if defs.get(qual, ("",))[0] == "class":
                return ("sym", rel, qual)
        return None

    def _declared(self, path: str, qual: str) -> Type | None:
        """What the repo function or method ``qual`` of ``path`` is declared to return."""
        ref = self.L._table(path)[2].get(qual)
        return self.o.of_ref(path, qual, ref) if ref else self._returned(path, qual)

    def _returned(self, path: str, qual: str) -> Type | None:
        """No declared return type: the one type every ``return`` in the body gives, if each
        is known and they agree (a return of anything unknown leaves the function untyped)."""
        L = self.L
        L._table(path)
        refs = L._alts.get((path, qual, RETURNED))
        if not refs or (path, qual) in self._busy:
            return None
        self._busy.add((path, qual))
        try:
            got = {self.o.of_ref(path, qual, r) for r in refs}
        finally:
            self._busy.discard((path, qual))
        one = next(iter(got))
        return one if len(got) == 1 and one is not None else None

    def base(self, rel: str, scope: str, base: str) -> Type | None:
        if base == SELF:
            return self._this(rel, scope)
        L = self.L
        if base.endswith("()"):
            name = base[:-2]
            if L._typed(rel, scope, name)[0]:
                return None
            target = L._name(rel, scope, name)
            if isinstance(target, tuple) and target[0] == "sym":
                return self._declared(target[1], target[2])
            return None
        typed = self.o._var(rel, scope, base)
        if typed is not None or L._typed(rel, scope, base)[0]:
            return typed
        target = L._name(rel, scope, base)
        return target if isinstance(target, tuple) and target[0] == "obj" else None

    def step(self, recv: Type | None, seg: str) -> Type | None:
        """The type of ``recv.seg`` (``seg`` is ``name`` or ``name()``)."""
        if recv is None:
            return None
        name, call = seg.removesuffix("()"), seg.endswith("()")
        if recv[0] == "ext":
            if recv[1] == orm.PRISMA and not call and not name.startswith("$"):
                return ("ext", f"{recv[1]}.*")  # a model delegate: ``client.user``
            key = f"{recv[1]}.{name}"
            got = orm.RETURNS.get(key) if call else orm.TS_FIELDS.get(key) or orm.RETURNS.get(key)
            if got is None:
                return None
            return recv if got == SELF else ("ext", got)
        if recv[0] == "obj":
            local = self.L._members(recv[1]).get(name)
            if local is None:
                return None
            if not call:
                return self.o._var(recv[1], MODULE, local)
            target = self.L._name(recv[1], MODULE, local)
            ok = isinstance(target, tuple) and target[0] == "sym"
            return self._declared(target[1], target[2]) if ok else None  # type: ignore[index]
        path, qual = recv[1], recv[2]
        if not call:
            ref = self.L._table(path)[1].get((qual, name))
            return self.o.of_ref(path, qual, ref) if isinstance(ref, tuple) else None
        meth = ts_symbols_fields._method(self.L, path, qual, name)
        if meth is not None:
            return self._declared(meth[1], meth[2])
        base = self.o.base_of(path, qual)
        got = orm.RETURNS.get(f"{base}.{name}") if base else None
        return recv if got == SELF else None

    def follow(self, rel: str, scope: str, base: str, segs: list[str]) -> Type | None:
        recv = self.base(rel, scope, base)
        for seg in segs:
            if recv is None:
                return None
            recv = self.step(recv, seg)
        return recv

    def of_ref(self, rel: str, scope: str, ref: tuple) -> Type | None:
        """The type of an ``e``, ``c`` or ``d`` reference an annotation-less value carries."""
        form, x, y = ref
        if form == "e":
            return self.follow(rel, scope, x, y.split("."))
        if form == "c":
            return self.follow(rel, scope, f"{x}()", [])
        if form == "d":
            return self.follow(rel, scope, x, [f"{y}()"])
        if form == "v":
            return self.o._var(rel, scope, x)
        return None
