"""Python interface dispatch: a call on an ABC or Protocol reaches its implementers.

An interface is a repo class with an ``abc.ABC`` or ``typing.Protocol`` base of its own.
Its implementers are the repo classes below it (any depth, through ``bases``) that
define the method; a Protocol also matches structurally - every repo class that
defines every (non-dunder) method the Protocol declares, whatever it inherits from.
A class that is itself an interface is never an implementer. ``symbols_virtual``
records the links, apart from call edges.
"""

from __future__ import annotations

from collections import defaultdict, deque

from .symbols_model import Node

MODULE = "<module>"
ABC_BASES = frozenset({"abc.ABC", "abc.ABCMeta"})
PROTOCOL_BASES = frozenset({"typing.Protocol", "typing_extensions.Protocol"})
MAX_DESCENDANTS = 512


class Dispatch:
    def __init__(self, linker) -> None:
        self.L = linker
        self.kind: dict[tuple[str, str], str] = {}  # interface class -> "abc" | "protocol"
        self.children: dict[tuple[str, str], list[tuple[str, str]]] = {}
        self.by_name: dict[str, list[tuple[str, str]]] = {}  # method -> classes defining it
        self._sig: dict[tuple[str, str], list[str]] = {}  # def -> parameter names, self/cls dropped
        self._ann: defaultdict[tuple[str, str], dict[str, str]] = defaultdict(dict)
        for rel, raw in linker.raws.items():
            for qual, names in raw["params"]:
                drop = bool(names) and names[0] in ("self", "cls")
                self._sig[(rel, qual)] = names[1:] if drop else names
            for scope, var, form, x, y in raw["types"]:  # a parameter's annotation, last name
                if var in self._sig.get((rel, scope), ()):
                    self._ann[(rel, scope)][var] = y if form == "a" else x
        h = linker.h
        for path, defs in linker.out.defs.items():
            for qual, (kind, *_) in defs.items():
                if kind == "method":
                    owner = qual.rpartition(".")[0]
                    if defs.get(owner, ("",))[0] == "class":
                        self.by_name.setdefault(qual.rpartition(".")[2], []).append((path, owner))
                elif kind == "class":
                    self._index(path, qual, h)

    def _index(self, path: str, qual: str, h) -> None:
        for base in h.bases_of(path, qual):
            name = self.L.ext._ext_base(path, qual, base)
            if name in ABC_BASES or name in PROTOCOL_BASES:
                self.kind[(path, qual)] = "protocol" if name in PROTOCOL_BASES else "abc"
        for parent in h.parents(path, qual):
            self.children.setdefault(parent, []).append((path, qual))

    def _below(self, cls: tuple[str, str]) -> list[tuple[str, str]]:
        seen, queue = {cls}, deque([cls])
        while queue and len(seen) <= MAX_DESCENDANTS:
            for child in self.children.get(queue.popleft(), ()):
                if child not in seen:
                    seen.add(child)
                    queue.append(child)
        seen.discard(cls)
        return sorted(seen)

    def _protocol(self, cls: tuple[str, str]) -> list[tuple[str, str]]:
        """Repo classes defining every method ``cls`` declares itself: subclasses whatever the
        signature, others with the same parameter names, never a class in a test file."""
        defs = self.L._defs(cls[0])
        want = [
            q.rpartition(".")[2]
            for q, d in defs.items()
            if d[0] == "method" and q.rpartition(".")[0] == cls[1] and not q.endswith("__")
        ]
        if not want:
            return []
        rare = min(want, key=lambda m: len(self.by_name.get(m, ())))
        from .lang import is_test  # lazy: lang imports this module's package

        subs = set(self._below(cls))
        found = []
        for cand in self.by_name.get(rare, ()):
            if cand == cls or is_test(cand[0]):
                continue
            if all(self.L.h.member(("sym", *cand), m) for m in want) and (
                cand in subs or self._same_params(cls, cand, want)
            ):
                found.append(cand)
        return found

    def _same_params(self, cls: tuple[str, str], cand: tuple[str, str], want: list[str]) -> bool:
        """``cand`` takes the same parameter names, in order, as ``cls`` for every method, and
        where ``cls`` annotates one, the same annotation (last dotted name) or none."""
        for m in want:
            got = self.L.h.member(("sym", *cand), m)
            mine = (cls[0], f"{cls[1]}.{m}")
            if got is None or self._sig.get((got[1], got[2]), []) != self._sig.get(mine, []):
                return False
            theirs = self._ann.get((got[1], got[2]), {})
            if any(theirs.get(p, a) != a for p, a in self._ann.get(mine, {}).items()):
                return False
        return True

    def implementers(self, cls: tuple[str, str]) -> list[tuple[str, str]]:
        found = self._below(cls)
        if self.kind[cls] == "protocol":
            found += self._protocol(cls)
        return [c for c in dict.fromkeys(found) if c not in self.kind]

    def dispatch(self, cls: object, meth: str) -> list[Node] | None:
        """The implementing methods of ``meth`` on ``cls``; None when ``cls`` is no repo
        interface."""
        if not (isinstance(cls, tuple) and cls[0] == "sym") or (cls[1], cls[2]) not in self.kind:
            return None
        iface = (cls[1], cls[2])
        own = (cls[1], f"{cls[2]}.{meth}")
        out: list[Node] = []
        for impl in self.implementers(iface):
            got = self.L.h.member(("sym", *impl), meth)
            if got is not None and (got[1], got[2]) != own:
                out.append((got[1], got[2]))
        return out

    def call(self, rel: str, rec: list, types: dict, binds: dict) -> list[Node] | None:
        """``x.m()``, ``x.f.m()`` or ``self.f.m()`` whose receiver is a repo interface."""
        if not self.kind or rec[1] not in ("a", "f", "t"):
            return None
        L, caller, form, x, y = self.L, rec[0], rec[1], rec[2], rec[3]
        if form == "a":
            found, cls = L._typed(rel, caller, x, types, binds)
            return self.dispatch(cls, y) if found else None
        base = ("sym", rel, x) if form == "t" else L._typed(rel, caller, x, types, binds)[1]
        field, _, meth = y.partition(".")
        return self.dispatch(L.h.field(base, field), meth)
