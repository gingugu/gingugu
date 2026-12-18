"""The Go linker's typed database-client receivers (catalogue: ``surface_orm.GO``).

A method call on a value whose type is a client from outside the repo - ``*sql.DB``,
``*sql.Tx``, ``*gorm.DB``, ``*sqlx.DB``, ``*xorm.Engine`` - gets the catalogue name
``<import path>.<Type>.<method>`` (``database/sql.DB.QueryContext``) when the catalogue
lists it. The value is a parameter, a local, a package variable, or a field of a struct
(``d.db.QueryContext`` with ``d`` a receiver and ``db *sql.DB`` a field): the walk's
``fields`` and ``chains`` records. A repo type with an ``Exec`` method is never a sink: only
the catalogue's own types are, and a type behind an interface has no type to name.

A client made by a call is typed too (``tx, _ := db.BeginTx(...)``): by the catalogue's
``surface_orm.RETURNS`` (a client's method, or a library function such as ``sql.Open``), or
by a repo function's declared first result (``func begin() (*sql.Tx, error)``).
"""

from __future__ import annotations

from .. import surface_catalog as cat
from .. import surface_orm as orm
from ..symbols_walk import MODULE

_EXT = "external"
_DEPTH = 4  # how many calls deep a client may be handed on (db -> conn -> tx)


class GoOrm:
    def __init__(self, linker) -> None:
        self.L = linker
        self.fields: dict[tuple, tuple[str, str, str] | None] = {}
        for rel, raw in linker.raws.items():
            for struct, field, q, name in raw["fields"]:
                key = (linker.key[rel], struct, field)
                self.fields[key] = None if key in self.fields else (rel, q, name)

    def _ext_type(self, rel: str, qualifier: str, name: str) -> str | None:
        """``<import path>.<name>`` when the type is a catalogued client from outside the repo."""
        path = self.L.imports[rel].get(qualifier) if qualifier else None
        if path is None or self.L._package(rel, path) != _EXT:
            return None
        dotted = f"{path}.{name}"
        return dotted if dotted in orm.GO_TYPES else None

    def _declared(self, rel: str, k, qualifier: str, name: str):
        """The type a declared result ``qualifier.name`` (written in ``rel``) names."""
        if qualifier == "":
            return ("sym", k, name) if self.L._find(k, name) else None
        dotted = self._ext_type(rel, qualifier, name)
        return ("ext", dotted) if dotted else None

    def _result(self, k, qual: str):
        """The declared first result of the repo function or method ``qual`` of package ``k``."""
        found = self.L._find(k, qual)
        res = self.L.res[found[1]].get(qual) if found else None
        return self._declared(found[1], found[0], *res) if res else None

    @staticmethod
    def _returns(dotted: str):
        got = orm.RETURNS.get(dotted)
        return ("ext", got) if got in orm.GO_TYPES else None

    def _made(self, rel: str, caller: str, rec: list, depth: int):
        """The type of the first result of the call ``x.y()`` (``rec``: a "c" type record)."""
        L, x, y = self.L, rec[3], rec[4]
        if x == "":  # a repo function in the caller's package
            return self._result(L.key[rel], y)
        path = L.imports[rel].get(x)
        if path is not None:  # a package function: the repo's, or a library's
            pk = L._package(rel, path)
            if isinstance(pk, tuple):
                return self._result(pk, y)
            return self._returns(f"{path}.{y}") if pk == _EXT else None
        recv = self._recv(rel, caller, x, depth + 1)  # a method of a typed value
        if recv is None:
            return None
        if recv[0] == "sym":
            return self._result(recv[1], f"{recv[2]}.{y}")
        return self._returns(f"{recv[1]}.{y}")

    def _recv(self, rel: str, caller: str, x: str, depth: int = 0):
        """The type of variable ``x`` at ``caller``: ``("ext", dotted)`` or
        ``("sym", package key, type name)``; None when unknown."""
        L = self.L
        rec = L.local[rel].get((caller, x), 0) if caller != MODULE else 0
        if rec == 0:  # not a local: a package-level variable
            hits = L.pvars.get(L.key[rel], {}).get(x)
            if not hits or any(h[1][2:] != hits[0][1][2:] for h in hits):
                return None
            rel, rec, caller = hits[0][0], hits[0][1], MODULE
        if rec is None:
            return None
        if rec[2] == "c":  # holds what a call returned
            return self._made(rel, caller, rec, depth) if depth <= _DEPTH else None
        if rec[2] != "t":
            return None
        if rec[3] == "":
            found = L._find(L.key[rel], rec[4])
            return ("sym", found[0], rec[4]) if found else None
        dotted = self._ext_type(rel, rec[3], rec[4])
        return ("ext", dotted) if dotted else None

    def name(self, rel: str, rec: list) -> str | None:
        """The catalogue name of ``x.m()`` when ``x``'s type is a client."""
        if rec[1] != "a":
            return None
        recv = self._recv(rel, rec[0], rec[2])
        name = f"{recv[1]}.{rec[3]}" if recv and recv[0] == "ext" else None
        return name if name and cat.sink("go", name) else None

    def chain(self, rel: str, rec: list) -> str | None:
        """The catalogue name of ``x.f.m()``: ``f`` a struct field typed as a client."""
        field, _, meth = rec[3].partition(".")
        recv = self._recv(rel, rec[0], rec[2])
        if recv is None or recv[0] != "sym":
            return None
        got = self.fields.get((recv[1], recv[2], field))
        dotted = self._ext_type(got[0], got[1], got[2]) if got else None
        name = f"{dotted}.{meth}" if dotted else None
        return name if name and cat.sink("go", name) else None
