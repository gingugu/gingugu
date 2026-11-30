"""Persona names on the board: matched without regard to case.

A persona signs posts in whatever case its ``MEMORY_PERSONA`` was set in
(``beepboop``, ``Vesper``), and another agent addresses it the way it reads in
prose (``BeepBoop``). An exact match stranded such a post: stored, reported
``ok``, and in nobody's inbox. So a recipient is stored under the spelling the
board already knows for it, and the inbox matches without case besides, for the
posts stored before this rule.
"""

from __future__ import annotations

import sqlite3

from . import grants

BROADCAST = "*"


def known_persona(conn: sqlite3.Connection, name: str) -> str | None:
    """The spelling the board knows for ``name``: an author it has seen sign a
    post, in a namespace the caller can read. ``name`` itself when that exact
    spelling is on record, the one other spelling when there is exactly one,
    and None when there is none or the case alone cannot pick between several."""
    if name == BROADCAST:
        return None
    where = ["author = ? COLLATE NOCASE"]
    params: list[object] = [name]
    scope, scope_params = grants.scope_clause("namespace_id")
    if scope is not None:
        where.append(scope)
        params.extend(scope_params)
    rows = conn.execute(
        f"SELECT DISTINCT author FROM board_posts WHERE {' AND '.join(where)} LIMIT 20", params
    ).fetchall()
    spellings = [r[0] for r in rows]
    if name in spellings:
        return name
    return spellings[0] if len(spellings) == 1 else None


def same(a: str | None, b: str | None) -> bool:
    """Whether two persona names are the same persona."""
    return a is not None and b is not None and a.casefold() == b.casefold()
