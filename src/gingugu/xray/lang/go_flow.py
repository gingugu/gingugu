"""Go value use, linked: the shared ``FlowBase`` with this language's resolution.

Same records and maps as ``symbols_flow`` makes for Python (``refs``, ``flows``,
``pcalls``, ``escapes``). What differs: a name is a function or type of the caller's
package (or ``pkg.F`` of an in-repo import), a variable typed to a named type
resolves to that type, there is no constructor and no ``self`` to skip, a parameter
is a parameter of the function the call sits in (a function literal opens no
scope), and a builtin hands the library nothing.
"""

from __future__ import annotations

from ..symbols_flow import FlowBase
from ..symbols_model import Symbols

MODULE = "<module>"


class GoFlow(FlowBase):
    def owner(self, rel: str, scope: str, name: str) -> str | None:
        return scope if scope != MODULE and name in self.params.get((rel, scope), ()) else None

    def call_of(self, rel: str, call: list):
        got = self.L._call(rel, call)
        return ("sym", *got) if isinstance(got, tuple) else (self.ext if got == self.ext else None)

    def escape_ok(self, rel: str, call: list) -> bool:
        from .go_symbols import _BUILTINS

        return not (call[1] == "n" and call[2] in _BUILTINS)

    def target(self, rel: str, rec: list) -> tuple | None:
        L, scope, form, x, y = self.L, rec[0], rec[1], rec[2], rec[3]
        pkg = L.key[rel]
        local = L.local[rel]
        if scope != MODULE and (scope, x) in local:
            # a local or parameter: its type, never a function of that name
            decl = local[(scope, x)]
            ty = L._of(rel, pkg, decl) if decl is not None else None
            if form == "a":
                member = L._member(ty, y)
                return ("sym", *member) if isinstance(member, tuple) else None
            found = L._find(ty[0], ty[1]) if isinstance(ty, tuple) else None
            return ("sym", found[1], ty[1]) if found else None
        if form == "n":
            found = L._find(pkg, x)
            return ("sym", found[1], x) if found else None
        path = L.imports[rel].get(x)
        if path is not None:
            home = L._package(rel, path)
            found = L._find(home, y) if isinstance(home, tuple) else None
            return ("sym", found[1], y) if found else None
        known, ty = L._package_var(pkg, x)
        member = L._member(ty, y) if known else None
        return ("sym", *member) if isinstance(member, tuple) else None


_TEMPLATES = frozenset({"html/template", "text/template"})


def _func_maps(linker, flow: GoFlow, out: Symbols) -> None:
    """A function that returns ``template.FuncMap`` holds the map of functions a template
    may call by name: its elements are used, but the library runs one only when a template
    names it, so they are ``out.mapped`` - no path for reach, still a use for ``unused``."""
    for rel, raw in linker.raws.items():
        scopes = {
            q
            for q, x, y in raw["results"]
            if y == "FuncMap" and linker.imports[rel].get(x) in _TEMPLATES
        }
        for rec in raw["refs"] if scopes else ():
            val = flow.target(rel, rec) if rec[0] in scopes and rec[5] == "elem" else None
            if val is not None and (rel, rec[0]) != (val[1], val[2]):
                key = (rel, rec[0], val[1], val[2])
                out.mapped[key] = out.mapped.get(key, 0) + 1


def link(linker, out: Symbols, ext: str) -> None:
    flow = GoFlow(linker, out, ext)
    flow.run()
    _func_maps(linker, flow, out)
