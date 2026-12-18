"""Go interface dispatch: a call on a repo interface reaches the repo types that implement it.

A type implements ``I`` when its method set - the methods declared on ``T`` or ``*T`` in
the repo - holds every method of ``I`` (embedded interfaces flattened in) with the same
name and parameter count. Methods promoted through an embedded struct count (``go_promote``).
An interface that embeds one from outside the repo, or holds a type set, has no method
set to match and links nothing, as does one with no methods.

Types are matched through an index of method name to types, rarest name first, so the work
is linear in the methods, not interfaces times types. ``symbols_virtual`` records the links.
"""

from __future__ import annotations

from ..symbols_model import Node
from .go_promote import Promotion

MAX_EMBED = 8  # how deep interfaces embed interfaces


class GoDispatch:
    def __init__(self, linker) -> None:
        self.L = linker
        self.ifaces: dict[tuple, tuple | None] = (
            {}
        )  # (package, name) -> record; None: declared twice
        self.sets: dict[tuple, dict[str, int]] = {}  # (package, type) -> method -> arity
        self.by_name: dict[str, list[tuple]] = {}
        for rel, raw in linker.raws.items():
            pkg = linker.key[rel]
            for name, methods, embeds, is_open in raw.get("ifaces", ()):
                ident = (pkg, name)
                self.ifaces[ident] = (
                    None if ident in self.ifaces else (rel, methods, embeds, is_open)
                )
            for qual, n in raw.get("arities", ()):
                typ, _, meth = qual.partition(".")
                if meth not in self.sets.get((pkg, typ), ()):
                    self.by_name.setdefault(meth, []).append((pkg, typ))
                self.sets.setdefault((pkg, typ), {})[meth] = n
        self._flat: dict[tuple, dict[str, int] | None] = {}
        self._impl: dict[tuple, list[tuple]] = {}
        self.prom = Promotion(linker, self.sets, self._flatten)
        for ty, gained in self.prom.gained.items():  # a struct has what it embeds
            have = self.sets.setdefault(ty, {})
            for meth, (n, _) in gained.items():
                have[meth] = n
                self.by_name.setdefault(meth, []).append(ty)

    def _flatten(self, iface: tuple, depth: int = 0) -> dict[str, int] | None:
        """The whole method set of ``iface`` (package, name), or None when it cannot be known."""
        if iface in self._flat:
            return self._flat[iface]
        rec = self.ifaces.get(iface)
        self._flat[iface] = None  # a cycle of embeddings ends here
        if rec is None or rec[3] or depth > MAX_EMBED:
            return None
        rel, methods, embeds, _ = rec
        out = {m: n for m, n in methods}
        for qualifier, name in embeds:
            ty = self.L._named(rel, iface[0], qualifier, name)
            inner = self._flatten(ty, depth + 1) if isinstance(ty, tuple) else None
            if inner is None:
                return None
            out.update(inner)
        self._flat[iface] = out
        return out

    def implementers(self, iface: tuple) -> list[tuple]:
        """The repo types (package, name) whose method set holds ``iface``'s."""
        if iface not in self._impl:
            want = self._flatten(iface)
            found: list[tuple] = []
            if want:
                rare = min(want, key=lambda m: len(self.by_name.get(m, ())))
                for cand in self.by_name.get(rare, ()):
                    have = self.sets[cand]
                    if all(have.get(m) == n for m, n in want.items()):
                        found.append(cand)
            self._impl[iface] = found
        return self._impl[iface]

    def dispatch(self, ty: object, meth: str) -> list[Node] | None:
        """The implementing methods of ``meth`` on interface ``ty``; None when ``ty`` is no
        repo interface with that method (the call is not an interface call)."""
        if not isinstance(ty, tuple) or self.ifaces.get(ty) is None:
            return None
        if meth not in (self._flatten(ty) or ()):
            return None
        out: list[Node] = []
        for impl in self.implementers(ty):
            if node := self.method(impl, meth):
                out.append(node)
        return out

    def call(self, rel: str, rec: list) -> list[Node] | None:
        """``x.m()`` on a variable typed as a repo interface."""
        return self.dispatch(self.L._recv_type(rel, rec), rec[3]) if rec[1] == "a" else None

    def method(self, ty: tuple, meth: str) -> Node | None:
        """The def of ``ty.meth``: declared on ``ty``, else promoted from an embedded type."""
        found = self.L._find(ty[0], f"{ty[1]}.{meth}")
        if found is None and (owner := self.prom.owner(ty, meth)) is not None:
            ty = owner
            found = self.L._find(ty[0], f"{ty[1]}.{meth}")
        return (found[1], f"{ty[1]}.{meth}") if found else None

    def _field(self, rel: str, rec: list) -> tuple[object, str] | None:
        """``x.f.m()``: the type of field ``f`` of ``x``'s struct, and ``m``."""
        field, _, meth = rec[3].partition(".")
        recv = self.L.orm._recv(rel, rec[0], rec[2])
        if recv is None or recv[0] != "sym":
            return None
        at = (recv[1], recv[2], field)
        got = self.L.orm.fields.get(at) or self.prom.fields.get(at)
        if got is None:
            return None
        return self.L._named(got[0], self.L.key[got[0]], got[1], got[2]), meth

    def chain(self, rel: str, rec: list) -> list[Node] | None:
        """``x.f.m()``: ``f`` a field of ``x``'s struct, typed as a repo interface."""
        got = self._field(rel, rec)
        return self.dispatch(*got) if got else None

    def concrete(self, rel: str, rec: list) -> Node | None:
        """``x.f.m()``: ``f`` a field typed as a repo struct - a plain call to its method."""
        got = self._field(rel, rec)
        if got is None or not isinstance(got[0], tuple) or self.ifaces.get(got[0]) is not None:
            return None
        return self.method(got[0], got[1])
