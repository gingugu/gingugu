"""The board's reading side: the inbox query, its count, and what makes a post mail.

The inbox serves two kinds of reader. One looking at the board wants the newest
posts, so without ``since`` the limit keeps the newest and returns them oldest
first. One delivering posts (``board watch``) holds a cursor and must neither
skip nor stall: a fixed window cannot serve it, because the watcher marks
nothing read and its inbox only grows. ``since`` pages forward from the cursor,
oldest first.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

from . import board, grants


def _inbox_where(
    reader: str,
    include_read: bool,
    origin: str | None = None,
    agent: str | None = None,
    since: str | None = None,
    since_id: str | None = None,
) -> tuple[str, list[object]]:
    # My own persona's post is mail only from a twin (another machine) or a sibling
    # (another session on this one) - each only when both sides are known.
    clauses = [
        "(p.recipient = ? COLLATE NOCASE OR p.recipient = ?)",
        "(p.author != ? OR (? IS NOT NULL AND p.author_origin IS NOT NULL "
        "AND p.author_origin != ?) OR (? IS NOT NULL AND p.author_agent IS NOT NULL "
        "AND p.author_agent != ?))",
        "p.status != 'done'",
        # A claimed task is mail for its claimer only - and not for a twin session
        # of the claimer's persona, when both sessions are known.
        "(p.status = 'open' OR (p.claimed_by = ? AND "
        "(p.claimed_agent IS NULL OR ? IS NULL OR p.claimed_agent = ?)))",
        # A routed reply is for one session until it has sat unread for the grace.
        "(p.recipient_agent IS NULL OR ? IS NULL OR p.recipient_agent = ? OR p.created_at <= ?)",
    ]
    cutoff = (datetime.now(UTC) - timedelta(seconds=board.ROUTE_GRACE_SECONDS)).isoformat()
    params: list[object] = [reader, board.BROADCAST, reader, origin, origin, agent, agent]
    params += [reader, agent, agent]
    params += [agent, agent, cutoff]
    if not include_read:
        # Receipts are per persona, so one session's read is every twin's. An open
        # task stays unread until a claim or a done acts on it.
        clauses.append(
            "((p.kind = 'task' AND p.status = 'open') OR NOT EXISTS "
            "(SELECT 1 FROM board_reads r WHERE r.post_id = p.id AND r.reader = ?))"
        )
        params.append(reader)
    if since is not None and since_id:
        # A keyset on (created_at, insertion order): ties at one timestamp page
        # through too, in the order they were posted. The caller names a post;
        # an unknown one resumes from the start of its timestamp (-1).
        clauses.append(
            "(p.created_at > ? OR (p.created_at = ? AND p.rowid > "
            "COALESCE((SELECT b.rowid FROM board_posts b WHERE b.id = ?), -1)))"
        )
        params += [since, since, since_id]
    elif since is not None:
        clauses.append("p.created_at >= ?")
        params.append(since)
    scope, scope_params = grants.scope_clause("p.namespace_id")
    if scope is not None:
        clauses.append(scope)
        params.extend(scope_params)
    return " AND ".join(clauses), params


def inbox(
    conn: sqlite3.Connection,
    reader: str,
    *,
    include_read: bool = False,
    limit: int = 50,
    origin: str | None = None,
    agent: str | None = None,
    since: str | None = None,
    since_id: str | None = None,
) -> list[dict]:
    """What is waiting for ``reader`` (machine ``origin``, agent session ``agent``, if
    known), oldest first. Without ``since``: the newest ``limit`` posts. With it: the
    oldest ``limit`` posts created at or after ``since`` (after post ``since_id``
    among those at exactly ``since``) - a keyset cursor to page forward."""
    where, params = _inbox_where(reader, include_read, origin, agent, since, since_id)
    # Ties by insertion either way; the keyset resumes mid-tie after ``since_id``.
    order = "p.created_at DESC, p.rowid DESC" if since is None else "p.created_at, p.rowid"
    rows = conn.execute(
        f"{board._SELECT} WHERE {where} ORDER BY {order} LIMIT ?",
        [*params, min(max(1, int(limit)), board.MAX_LIMIT)],
    ).fetchall()
    rows = rows if since is not None else reversed(rows)  # the window, in reading order
    return [board._row(r) for r in rows]


def count(
    conn: sqlite3.Connection,
    reader: str,
    *,
    include_read: bool = False,
    origin: str | None = None,
    agent: str | None = None,
    since: str | None = None,
    since_id: str | None = None,
) -> int:
    """How many posts ``inbox`` would return with no limit."""
    where, params = _inbox_where(reader, include_read, origin, agent, since, since_id)
    return conn.execute(f"SELECT count(*) FROM board_posts p WHERE {where}", params).fetchone()[0]


def unread_count(
    conn: sqlite3.Connection, reader: str, origin: str | None = None, agent: str | None = None
) -> int:
    return count(conn, reader, origin=origin, agent=agent)
