"""Go method promotion: a struct has the methods of the structs and interfaces it embeds.

The walk records ``embeds`` - ``[struct, qualifier, name]`` for each embedded field
(``api.Unimplemented``, ``*Base``). The linker (``Promotion``) resolves them, to Go's
rules: a method declared on the outer type wins; otherwise the shallowest embedded type
that has it provides it, and two at the same depth cancel (ambiguous, so not promoted).
Depth is capped at ``MAX_DEPTH``. Two uses: the method sets ``go_dispatch`` matches an
interface against, and ``outer.Promoted()`` resolving to the embedded type's method.
"""

from __future__ import annotations

from collections.abc import Callable

from .go_symbols_iface import MAX_RECS, ident
from .go_symbols_types import base_type, txt

MAX_DEPTH = 4


def embeds(spec) -> list[list]:
    """The ``embeds`` records of a ``type X struct {...}`` spec node."""
    name, body = txt(spec.child_by_field_name("name")), spec.child_by_field_name("type")
    if body is None or body.type != "struct_type" or not ident(name):
        return []
    out: list[list] = []
    for lst in body.named_children:
        for fd in lst.named_children if lst.type == "field_declaration_list" else ():
            named = bool(fd.children_by_field_name("name"))
            bt = None if named else base_type(fd.child_by_field_name("type"))
            rec = [name, *bt] if bt else None
            if rec is not None and is_embed(rec):
                out.append(rec)
    return out[:MAX_RECS]


def is_embed(r: object) -> bool:
    return isinstance(r, list) and len(r) == 3 and ident(r[0]) and ident(r[1], True) and ident(r[2])


class Promotion:
    """What each embedding struct gains: ``gained[type][method] = (arity, owner type)``."""

    def __init__(
        self,
        linker,
        own: dict[tuple, dict[str, int]],
        flat: Callable[[tuple], dict[str, int] | None],
    ) -> None:
        self.L, self.own, self.flat = linker, own, flat
        self.embeds: dict[tuple, list[tuple]] = {}  # (package, struct) -> embedded fields
        self.fields: dict[tuple, tuple[str, str, str]] = {}  # (package, struct, name) -> type
        self.gained: dict[tuple, dict[str, tuple[int, tuple]]] = {}
        for rel, raw in linker.raws.items():
            for struct, qualifier, name in raw.get("embeds", ()):
                pkg = linker.key[rel]
                self.embeds.setdefault((pkg, struct), []).append((rel, qualifier, name))
                self.fields.setdefault((pkg, struct, name), (rel, qualifier, name))
        for ty in self.embeds:
            got = self._gain(ty)
            if got:
                self.gained[ty] = got

    def _types(self, ty: tuple) -> list[tuple]:
        out = []
        for rel, qualifier, name in self.embeds.get(ty, ()):
            named = self.L._named(rel, self.L.key[rel], qualifier, name)
            if isinstance(named, tuple) and named not in out:
                out.append(named)
        return out

    def _methods(self, ty: tuple) -> dict[str, int]:
        """The methods ``ty`` itself declares, or an embedded interface's whole set."""
        return self.own.get(ty) or self.flat(ty) or {}

    def _gain(self, ty: tuple) -> dict[str, tuple[int, tuple]]:
        blocked = set(self.own.get(ty, ()))
        out: dict[str, tuple[int, tuple]] = {}
        seen, level = {ty}, [ty]
        for _ in range(MAX_DEPTH):
            nxt = list(dict.fromkeys(e for t in level for e in self._types(t) if e not in seen))
            have: dict[str, list[tuple[int, tuple]]] = {}
            for e in nxt:
                for m, n in self._methods(e).items():
                    have.setdefault(m, []).append((n, e))
            for m, hits in have.items():
                if m not in blocked:
                    if len(hits) == 1:
                        out[m] = hits[0]
                    blocked.add(m)  # shallower wins; a tie is ambiguous, so promoted by none
            seen.update(nxt)
            level = nxt
        return out

    def owner(self, ty: tuple, meth: str) -> tuple | None:
        """The embedded type whose method ``meth`` is promoted into ``ty``."""
        got = self.gained.get(ty, {}).get(meth)
        return got[1] if got else None
