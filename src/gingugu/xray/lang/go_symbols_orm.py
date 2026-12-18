"""The Go linker's typed database-client receivers (catalogue: ``surface_orm.GO``).

A method call on a value whose type is a client from outside the repo - ``*sql.DB``,
``*sql.Tx``, ``*gorm.DB``, ``*sqlx.DB``, ``*xorm.Engine`` - gets the catalogue name
``<import path>.<Type>.<method>`` (``database/sql.DB.QueryContext``) when the catalogue
lists it. The value is a parameter, a local, a package variable, or a field of a struct
(``d.db.QueryContext`` with ``d`` a receiver and ``db *sql.DB`` a field): the walk's
``fields`` and ``chains`` records. A repo type with an ``Exec`` method is never a sink: only
the catalogue's own types are, and a type behind an interface has no type to name.
"""

from __future__ import annotations

from .. import surface_catalog as cat
from .. import surface_orm as orm
from ..symbols_walk import MODULE

_EXT = "external"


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

    def _recv(self, rel: str, caller: str, x: str):
        """The type of variable ``x`` at ``caller``: ``("ext", dotted)`` or
        ``("sym", package key, type name)``; None when unknown."""
        L = self.L
        rec = L.local[rel].get((caller, x), 0) if caller != MODULE else 0
        if rec == 0:  # not a local: a package-level variable
            hits = L.pvars.get(L.key[rel], {}).get(x)
            if not hits or any(h[1][2:] != hits[0][1][2:] for h in hits):
                return None
            rel, rec = hits[0]
        if rec is None or rec[2] != "t":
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
