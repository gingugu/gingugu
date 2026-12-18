"""The Python linker's typed external receivers: ORM and DB-client sinks.

``symbols`` resolves a call to a repo def, an external name or nothing. A method call on a
value whose TYPE is an external class (``session: Session``, ``Session(engine)``,
``with factory() as s``) has no def to land on; here it gets the catalogue name
``<class import path>.<method>`` (``sqlmodel.Session.add``) - and only when the catalogue
lists it (``surface_orm``). A name alone is never a sink: ``x.save()`` on an untyped value
stays unresolved.

A type is ``("sym", path, qual)`` (a repo class) or ``("ext", dotted)`` (an external one).
It comes from, in order: a type record the repo class lookup answers; the same record
read as an ``alias`` (``SessionDep``); a ``derived`` record (``with f() as s``: ``f``'s
``ret`` annotation, or a ``sessionmaker`` variable's ``targ``); a module variable another
module imports (``from ext import db``). A repo class whose bases reach
``django.db.models.Model`` has ``objects`` (the Manager) and the Model methods.
"""

from __future__ import annotations

from . import surface_catalog as cat
from . import surface_orm as orm
from .symbols_origin import dotted, origin

MODULE = "<module>"
_DEPTH = 4
_key = {
    "alias": lambda rel, r: (rel, r[2]),
    "ret": lambda rel, r: (rel, r[1]),
    "targ": lambda rel, r: (rel, r[1], r[2]),
    "derived": lambda rel, r: (rel, r[1], r[2]),
    "pathy": lambda rel, r: (rel, r[1], r[2]),
}
Type = tuple


class ExtTypes:
    def __init__(self, linker) -> None:
        self.L = linker
        self.alias: dict[tuple[str, str], list] = {}
        self.targs: dict[tuple[str, str, str], list] = {}
        self.rets: dict[tuple[str, str], list] = {}
        self.derived: dict[tuple[str, str, str], list] = {}
        self.pathy: dict[tuple[str, str, str], list] = {}
        tables = {
            "alias": self.alias,
            "targ": self.targs,
            "ret": self.rets,
            "derived": self.derived,
            "pathy": self.pathy,
        }
        for rel, raw in linker.raws.items():
            for r in raw.get("ext", ()):  # [kind, scope, name, form, x, y]
                tables[r[0]][_key[r[0]](rel, r)] = r
        self._django: dict[tuple[str, str], bool] = {}

    # --- types ------------------------------------------------------------------------

    def resolve(self, rel: str, scope: str, rec: list, depth: int = 0) -> Type | None:
        """The class a type reference (``rec[-3:]`` = form, x, y) names."""
        L = self.L
        form, x, y = rec[-3], rec[-2], rec[-1]
        hit = L._class(rel, scope, [None, None, form, x, y], L.h.binds[rel])
        if hit is not None:
            return hit
        if form == "n" and depth < _DEPTH and (o := origin(L, rel, x)) in self.alias:
            return self.resolve(o[0], MODULE, self.alias[o], depth + 1)
        bind = L.h.binds[rel].get(x)
        if bind is None or L._bound(rel, bind) != "external":
            return None
        base = dotted(bind, "" if form == "n" else y, form == "n")
        return ("ext", base) if base else None

    def is_django(self, path: str, qual: str) -> bool:
        key = (path, qual)
        if key not in self._django:
            self._django[key] = any(
                self._ext_base(p, q, b) in orm.PY_MODEL_BASES
                for p, q in self.L.h.mro(path, qual)
                for b in self.L.h.bases_of(p, q)
            )
        return self._django[key]

    def _ext_base(self, path: str, qual: str, base: list) -> str | None:
        t = self.resolve(path, qual.rpartition(".")[0] or MODULE, [*base[:1], None, *base[1:]])
        return t[1] if t is not None and t[0] == "ext" else None

    def getter(self, target: object, meth: str) -> bool:
        """``Model.objects.<meth>()`` returns an instance of the Django model ``target``."""
        ok = (
            isinstance(target, tuple)
            and target[0] == "sym"
            and meth in (orm.PY_GETTERS | orm.PY_PAIR_GETTERS)
        )
        return bool(ok and self.L._defs(target[1])[target[2]][0] == "class") and self.is_django(
            target[1], target[2]
        )

    def _factory_arg(
        self, rel: str, caller: str, var: str, types: dict, binds: dict
    ) -> Type | None:
        """``T`` for a variable typed ``sessionmaker[T]``."""
        t = self.var_type(rel, caller, var, types, binds)
        if t is None or t[0] != "ext" or t[1] not in orm.PY_FACTORIES:
            return None
        for scope in self.L._scopes(rel, caller):
            rec = self.targs.get((rel, scope or MODULE, var))
            if rec is not None:
                return self.resolve(rel, scope or MODULE, rec)
        return None

    def _yield(self, rel: str, scope: str, d: list, types: dict, binds: dict) -> Type | None:
        """What ``with <call> as var`` binds: the call's ``ret`` T or a factory's ``targ``."""
        L, form, x, y = self.L, d[3], d[4], d[5]
        if form == "n" and y == "":
            fn = L._name(rel, scope, x, binds)
            made = self._factory_arg(rel, scope, x, types, binds) if fn is None else None
        else:
            fn = L.h.member(L._name(rel, scope, x, binds), y)
            made = (
                self._factory_arg(rel, scope, x, types, binds)
                if y in orm.PY_FACTORY_CALLS
                else None
            )
        if made is not None or not (isinstance(fn, tuple) and fn[0] == "sym"):
            return made
        rec = self.rets.get((fn[1], fn[2]))
        return self.resolve(fn[1], MODULE, rec) if rec is not None else None

    def _path(
        self, rel: str, s: str, rec: list, types: dict, binds: dict, depth: int
    ) -> Type | None:
        """A value derived from a root (``out / name``): a Path only if its root is."""
        if depth >= _DEPTH:
            return None
        if rec[3] == "v":
            hit = self.var_type(rel, s, rec[4], types, binds, depth + 1)
        else:
            hit = self.resolve(rel, s, rec)
        return hit if hit == ("ext", orm.PATH) else None

    def var_type(
        self, rel: str, caller: str, var: str, types: dict, binds: dict, depth: int = 0
    ) -> Type | None:
        L = self.L
        for scope in L._scopes(rel, caller):
            s = scope or MODULE
            rec = types.get((s, var))
            hit = self.resolve(rel, s, rec) if rec is not None else None
            if hit is None and (d := self.derived.get((rel, s, var))) is not None:
                hit = self._yield(rel, s, d, types, binds)
            if hit is None and (d := self.pathy.get((rel, s, var))) is not None:
                hit = self._path(rel, s, d, types, binds, depth)
            if hit is not None:
                return hit
        o = origin(L, rel, var)  # a module variable another module defined: db = SQLAlchemy()
        rec = L.h.types.get(o[0], {}).get((MODULE, o[1])) if o else None
        return self.resolve(o[0], MODULE, rec) if o and rec is not None else None

    def _field(self, recv: Type | None, name: str) -> Type | None:
        if recv is None:
            return None
        if recv[0] == "ext":
            got = orm.PY_FIELDS.get(f"{recv[1]}.{name}")
            return ("ext", got) if got else None
        if name == "objects" and self.is_django(recv[1], recv[2]):
            return ("ext", orm.DJANGO_MANAGER)
        for p, q in self.L.h.mro(recv[1], recv[2]):
            rec = self.L.h.types.get(p, {}).get((q, name))
            if rec is not None:
                return self.resolve(p, q, rec)
        return None

    def _method(self, recv: Type | None, meth: str) -> str | None:
        if recv is None:
            return None
        base = (
            recv[1]
            if recv[0] == "ext"
            else (orm.DJANGO_MODEL if self.is_django(recv[1], recv[2]) else "")
        )
        name = f"{base}.{meth}"
        return name if base and cat.sink("python", name) else None

    # --- calls ------------------------------------------------------------------------

    def name(self, rel: str, rec: list, types: dict, binds: dict) -> str | None:
        """The catalogue name of call ``rec`` when its receiver's type is known."""
        caller, form, x, y = rec[0], rec[1], rec[2], rec[3]
        if form == "n":
            return None
        if form in ("s", "t"):
            recv: Type | None = ("sym", rel, x)
        else:
            recv = self.var_type(rel, caller, x, types, binds)
            target = self.L._name(rel, caller, x, binds) if recv is None else None
            if isinstance(target, tuple) and target[0] == "sym":
                if self.L._defs(target[1])[target[2]][0] == "class":
                    recv = target
        if form in ("t", "f"):
            field, _, y = y.partition(".")
            recv = self._field(recv, field)
        return self._method(recv, y)
