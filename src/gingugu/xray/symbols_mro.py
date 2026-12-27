"""Class hierarchy and field types for the symbol linker: what ``self.m()`` means
when ``m`` is inherited, and what ``ctx.store.delete()`` calls.

``symbols_walk`` records each class's ``bases`` and every typed field (a class-body
``f: T``, a method's ``self.f = T(...)``). Here they become:

- ``mro(path, qual)``: the class, then each base resolved in the file that DECLARES
  the class (its own imports), depth-first and left to right, each class once,
  at most ``MAX_MRO`` of them - so a cycle or a hostile chain ends.
- ``member``: ``attr`` of a module (a top-level def) or of a class, found along the
  MRO, so an override wins and an inherited method is found.
- ``field`` / ``through``: the class of a typed field (first record along the MRO)
  and the method of that class. A field nothing types is never guessed.
"""

from __future__ import annotations

from collections.abc import Callable

MODULE = "<module>"
MAX_MRO = 16
Target = tuple  # ("sym", path, qual) or ("mod", path)


class Hierarchy:
    def __init__(
        self,
        raws: dict[str, dict],
        defs: Callable[[str], dict],
        cls_of: Callable,
        export: Callable[[str, str], tuple | None],
    ) -> None:
        """``defs(path)`` gives a file's definitions, ``cls_of(path, scope, rec, binds)``
        the linker's class lookup for a type-shaped record, ``export(path, name)`` what
        a module exposes as ``name`` (its own def, else a followed re-export)."""
        self._defs, self._cls_of, self._export = defs, cls_of, export
        self.binds = {rel: {b[1]: b for b in raw["binds"]} for rel, raw in raws.items()}
        self.types = {rel: {(t[0], t[1]): t for t in raw["types"]} for rel, raw in raws.items()}
        self._bases: dict[tuple[str, str], list[list]] = {}
        for rel, raw in raws.items():
            for b in raw.get("bases", ()):
                self._bases.setdefault((rel, b[0]), []).append(b)
        self._mro: dict[tuple[str, str], list[tuple[str, str]]] = {}

    def bases_of(self, path: str, qual: str) -> list[list]:
        """The base records ``[class, form, x, y]`` the walk made for a class."""
        return self._bases.get((path, qual), [])

    def _parents(self, path: str, qual: str) -> list[tuple[str, str]]:
        scope = qual.rpartition(".")[0] or MODULE  # a base is read where the class sits
        found = []
        for b in self._bases.get((path, qual), ()):
            hit = self._cls_of(path, scope, [None, None, b[1], b[2], b[3]], self.binds[path])
            if hit is not None:
                found.append((hit[1], hit[2]))
        return found

    def parents(self, path: str, qual: str) -> list[tuple[str, str]]:
        """The repo classes ``qual`` names as bases, in order."""
        return self._parents(path, qual)

    def mro(self, path: str, qual: str) -> list[tuple[str, str]]:
        key = (path, qual)
        if key in self._mro:
            return self._mro[key]
        self._mro[key] = [key]  # a base that names this class again meets itself, not a loop
        out: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        todo = [key]
        while todo and len(out) < MAX_MRO:
            cur = todo.pop()
            if cur not in seen:
                seen.add(cur)
                out.append(cur)
                todo.extend(reversed(self._parents(*cur)))
        self._mro[key] = out
        return out

    def member(self, target: object, attr: str) -> Target | None:
        """``attr`` of a module (a top-level def) or of a class (a method, inherited too)."""
        if not isinstance(target, tuple):
            return None
        if target[0] == "mod":
            got = self._export(target[1], attr)
            return got if got is not None and got[0] == "sym" else None
        path, qual = target[1], target[2]
        if self._defs(path).get(qual, ("",))[0] != "class":
            return None
        for p, q in self.mro(path, qual):
            if f"{q}.{attr}" in self._defs(p):
                return ("sym", p, f"{q}.{attr}")
        return None

    def field(self, target: object, name: str) -> Target | None:
        """The class of field ``name`` of class ``target``: the first typed record along its MRO."""
        if not (isinstance(target, tuple) and target[0] == "sym"):
            return None
        for p, q in self.mro(target[1], target[2]):
            rec = self.types.get(p, {}).get((q, name))
            if rec is not None:
                return self._cls_of(p, q, rec, self.binds[p])
        return None

    def through(self, target: object, tail: str) -> Target | None:
        """``tail`` is ``field.method``: that method of the field's class."""
        name, _, meth = tail.partition(".")
        return self.member(self.field(target, name), meth)
