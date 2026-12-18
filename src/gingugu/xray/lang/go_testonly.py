"""Go interface dispatch skips an implementer only tests build.

``go_dispatch`` links a call on a repo interface to every type that implements it. A type
that exists to be a test double (``mockMemStore`` in a production file, built only by
``NewMockMemStore``, which only ``*_test.go`` calls) is no implementer production code can
run. A type is **test-only** when it has constructions - a composite literal ``T{}`` or
``&T{}`` (``lits``; ``var _ I = (*T)(nil)`` is a conversion, a compile-time assertion, not a
construction) - and every one sits in a scope that is not live. A scope is live when it
is package-level code of a non-test file, ``main`` or ``init``, a route handler, or has a
caller (a call, a use as a value, an interface dispatch) in a non-test file. A type with no
construction at all is kept: nothing says how it is made.

Run after the whole graph is linked (callers are only complete then): it deletes the
``virtual`` edges to a test-only type's methods. TypeScript's dispatch has no such pass:
no test covers it.
"""

from __future__ import annotations

from ..symbols_model import Symbols
from ..symbols_walk import MODULE


def _is_test(rel: str) -> bool:
    return rel.endswith("_test.go")


class TestOnly:
    __test__ = False  # not a pytest class

    def __init__(self, linker) -> None:
        self.L = linker
        self.built: dict[tuple, list[tuple[str, str]]] = {}  # type -> [(file, scope)]
        for rel, raw in linker.raws.items():
            for scope, qualifier, name in raw.get("lits", ()):
                ty = linker._named(rel, linker.key[rel], qualifier, name)
                if isinstance(ty, tuple):
                    self.built.setdefault(ty, []).append((rel, scope))

    @staticmethod
    def _callers(out: Symbols) -> dict[tuple[str, str], set[str]]:
        """Definition -> the files that call it, use it as a value or dispatch to it."""
        seen: dict[tuple[str, str], set[str]] = {}
        for edges in (out.edges, out.refs, out.virtual):
            for sp, sq, dp, dq in edges:
                if (sp, sq) != (dp, dq):
                    seen.setdefault((dp, dq), set()).add(sp)
        return seen

    def _types(self, out: Symbols) -> set[tuple]:
        """The (package, name) of each test-only type."""
        called = self._callers(out)
        handlers = {n for e in out.entries for n in (*e.nodes, (e.path, e.handler))}

        def live(rel: str, scope: str) -> bool:
            if _is_test(rel):
                return False
            if scope == MODULE or scope in ("main", "init") or (rel, scope) in handlers:
                return True
            return any(not _is_test(p) for p in called.get((rel, scope), ()))

        return {
            ty
            for ty, sites in self.built.items()
            if not any(live(rel, scope) for rel, scope in sites)
        }

    def prune(self, out: Symbols) -> None:
        """Drop the dispatch edges to the methods of a test-only type."""
        only = self._types(out) if out.virtual else set()
        if not only:
            return
        for key in [k for k in out.virtual if self._owner(k) in only]:
            del out.virtual[key]

    def _owner(self, key: tuple) -> tuple | None:
        """The (package, type) that defines the method an edge ``key`` ends in."""
        dst, qual = key[2], key[3]
        if dst not in self.L.key:
            return None
        return self.L.key[dst], qual.partition(".")[0]
