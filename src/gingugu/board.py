"""The agent board: posts agents leave for each other, and who has read them.

A post is addressed to a persona or to ``*`` (everyone), lives in a namespace,
and is either a ``message`` or a ``task``. A task is claimed by exactly one
agent - a compare-and-set, so two agents racing for it cannot both win - and
finished by its claimer or its author.

The fence is the namespace's, through the same chokepoints as memories:
reading a namespace sees its board, writing one posts to it. A post outside
the caller's grant reads as missing, never as forbidden, so its existence is
not disclosed.

This module is the store. ``handlers.board`` is the MCP surface, and is where
the author is derived - it is never something a caller gets to claim.
"""

from __future__ import annotations

import re
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta

from . import grants
from .board_names import known_persona, same  # noqa: F401 - known_persona is API
from .models import utcnow_iso

BROADCAST = "*"
KINDS = ("message", "task")
MAX_BODY = 16_000
MAX_LIMIT = 200
ROUTE_GRACE_SECONDS = 3600  # a routed reply reaches every session after this long
_PERSONA_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_URI_PREFIX = "gingugu://board/inbox/"

_SELECT = (
    "SELECT p.id, p.parent_id, n.name AS namespace, p.namespace_id, p.author, p.author_session, "
    "p.author_origin, p.author_agent, p.recipient, p.recipient_agent, p.kind, p.status, "
    "p.claimed_by, p.claimed_origin, p.claimed_agent, p.body, p.created_at, p.updated_at "
    "FROM board_posts p JOIN namespaces n ON n.id = p.namespace_id"
)


class BoardError(ValueError):
    """A board request that cannot be honoured; the message is safe to return."""


def inbox_uri(persona: str) -> str:
    """The subscribable resource for ``persona``'s inbox (``*`` for broadcasts)."""
    return f"{_URI_PREFIX}{persona}"


def is_persona(name: str) -> bool:
    return name == BROADCAST or bool(_PERSONA_RE.fullmatch(name))


def touched_uris(post: dict) -> list[str]:
    """The inbox resources a new or changed ``post`` makes stale."""
    return [inbox_uri(post["recipient"])]


def _row(row: sqlite3.Row) -> dict:
    out = dict(row)
    out.pop("namespace_id", None)
    return out


def _fetch(conn: sqlite3.Connection, post_id: str) -> dict | None:
    """The post if the caller may read it; None reads the same as missing."""
    row = conn.execute(f"{_SELECT} WHERE p.id = ?", (post_id,)).fetchone()
    if row is None or not grants.can_read_id(row["namespace_id"]):
        return None
    return dict(row)


def _require(conn: sqlite3.Connection, post_id: str) -> dict:
    found = _fetch(conn, post_id)
    if found is None:
        raise BoardError(f"post {post_id!r} not found")
    return found


def _differ(a: str | None, b: str | None) -> bool:
    return a is not None and b is not None and a != b


def is_me(
    author: str,
    origin: str | None,
    agent: str | None,
    me: str,
    my_origin: str | None,
    my_agent: str | None,
) -> bool:
    """Whether a post by ``author`` (machine ``origin``, session ``agent``) is the caller's own.

    Same persona on a different machine is a twin, and in a different session
    on the same machine a sibling - neither is me. Each only counts when both
    sides are known; an unknown one keeps the persona as the identity.
    """
    if author != me:
        return False
    return not (_differ(origin, my_origin) or _differ(agent, my_agent))


def _mine(row, me: str, who: tuple) -> bool:
    return is_me(row["author"], row["author_origin"], row["author_agent"], me, *who)


def _reply_to(conn: sqlite3.Connection, parent: dict, root_id: str, me: str, who: tuple) -> str:
    """Who a reply is for: the post's author, unless that is me - then whoever spoke last."""
    if not _mine(parent, me, who):
        return parent["author"]
    rows = conn.execute(
        "SELECT author, author_origin, author_agent FROM board_posts WHERE id = ? OR parent_id = ? "
        "ORDER BY created_at DESC, rowid DESC",
        (root_id, root_id),
    ).fetchall()
    for row in rows:
        if not _mine(row, me, who):
            return row["author"]
    return _require(conn, root_id)["recipient"]  # nobody has answered: nudge whoever I asked


def _route(
    conn: sqlite3.Connection, parent: dict, root_id: str, recipient: str, me: str, who: tuple
) -> str | None:
    """The agent session a reply to ``recipient`` is for, or None (unrouted).

    The post being answered, when the recipient wrote it - not their latest
    post in the thread, which may be another session's. Otherwise (``to``
    named someone else, or I am nudging my own thread) their latest post that
    is not mine, the same row ``_reply_to`` picks.
    """
    if recipient == BROADCAST:
        return None
    if same(parent["author"], recipient) and not _mine(parent, me, who):
        return parent["author_agent"]
    rows = conn.execute(
        "SELECT author, author_origin, author_agent FROM board_posts "
        "WHERE author = ? COLLATE NOCASE AND (id = ? OR parent_id = ?) "
        "ORDER BY created_at DESC, rowid DESC",
        (recipient, root_id, root_id),
    ).fetchall()
    for row in rows:
        if not _mine(row, me, who):
            return row["author_agent"]
    return None


def post(
    conn: sqlite3.Connection,
    *,
    namespace_id: str,
    author: str,
    body: str,
    recipient: str | None = None,
    kind: str = "message",
    parent_id: str | None = None,
    author_session: str | None = None,
    author_origin: str | None = None,
    author_agent: str | None = None,
) -> dict:
    """Leave a post; a reply joins its parent's thread, namespace and author."""
    if kind not in KINDS:
        raise BoardError(f"kind must be one of {', '.join(KINDS)}")
    if not isinstance(body, str) or not body.strip():
        raise BoardError("body must not be empty")
    if len(body) > MAX_BODY:
        raise BoardError(f"body is over {MAX_BODY} characters")
    parent = None
    who = (author_origin, author_agent)
    if parent_id is not None:
        parent = _require(conn, parent_id)
        parent_id = parent["parent_id"] or parent["id"]  # threads are one level deep
        namespace_id = parent["namespace_id"]
        recipient = recipient or _reply_to(conn, parent, parent_id, author, who)
    recipient = recipient or BROADCAST
    if not is_persona(recipient):
        raise BoardError(f"recipient {recipient!r} is not a persona name or '*'")
    recipient = known_persona(conn, recipient) or recipient  # the spelling on record
    route = _route(conn, parent, parent_id, recipient, author, who) if parent else None
    grants.require_write_id(namespace_id, "this namespace's board")
    now = utcnow_iso()
    post_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO board_posts(id, namespace_id, parent_id, author, author_session, "
        "author_origin, author_agent, recipient, recipient_agent, kind, status, claimed_by, "
        "body, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', NULL, ?, ?, ?)",
        (
            post_id,
            namespace_id,
            parent_id,
            author,
            author_session,
            author_origin,
            author_agent,
            recipient,
            route,
            kind,
            body,
            now,
            now,
        ),
    )
    return _row(_require(conn, post_id))


def _inbox_where(
    reader: str, include_read: bool, origin: str | None = None, agent: str | None = None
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
    cutoff = (datetime.now(UTC) - timedelta(seconds=ROUTE_GRACE_SECONDS)).isoformat()
    params: list[object] = [reader, BROADCAST, reader, origin, origin, agent, agent]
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
) -> list[dict]:
    """What is waiting for ``reader`` (machine ``origin``, agent session ``agent``, if
    known): the newest ``limit`` posts, oldest first. ``count`` is the unlimited match count."""
    where, params = _inbox_where(reader, include_read, origin, agent)
    rows = conn.execute(
        f"{_SELECT} WHERE {where} ORDER BY p.created_at DESC, p.rowid DESC LIMIT ?",
        [*params, min(max(1, int(limit)), MAX_LIMIT)],
    ).fetchall()
    return [_row(r) for r in reversed(rows)]  # LIMIT kept the newest; read oldest first


def count(
    conn: sqlite3.Connection,
    reader: str,
    *,
    include_read: bool = False,
    origin: str | None = None,
    agent: str | None = None,
) -> int:
    where, params = _inbox_where(reader, include_read, origin, agent)
    return conn.execute(f"SELECT count(*) FROM board_posts p WHERE {where}", params).fetchone()[0]


def unread_count(
    conn: sqlite3.Connection, reader: str, origin: str | None = None, agent: str | None = None
) -> int:
    return count(conn, reader, origin=origin, agent=agent)


def thread(conn: sqlite3.Connection, post_id: str, reader: str) -> dict:
    """The thread ``post_id`` belongs to, root first; marks all of it read."""
    found = _require(conn, post_id)
    root = _require(conn, found["parent_id"]) if found["parent_id"] else found
    replies = conn.execute(
        f"{_SELECT} WHERE p.parent_id = ? ORDER BY p.created_at, p.rowid", (root["id"],)
    ).fetchall()
    now = utcnow_iso()
    conn.executemany(
        "INSERT OR IGNORE INTO board_reads(post_id, reader, read_at) VALUES (?, ?, ?)",
        [(pid, reader, now) for pid in [root["id"], *(r["id"] for r in replies)]],
    )
    return {"post": _row(root), "replies": [_row(r) for r in replies]}


# Claiming and finishing live in board_tasks; re-exported so ``board`` stays the store.
from .board_tasks import claim, claim_nudge, done, holder  # noqa: E402,F401
