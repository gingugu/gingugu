"""Supersession: follow ``supersedes`` edges from a memory to its live head.

An edge ``A supersedes B`` is stored as source=A (newer), target=B (older), so
resolving B walks target -> source. Retrieval ranks every version of a fact on
its own text, which buries the current one; ``collapse_superseded`` replaces
each superseded hit with its head so the newest state is what comes back.

An edge is followed only when the superseder is not deprecated, lives in the
same namespace as what it supersedes, and is not older than it (misdirected
edges exist in real data).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence

from .models import Memory
from .search_common import COLUMNS

_CHUNK = 400  # stay well under SQLite's bound-parameter limit

# CROSS JOIN pins the join order: relations first, through idx_relations_target.
# With no ANALYZE statistics SQLite otherwise drives from `memories` via the
# namespace index and scans a whole namespace per id - measured 568 ms against
# 1.4 ms for a 200-id hop on a 6,354-memory brain.
SUPERSEDERS_SQL = (
    "SELECT r.target_id AS tid, s.id AS sid, s.created_at AS created_at "
    "FROM relations r "
    "CROSS JOIN memories s ON s.id = r.source_id "
    "CROSS JOIN memories t ON t.id = r.target_id "
    "WHERE r.relation_type = 'supersedes' "
    "AND r.target_id IN ({marks}) "
    "AND s.confidence != 'deprecated' "
    "AND s.namespace_id = t.namespace_id "
    "AND s.created_at >= t.created_at"
)


def superseded_clause(alias: str) -> str:
    """SQL: the row ``alias`` has a followable superseder (the rules above).

    For buckets that select by SQL and must filter BEFORE their LIMIT so they
    stay full, where resolving after the fact would leave gaps.
    """
    return (
        "EXISTS (SELECT 1 FROM relations r CROSS JOIN memories s ON s.id = r.source_id "
        f"WHERE r.relation_type = 'supersedes' AND r.target_id = {alias}.id "
        f"AND s.confidence != 'deprecated' AND s.namespace_id = {alias}.namespace_id "
        f"AND s.created_at >= {alias}.created_at)"
    )


def _superseders(conn: sqlite3.Connection, ids: Sequence[str]) -> list[sqlite3.Row]:
    """Followable superseders of ``ids``: one query per chunk of the frontier."""
    out: list[sqlite3.Row] = []
    for i in range(0, len(ids), _CHUNK):
        chunk = ids[i : i + _CHUNK]
        marks = ", ".join("?" for _ in chunk)
        out.extend(conn.execute(SUPERSEDERS_SQL.format(marks=marks), list(chunk)).fetchall())
    return out


def resolve_heads(conn: sqlite3.Connection, ids: Iterable[str]) -> dict[str, str]:
    """Map each id that has a followable superseder to its live head.

    A head is a reachable memory with no followable superseder. A fork picks
    the newest head by ``created_at``, then the higher id. Ids with no
    superseder (or unknown ids) are absent from the result.
    """
    start = list(dict.fromkeys(ids))
    succ: dict[str, list[str]] = {}
    created: dict[str, str] = {}
    frontier = start
    while frontier:
        for row in _superseders(conn, frontier):
            succ.setdefault(row["tid"], []).append(row["sid"])
            created[row["sid"]] = row["created_at"]
        # Mark every frontier id as expanded, even those with no superseder.
        for mid in frontier:
            succ.setdefault(mid, [])
        frontier = list(dict.fromkeys(s for mid in frontier for s in succ[mid] if s not in succ))

    heads: dict[str, str] = {}
    for mid in start:
        seen = {mid}
        stack = [mid]
        found: list[str] = []
        while stack:
            node = stack.pop()
            nxt = succ.get(node, [])
            if not nxt and node != mid:
                found.append(node)
            for s in nxt:
                if s not in seen:
                    seen.add(s)
                    stack.append(s)
        if found:
            heads[mid] = max(found, key=lambda h: (created.get(h, ""), h))
    return heads


def collapse_superseded(
    conn: sqlite3.Connection,
    ranked: list[Memory],
    filters: list[str],
    filter_params: list[object],
) -> list[Memory]:
    """Replace superseded hits in a ranked list with their live heads.

    The head must pass the search's own SQL filters or the ancestor stays. A
    head carries the best score (and its matching ``score_parts``) of itself
    and everything it replaced, and lists the replaced ids in ``resolved_from``
    in rank order. Returns the list re-sorted by ``(-score, id)``; the caller
    truncates to ``limit``.
    """
    heads = resolve_heads(conn, [m.id for m in ranked])
    if not heads:
        return ranked
    by_id = {m.id: m for m in ranked}
    need = [h for h in dict.fromkeys(heads.values()) if h not in by_id]
    fetched: dict[str, Memory] = {}
    for i in range(0, len(need), _CHUNK):
        chunk = need[i : i + _CHUNK]
        marks = ", ".join("?" for _ in chunk)
        where = " AND ".join([f"m.id IN ({marks})", *filters])
        for row in conn.execute(
            f"SELECT {COLUMNS} FROM memories m WHERE {where}", [*chunk, *filter_params]
        ):
            fetched[row["id"]] = Memory(**{k: row[k] for k in row.keys()})

    replaced: dict[str, list[Memory]] = {}
    for mem in ranked:  # rank order
        head = heads.get(mem.id)
        if head is not None and (head in by_id or head in fetched):
            replaced.setdefault(head, []).append(mem)

    gone = {a.id for ancestors in replaced.values() for a in ancestors}
    out = [m for m in ranked if m.id not in gone]
    for hid, ancestors in replaced.items():
        head_mem = by_id.get(hid) or fetched[hid]
        best = max(ancestors, key=lambda a: a.score or 0.0)  # first of ties = best rank
        if hid not in by_id or (best.score or 0.0) > (head_mem.score or 0.0):
            head_mem.score = best.score
            head_mem.score_parts = best.score_parts
        head_mem.resolved_from = [a.id for a in ancestors]
        if hid not in by_id:
            out.append(head_mem)
    out.sort(key=lambda m: (-(m.score or 0.0), m.id))
    return out
