"""The linker half of SQL held in a module constant (walk records: ``sqlconst_walk``).

A constant's table uses are sinks of every definition that names it. The walk says where
each recorded constant (``sqlk``) is named (``sqlu``); here each name resolves - the same
module, ``from m import C`` (through re-exports), ``m.C`` - and becomes a row
``(const path, first line, last line, user path, user scope, user line)`` in
``Symbols.sqlc``; ``surface.db_sinks`` joins those to the table map. A use at module
level inside another constant (``Q2 = Q1 + " WHERE"``) makes ``Q2`` include ``Q1``, so
whoever names ``Q2`` names ``Q1``'s tables too.
"""

from __future__ import annotations

from collections import defaultdict

from .symbols_origin import origin

MODULE = "<module>"
MAX_ROWS = 20_000
_DEPTH = 6
Const = tuple[str, str]


def _target(linker, consts: dict, rel: str, form: str, x: str, y: str) -> Const | None:
    if form == "n":
        got = (rel, x) if x in consts.get(rel, {}) else origin(linker, rel, x)
        return got if got and got[1] in consts.get(got[0], {}) else None
    bind = linker.h.binds[rel].get(x)
    mod = linker._bound(rel, bind) if bind else None
    return (
        (mod[1], y)
        if isinstance(mod, tuple) and mod[0] == "mod" and y in consts.get(mod[1], {})
        else None
    )


def link(linker) -> list[tuple[str, int, int, str, str, int]]:
    consts = {
        rel: {k[0]: (k[1], k[2]) for k in raw.get("sqlk", ())} for rel, raw in linker.raws.items()
    }
    users: dict[Const, set[tuple[str, str, int]]] = defaultdict(set)
    inside: dict[Const, set[Const]] = defaultdict(set)  # constant -> the ones it includes
    for rel, raw in linker.raws.items():
        for scope, form, x, y, line in raw.get("sqlu", ()):
            hit = _target(linker, consts, rel, form, x, y)
            if hit is None:
                continue
            outer = next((n for n, (a, b) in consts.get(rel, {}).items() if a <= line <= b), None)
            if scope == MODULE and outer is not None:
                if (rel, outer) != hit:
                    inside[(rel, outer)].add(hit)
            else:
                users[hit].add((rel, scope, line))
    rows: list[tuple[str, int, int, str, str, int]] = []
    for (path, name), user in list(users.items()):
        todo, seen = [(path, name)], {(path, name)}
        for _ in range(_DEPTH):  # whoever names a constant names what it includes
            todo = [i for c in todo for i in inside.get(c, ()) if i not in seen]
            seen.update(todo)
            for c in todo:
                users[c] |= user
    for (path, name), user in sorted(users.items()):
        start, end = consts[path][name]
        rows.extend((path, start, end, up, us, ul) for up, us, ul in sorted(user))
    return rows[:MAX_ROWS]
