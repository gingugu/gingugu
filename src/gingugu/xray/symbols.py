"""The resolution half of the symbol graph: walk records from every file in, call edges out.

``symbols_walk`` records what one file says; this applies those records to the
whole repo through the same ``ModuleIndex`` the import graph uses. A call
resolves only through what static reading can prove:

- a definition in an enclosing scope (class bodies excepted, as in Python: a
  method's bare ``check()`` never means the class's ``check``);
- an import binding, to a module's top-level definition or a class's method;
- a variable whose class is named in scope - ``s = Store()``, ``s: Store``, a
  typed argument, ``with Store() as s`` - in its own scope or one enclosing it;
- ``self``/``cls`` inside a class, to that class's own methods.

**A lower bound, by construction.** Every call is counted as resolved,
external (a builtin or a third-party module) or unresolved, and an unresolved
call is never guessed at: an inherited method or an untyped value stays
unresolved. So a symbol's callers here are callers that certainly exist, and
the file blast radius stays the upper bound.
"""

from __future__ import annotations

import builtins
from collections import deque

from . import surface_link, symbols_ext, symbols_flow, symbols_sqlc, symbols_value
from .resolve import ModuleIndex, _from_base
from .symbols_const import Consts
from .symbols_model import Def, Entry, Key, Symbols, from_json, to_json  # noqa: F401
from .symbols_mro import Hierarchy
from .symbols_origin import origin
from .validate import is_valid_path

MODULE = "<module>"
_BUILTINS = frozenset(dir(builtins))
_EXT = "external"
MAX_REEXPORT = 4


class _Linker:
    def __init__(self, raws: dict[str, dict], idx: ModuleIndex) -> None:
        self.idx = idx
        self.out = Symbols(
            defs={rel: {d[0]: (d[1], d[2], d[3]) for d in raw["defs"]} for rel, raw in raws.items()}
        )
        self.raws = raws
        self.h = Hierarchy(raws, self._defs, self._class, self._export)
        self.consts = Consts(raws, self.h.binds, idx)
        self.ext = symbols_ext.ExtTypes(self)  # typed external receivers (ORM sinks)

    def _defs(self, path: str) -> dict[str, Def]:
        return self.out.defs.get(path, {})

    def _scopes(self, rel: str, caller: str) -> list[str]:
        """Where a name used in ``caller`` is looked up, innermost first. A class
        body above the caller is not a scope for it; the caller itself always is."""
        if caller == MODULE:
            return [""]
        defs, parts = self._defs(rel), caller.split(".")
        out = [caller]
        for i in range(len(parts) - 1, 0, -1):
            outer = ".".join(parts[:i])
            if defs.get(outer, ("class",))[0] != "class":
                out.append(outer)
        return out + [""]

    def _export(self, path: str, name: str, depth: int = 0) -> tuple | None:
        """What module ``path`` exposes as ``name``: its own definition (which always
        wins), else a from-import it re-exports, followed at most MAX_REEXPORT modules
        deep (which also ends a cycle). ``import *`` is not followed."""
        if name in self._defs(path):
            return ("sym", path, name)
        bind = self.h.binds.get(path, {}).get(name)
        if bind is None or depth >= MAX_REEXPORT:
            return None
        got = self._bound(path, bind, depth + 1)
        return got if isinstance(got, tuple) else None

    def _bound(self, rel: str, bind: list, depth: int = 0) -> tuple | str | None:
        """("mod", path) or ("sym", path, qual) for an import binding; _EXT or None."""
        idx = self.idx.view(rel)  # the file's own source root wins
        if bind[0] == "i":
            dotted = bind[2]
            if dotted.split(".")[0] not in idx.tops:
                return _EXT
            path = idx.names.get(dotted)
            return ("mod", path) if path else None
        level, module, name = bind[2], bind[3], bind[4]
        base = _from_base(level, module, rel, idx)
        if base is None:
            return None
        if level == 0 and base.split(".")[0] not in idx.tops:
            return _EXT
        sub = f"{base}.{name}" if base else name
        if sub in idx.names:
            return ("mod", idx.names[sub])
        home = idx.names.get(base)
        return self._export(home, name, depth) if home is not None else None

    def _name(self, rel: str, caller: str, name: str, binds: dict) -> tuple | str | None:
        defs = self._defs(rel)
        for scope in self._scopes(rel, caller):
            qual = f"{scope}.{name}" if scope else name
            if qual in defs:
                return ("sym", rel, qual)
        if name in binds:
            return self._bound(rel, binds[name])
        return _EXT if name in _BUILTINS else None

    def _class(self, rel: str, scope: str, rec: list, binds: dict) -> tuple | None:
        """The class a type record names, as ("sym", path, qual), else None."""
        form, x, y = rec[2], rec[3], rec[4]
        target = self._name(rel, scope, x, binds)
        if form == "o":  # v = Model.objects.get(...): an instance of the Django model
            return target if self.ext.getter(target, y) else None
        if form == "a":
            target = self.h.member(target, y)
        if isinstance(target, tuple) and target[0] == "sym":
            if self._defs(target[1])[target[2]][0] == "class":
                return target
        return None

    def _typed(self, rel: str, caller: str, var: str, types: dict, binds: dict):
        """(found, class) for ``var`` in ``caller`` or a scope enclosing it."""
        for scope in self._scopes(rel, caller):
            rec = types.get((scope or MODULE, var))
            if rec is not None:
                return True, self._class(rel, scope or MODULE, rec, binds)
        return False, None

    def _call(self, rel: str, rec: list, types: dict, binds: dict) -> tuple | str | None:
        caller, form, x, y = rec[0], rec[1], rec[2], rec[3]
        if form in ("s", "t"):  # self.m(), or self.f.m(): x is the class
            cls = ("sym", rel, x)
            return self.h.member(cls, y) if form == "s" else self.h.through(cls, y)
        if form == "n":
            target = self._name(rel, caller, x, binds)
            return target if target == _EXT or (target and target[0] == "sym") else None
        found, cls = self._typed(rel, caller, x, types, binds)
        if form == "f":  # x.f.m(): the class of x's field f; never guessed
            if found:
                return self.h.through(cls, y)
            return _EXT if self._name(rel, caller, x, binds) == _EXT else None
        if found:  # a variable shadows any import of the same name
            return self.h.member(cls, y)
        target = self._name(rel, caller, x, binds)
        return target if target == _EXT else self.h.member(target, y)

    @staticmethod
    def _ext_name(rec: list, binds: dict) -> str | None:
        """The dotted name an external call targets: ``subprocess.run``, ``open``."""
        form, x, y = rec[1], rec[2], rec[3]
        b = binds.get(x)
        if form in ("s", "t") or (b is None and x not in _BUILTINS):
            return None
        if b is None:
            base = x
        elif b[0] == "i":
            base = b[2]
        elif b[2] == 0:  # only an absolute import names a module outside the repo
            base = f"{b[3]}.{b[4]}" if b[3] else b[4]
        else:
            return None
        return base if form == "n" else f"{base}.{y}"

    def link(self) -> Symbols:
        out = self.out
        col = surface_link.Collector("python", out.defs)
        for rel, raw in self.raws.items():
            binds, types = self.h.binds[rel], self.h.types[rel]  # a name's last binding wins
            col.file(rel, raw)
            for rec in raw["calls"]:
                target = self._call(rel, rec, types, binds)
                node = target[1:] if isinstance(target, tuple) else None
                ext = self._ext_name(rec, binds) if target == _EXT else None
                if target is None and (ext := self.ext.name(rel, rec, types, binds)):
                    target = (
                        _EXT  # a method of a typed external class: an ORM sink, counted external
                    )
                col.call(rel, rec, node, ext)
                if target == _EXT:
                    out.external += 1
                elif target is None:
                    out.unresolved += 1
                else:
                    out.resolved += 1
                    key = (rel, rec[0], target[1], target[2])
                    if (key[0], key[1]) != (key[2], key[3]):
                        out.edges[key] = out.edges.get(key, 0) + 1

            def resolve(r: list, rel=rel, types=types, binds=binds):
                t = self._call(rel, r, types, binds)
                return t[1:] if isinstance(t, tuple) and t[0] == "sym" else None

            value = symbols_value.make(
                rel, raw, binds, self._bound, self.idx.view(rel), lambda p, n: origin(self, p, n)
            )
            col.close(rel, resolve, value, self.consts.of(rel))
        col.finish()
        symbols_flow.link(self, out, _EXT)
        out.sinks, out.entries = col.sinks, col.entries
        out.sqlc = symbols_sqlc.link(self)
        return out


def link(raws: dict[str, dict], idx: ModuleIndex) -> Symbols:
    """Resolve every file's ``symbols_walk`` records (path -> raw) against ``idx``."""
    return _Linker(raws, idx).link()


def merge(a: Symbols, b: Symbols) -> Symbols:
    """Two languages' graphs as one. Their files are disjoint (one adapter per
    extension), so defs and edges never collide; counts add. A file whose name the
    brain would refuse leaves ``b``'s graph here, as it leaves the import graph:
    its name is rendered to the agent, and the cache form refuses it."""
    return Symbols(
        defs={**a.defs, **{p: d for p, d in b.defs.items() if is_valid_path(p)}},
        edges={
            **a.edges,
            **{k: n for k, n in b.edges.items() if is_valid_path(k[0]) and is_valid_path(k[2])},
        },
        resolved=a.resolved + b.resolved,
        external=a.external + b.external,
        unresolved=a.unresolved + b.unresolved,
        sinks=a.sinks + [s for s in b.sinks if is_valid_path(s[0])],
        entries=a.entries + [e for e in b.entries if surface_link.placeable(e)],
        refs={
            **a.refs,
            **{k: n for k, n in b.refs.items() if is_valid_path(k[0]) and is_valid_path(k[2])},
        },
        flows={**a.flows, **{p: f for p, f in b.flows.items() if is_valid_path(p[0])}},
        pcalls={**a.pcalls, **{p: n for p, n in b.pcalls.items() if is_valid_path(p[0])}},
        escapes={**a.escapes, **{n: at for n, at in b.escapes.items() if is_valid_path(n[0])}},
        sqlc=a.sqlc + b.sqlc,
        failed=tuple(sorted({*a.failed, *b.failed})),
    )


def callers(sym: Symbols, path: str, qual: str, *, limit: int | None = None, offset: int = 0):
    """Who calls ``qual`` in ``path``, directly and transitively; None if unknown.
    A scope that uses it as a value counts, as does a def that calls a parameter it
    is passed as.

    ``limit``/``offset`` page the lists; totals and ``reach_files`` are whole."""
    found = sym.defs.get(path, {}).get(qual)
    if found is None:
        return None
    rev: dict[tuple[str, str], dict[tuple[str, str], int]] = {}
    for (sp, sq, dp, dq), sites in sym.edges.items():
        rev.setdefault((dp, dq), {})[(sp, sq)] = sites
    # A def used as a value is "called" by the scope that uses it, and by whatever
    # calls the parameter it is bound to (context-free: any binding of that parameter).
    for (sp, sq, dp, dq), uses in sym.refs.items():
        rev.setdefault((dp, dq), {}).setdefault((sp, sq), uses)
    for param, bound in sym.flows.items():
        for *_, vp, vq in bound:
            for caller in sym.pcalls.get(param, ()):
                rev.setdefault((vp, vq), {}).setdefault(caller, 1)
    seed = (path, qual)
    hops = {seed: 0}
    queue = deque([seed])
    while queue:
        node = queue.popleft()
        for src in rev.get(node, ()):
            if src not in hops:
                hops[src] = hops[node] + 1
                queue.append(src)
    direct = sorted(rev.get(seed, {}).items())
    reach = sorted((n for n in hops if n != seed), key=lambda n: (hops[n], n))
    end = None if limit is None else offset + limit
    return {
        "path": path,
        "symbol": qual,
        "kind": found[0],
        "line": found[1],
        "end": found[2],
        "direct": [{"path": p, "symbol": q, "sites": s} for (p, q), s in direct[offset:end]],
        "direct_total": len(direct),
        "reach": [{"path": p, "symbol": q, "hops": hops[(p, q)]} for p, q in reach[offset:end]],
        "reach_total": len(reach),
        "reach_files": sorted({p for p, _ in reach}),
    }


def enclosing(sym: Symbols, path: str, start: int, end: int) -> list[str]:
    """The innermost definitions in ``path`` that lines ``start``-``end`` touch."""
    defs = sym.defs.get(path, {})
    hit = sorted(q for q, (_, line, last) in defs.items() if line <= end and last >= start)
    # "." sorts below every identifier character, so a definition's descendants
    # follow it directly: one look at the next name, not a scan of all of them.
    inner = [
        q for i, q in enumerate(hit) if i + 1 == len(hit) or not hit[i + 1].startswith(q + ".")
    ]
    return sorted(inner, key=lambda q: (defs[q][1], q))


def label(qual: str, cap: int = 120) -> str:
    """A qualified name as the agent reads it: identifiers only, but of any length."""
    return qual if len(qual) <= cap else qual[: cap - 3] + "..."
