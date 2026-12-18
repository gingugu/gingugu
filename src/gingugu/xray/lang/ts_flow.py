"""TS/JS value use, linked: the shared ``FlowBase`` with this language's resolution.

Same records and maps as ``symbols_flow`` makes for Python (``refs``, ``flows``,
``pcalls``, ``escapes``). What differs: a variable typed to a class resolves like a
``new`` of it, ``new C(x)`` binds ``x`` to the ``constructor`` (there is no ``self``
to skip), and a call to a global (``console.log(x)``) hands the library nothing.
"""

from __future__ import annotations

from ..symbols_flow import FlowBase
from ..symbols_model import Symbols

MODULE = "<module>"


class TsFlow(FlowBase):
    def call_of(self, rel: str, call: list):
        return self.L._call(rel, call)

    def ctor(self, cls: tuple) -> tuple | None:
        return self.L._member(cls, "constructor")

    def class_object(self, rel: str, rec: list) -> bool:
        return rec[1] == "n" and not self.L._typed(rel, rec[0], rec[2])[0]

    def escape_ok(self, rel: str, call: list) -> bool:
        from .ts_symbols import JS_GLOBALS

        return not (call[1] in ("n", "a") and call[2] in JS_GLOBALS and not self._bound(rel, call))

    def _bound(self, rel: str, call: list) -> bool:
        return call[2] in self.L._table(rel)[0]

    def target(self, rel: str, rec: list) -> tuple | None:
        L, scope, form, x, y = self.L, rec[0], rec[1], rec[2], rec[3]
        if form == "s":
            got = L._member(("sym", rel, x), y)
        else:
            found, ref, home = L._typed(rel, scope, x)
            cls = None
            if found:
                cls = L._class(rel, home, ref, 0) if ref else None
            elif self.owner(rel, scope, x):
                return None
            else:
                cls = L._name(rel, scope, x)
            got = cls if form == "n" else L._member(cls, y)
        return got if isinstance(got, tuple) and got[0] == "sym" else None


def link(linker, out: Symbols, ext: str) -> None:
    TsFlow(linker, out, ext).run()
