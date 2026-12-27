"""Value use for the Python linker: what ``symbols_refs`` records, resolved.

``symbols.link`` resolves calls into ``edges``. This resolves the other records the
walk keeps, into four more maps on ``Symbols`` (``edges`` stay calls only):

- ``refs``: scope -> the def it uses as a value (a callback, a dict of handlers, a
  returned closure), resolved like a call of the same form. A variable typed to a
  class resolves to that class. A non-def or an external makes none.
- ``flows``: at a call site of ``fn``, a ref that resolves to a repo def is bound to
  the parameter it lands on (a class call lands on its ``__init__``).
- ``pcalls``: the defs (the one that owns the parameter, or one nested in it, lambdas
  counting as their enclosing def) that call that parameter.
- ``escapes``: a class whose value, or an instance of it, is an argument of an
  external call - the first production site (a call in a test file is the test runner,
  not a library). It feeds ``unused`` only. When the class OBJECT is the argument
  (``Server(addr, Handler)``) the library instantiates it and calls its methods, so the
  scope that hands it over gets a ``refs`` edge to every method the class defines; an
  instance handed over (``register(obj)``) reaches nothing.
"""

from __future__ import annotations

import builtins

from .symbols_model import Symbols

MODULE = "<module>"
_BUILTINS = frozenset(dir(builtins))
_BUILDERS = frozenset({"select", "insert", "update", "delete", "relationship", "aliased"})


class FlowBase:
    """The linker half every language shares; a language's subclass says how its
    refs and call sites resolve (``target``, ``call_of``) and what a class call is
    (``ctor``, ``skip``). ``self.L`` is that language's linker (``raws``, ``_defs``)."""

    def __init__(self, linker, out: Symbols, ext: str) -> None:
        self.L, self.out, self.ext = linker, out, ext
        self.params = {
            (rel, q): names for rel, raw in linker.raws.items() for q, names in raw["params"]
        }

    # --- what a language supplies -----------------------------------------------------

    def begin(self, rel: str) -> None:
        """Called before each file's records are read."""

    def target(self, rel: str, rec: list) -> tuple | None:
        """The def a ref names, as ("sym", path, qual), else None."""
        raise NotImplementedError

    def call_of(self, rel: str, call: list):
        """What a call record resolves to: ("sym", path, qual), the ``ext`` marker, or None."""
        raise NotImplementedError

    def ctor(self, cls: tuple) -> tuple | None:
        """The def a call of class ``cls`` runs (its initialiser), else None."""
        return None

    def skip(self, rel: str, site: list, fn: tuple, call: tuple) -> int:
        """How many leading parameters of ``fn`` a call at ``site`` does not pass."""
        return 0

    def escape_ok(self, rel: str, call: list) -> bool:
        """Whether an external call record can be handed a value it then calls."""
        return True

    def class_object(self, rel: str, rec: list) -> bool:
        """Whether a ref names a class itself (not a variable holding an instance)."""
        return False

    def owner(self, rel: str, scope: str, name: str) -> str | None:
        """The def whose parameter ``name`` is, as seen from ``scope``; None when a
        local def of that name comes first or no enclosing def has it."""
        if scope == MODULE:
            return None
        defs = self.L._defs(rel)
        for sc in self.L._scopes(rel, scope):
            if sc and name in self.params.get((rel, sc), ()):
                return sc
            if f"{sc}.{name}" in defs:
                return None
        return None

    # --- shared -----------------------------------------------------------------------

    def _bind(self, rel: str, raw: dict, rec: list, call: tuple, val: tuple) -> bool:
        """Record ``val`` as the value a call site passes as the parameter ``rec`` lands on;
        whether it landed on one."""
        fn = call
        if self.out.defs[call[1]][call[2]][0] == "class":
            fn = self.ctor(call)
            if fn is None:
                return False
        names = self.params.get((fn[1], fn[2]))
        if not names:
            return False
        site = raw["calls"][rec[6]]
        skip = self.skip(rel, site, fn, call)
        pos = rec[7]
        if pos >= 0:
            param = names[pos + skip] if pos + skip < len(names) else None
        else:
            param = rec[8] if rec[8] in names else None
        if param is not None:
            row = (rel, site[0], site[4], val[1], val[2])
            rows = self.out.flows.setdefault((fn[1], fn[2], param), [])
            if row not in rows:
                rows.append(row)
        return param is not None

    def extra(self, rel: str, raw: dict) -> None:
        """Called once per file after its refs are linked (the language's own records)."""

    def run(self) -> None:
        L, out = self.L, self.out
        for rel, raw in L.raws.items():
            self.begin(rel)
            for rec in raw["calls"]:
                owner = self.owner(rel, rec[0], rec[2]) if rec[1] == "n" else None
                if owner:
                    hit = out.pcalls.setdefault((rel, owner, rec[2]), [])
                    if (rel, rec[0]) not in hit:
                        hit.append((rel, rec[0]))
            site_target: dict[int, object] = {}
            for rec in raw["refs"]:
                val = self.target(rel, rec)
                if val is None:
                    continue
                call, bound = None, False
                if rec[6] >= 0:
                    if rec[6] not in site_target:
                        site_target[rec[6]] = self.call_of(rel, raw["calls"][rec[6]])
                    call = site_target[rec[6]]
                if isinstance(call, tuple) and call[0] == "sym" and rec[5] != "new":
                    # the binder is not the caller: reach follows the parameter (pcalls)
                    bound = self._bind(rel, raw, rec, call, val)
                if rec[5] != "new" and (rel, rec[0]) != (val[1], val[2]):
                    key = (rel, rec[0], val[1], val[2])
                    out.refs[key] = out.refs.get(key, 0) + 1
                    if bound:  # still a use for ``unused``, but no path for reach
                        out.mapped[key] = out.mapped.get(key, 0) + 1
                if call == self.ext and rec[5] in ("arg", "new"):
                    if self.escape_ok(rel, raw["calls"][rec[6]]):
                        self._escape(rel, raw["calls"][rec[6]], val, rec)
            self.extra(rel, raw)

    def _escape(self, rel: str, call: list, val: tuple, rec: list) -> None:
        from .lang import is_test  # lang imports the model, which imports us

        if self.out.defs[val[1]][val[2]][0] != "class" or is_test(rel):
            return
        at = (rel, call[4])
        key = (val[1], val[2])
        if key not in self.out.escapes or at < self.out.escapes[key]:
            self.out.escapes[key] = at
        if rec[5] == "arg" and self.class_object(rel, rec):
            self._methods(rel, rec[0], key)

    def _methods(self, rel: str, scope: str, cls: tuple) -> None:
        """The library instantiates the class a scope hands it and calls its methods."""
        path, name = cls
        for qual, (kind, _, _) in self.out.defs.get(path, {}).items():
            if kind == "method" and qual.rpartition(".")[0] == name:
                key = (rel, scope, path, qual)
                self.out.refs[key] = self.out.refs.get(key, 0) + 1


class Flow(FlowBase):
    """Python: refs resolve like calls of the same form; a class call runs ``__init__``."""

    def begin(self, rel: str) -> None:
        self.binds, self.types = self.L.h.binds[rel], self.L.h.types[rel]

    def extra(self, rel: str, raw: dict) -> None:
        from . import symbols_stored  # imports the model, as we do

        symbols_stored.link(rel, raw, self.params, self.out)

    def call_of(self, rel: str, call: list):
        return self.L._call(rel, call, self.types, self.binds)

    def ctor(self, cls: tuple) -> tuple | None:
        return self.L.h.member(cls, "__init__")

    def class_object(self, rel: str, rec: list) -> bool:
        return (
            rec[1] in ("n", "a")
            and not self.L._typed(rel, rec[0], rec[2], self.types, self.binds)[0]
        )

    def escape_ok(self, rel: str, call: list) -> bool:
        name = call[3] if call[1] == "a" else call[2]
        if call[1] == "n" and call[2] in _BUILTINS:
            return False  # isinstance(x, C): nothing to call
        return name not in _BUILDERS  # select(C): the ORM reads the class, never runs it

    def skip(self, rel: str, site: list, fn: tuple, call: tuple) -> int:
        if fn is not call:
            return 1  # an __init__'s self
        names = self.params[(fn[1], fn[2])]
        if names[0] in ("self", "cls") and self.out.defs[fn[1]][fn[2]][0] == "method":
            typed = self.L._typed(rel, site[0], site[2], self.types, self.binds)[0]
            return 1 if site[1] != "a" or typed or names[0] == "cls" else 0
        return 0

    def target(self, rel: str, rec: list) -> tuple | None:
        L, scope, form, x, y = self.L, rec[0], rec[1], rec[2], rec[3]
        types, binds = self.types, self.binds
        if form == "s":
            return L.h.member(("sym", rel, x), y)
        found, cls = L._typed(rel, scope, x, types, binds)
        if form == "n":
            if found:
                return cls
            if self.owner(rel, scope, x):
                return None
            got = L._name(rel, scope, x, binds)
            return got if isinstance(got, tuple) and got[0] == "sym" else None
        if found:
            return L.h.member(cls, y)
        if self.owner(rel, scope, x):
            return None
        return L.h.member(L._name(rel, scope, x, binds), y)


def link(linker, out: Symbols, ext: str) -> None:
    Flow(linker, out, ext).run()
