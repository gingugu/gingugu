"""The TS/JS linker's typed ORM and DB-client receivers (catalogue: ``surface_orm``).

Like ``symbols_ext`` for Python: a method call on a value whose class is known gets the
catalogue name ``<import path>.<Class>.<method>`` - and only when the catalogue lists it.
A type is ``("sym", path, qual)`` (a repo class) or ``("ext", dotted)``. A repo class
whose ``extends`` chain reaches an external ORM base (``Model``, ``BaseEntity``) has that
base's static and instance methods that the repo does not define itself. A name alone is
never a sink: the one pattern tier is ``<x>.getRepository(<C>).<m>()`` in a file that
imports ``typeorm`` - ``typeorm.Repository.<m>?``, found by shape and said so.
"""

from __future__ import annotations

from .. import surface_catalog as cat
from .. import surface_orm as orm
from .ts_exports import EXT
from .ts_symbols_returns import TsReturns

MODULE = "<module>"
MAX_BASES = 16
Type = tuple


class TsOrm:
    def __init__(self, linker) -> None:
        self.L = linker
        self._bases: dict[tuple[str, str], list[list]] = {}
        for rel, raw in linker.raws.items():
            for b in raw.get("bases", ()):
                self._bases.setdefault((rel, b[0]), []).append(b)
        self._model: dict[tuple[str, str], str | None] = {}
        self.returns = TsReturns(self)  # a value a call or a member path gives

    # --- types ------------------------------------------------------------------------

    def _dotted(self, rel: str, form: str, x: str, y: str) -> str | None:
        """The import path of the external class ``x`` (or ``x.y``) names in ``rel``."""
        L = self.L
        bind = L._table(rel)[0].get(x)
        if bind is None:
            return None
        bound = L._bound(rel, x)
        if bound in (None, EXT) and form == "n" and bind[0] == "f" and bind[3] == "PrismaClient":
            # a generated client (``generator { output = "../src/generated/prisma" }``) is not
            # in the repo's sources: a ``.../generated/...`` import of it is read as the client
            if "generated" in bind[2].split("/"):
                return orm.PRISMA
        if bound != EXT:
            return None
        spec = bind[2].removeprefix("node:")
        if form == "a":
            return f"{spec}.{y}" if bind[0] == "i" else None
        return spec if bind[0] == "i" else (spec if bind[3] == "default" else f"{spec}.{bind[3]}")

    def of_ref(self, rel: str, scope: str, ref: tuple) -> Type | None:
        form, x, y = ref
        L = self.L
        cls = L._class(rel, scope, ref, 0)
        if isinstance(cls, tuple):
            return cls
        if cls == EXT and form in ("n", "a"):
            hit = self._dotted(rel, form, x, y)
            return ("ext", hit) if hit else None
        if form in ("c", "d", "e", "v") and cls in (EXT, None):
            return self.returns.of_ref(rel, scope, ref)
        return None

    def base_of(self, path: str, qual: str) -> str | None:
        """The external ORM base class (dotted) a repo class's ``extends`` chain reaches."""
        key = (path, qual)
        if key not in self._model:
            self._model[key] = None
            todo, seen = [key], {key}
            while todo and len(seen) <= MAX_BASES and self._model[key] is None:
                p, q = todo.pop(0)
                for _, form, x, y in self._bases.get((p, q), ()):
                    scope = q.rpartition(".")[0] or MODULE
                    got = self.of_ref(p, scope, (form, x, y))
                    if got is not None and got[0] == "ext" and got[1] in orm.TS_BASES:
                        self._model[key] = got[1]
                    elif got is not None and got[0] == "sym" and (got[1], got[2]) not in seen:
                        seen.add((got[1], got[2]))
                        todo.append((got[1], got[2]))
        return self._model[key]

    def getter(self, rel: str, scope: str, x: str, y: str) -> Type | None:
        """``X.<finder>()`` returns an instance of ``X`` when ``X`` is an ORM model."""
        target = self.L._name(rel, scope, x)
        if isinstance(target, tuple) and target[0] == "sym" and y in orm.TS_STATIC_GETTERS:
            if self.L._defs(target[1])[target[2]][0] == "class" and self.base_of(*target[1:]):
                return target
        return None

    def _var(self, rel: str, caller: str, name: str) -> Type | None:
        L = self.L
        found, ref, scope = L._typed(rel, caller, name)
        if found:
            return self.of_ref(rel, scope, ref) if ref else None
        target = L._name(rel, caller, name)
        if isinstance(target, tuple) and target[0] == "sym":
            return target if L._defs(target[1])[target[2]][0] == "class" else None
        return None

    def _field(self, recv: Type | None, name: str) -> Type | None:
        if recv is None:
            return None
        if recv[0] == "ext":
            got = orm.TS_FIELDS.get(f"{recv[1]}.{name}")
            return ("ext", got) if got else None
        ref = self.L._table(recv[1])[1].get((recv[2], name))
        return self.of_ref(recv[1], recv[2], ref) if isinstance(ref, tuple) else None

    def _method(self, recv: Type | None, meth: str) -> str | None:
        if recv is None:
            return None
        base = recv[1] if recv[0] == "ext" else self.base_of(recv[1], recv[2])
        if base == orm.PRISMA and recv[0] == "ext":
            return None
        name = f"{base}.{meth}" if base else ""
        return name if name and cat.sink("typescript", name) else None

    # --- calls ------------------------------------------------------------------------

    def name(self, rel: str, rec: list) -> str | None:
        """The catalogue name of call ``rec`` when its receiver's type is known."""
        caller, form, x, y = rec[0], rec[1], rec[2], rec[3]
        if form == "n":
            return None
        recv: Type | None = ("sym", rel, x) if form == "s" else self._var(rel, caller, x)
        return self._method(recv, y)

    def _by_pattern(self, rel: str, rec: list) -> bool:
        """Whether the ``p`` record of the same call (``x.getRepository(C).m()`` is both a
        ``p`` and an ``e``) names the sink by shape: the file imports ``typeorm``."""
        has = any(
            other[1] == "p"
            and (other[0], other[4]) == (rec[0], rec[4])
            and rec[3].endswith(f".{other[3]}()")
            for other in self.L.raws[rel]["chains"]
        )
        return has and self._imports_typeorm(rel)

    def _imports_typeorm(self, rel: str) -> bool:
        binds = self.L._table(rel)[0].values()
        return any(b[2] == "typeorm" or b[2].startswith("typeorm/") for b in binds)

    def chain(self, rel: str, rec: list) -> str | None:
        """The catalogue name of a ``chains`` record: ``x.f.m()``, ``this.f.m()``, the pattern."""
        scope, form, x, y = rec[0], rec[1], rec[2], rec[3]
        if form == "p":
            if self._imports_typeorm(rel):
                name = f"typeorm.Repository.{y}{orm.PATTERN}"
                return name if cat.sink("typescript", name) else None
            return None
        if form == "e":
            if self._by_pattern(rel, rec):
                return None  # the ``p`` record of this call names the sink
            *mid, last = y.split(".")
            recv = self.returns.follow(rel, scope, x, mid)
            return self._method(recv, last.removesuffix("()")) if last.endswith("()") else None
        field, _, meth = y.partition(".")
        recv = ("sym", rel, x) if form == "t" else self._var(rel, scope, x)
        if recv is not None and recv[0] == "ext" and recv[1] == orm.PRISMA and form == "f":
            name = f"{orm.PRISMA}.*.{meth}"
            return name if cat.sink("typescript", name) else None
        return self._method(self._field(recv, field), meth)
