"""Migration 017: ``board_posts`` and ``board_reads``, the agent board.

Agents sharing a brain had no way to say anything to each other except by
writing a memory and hoping the other one recalled it. A post is not a memory:
it is addressed, it is read once, and a task on it is claimed and finished.
Storing posts as memories would put chatter into the graph and the ranking, so
they get tables of their own and a post is promoted to a memory only on
purpose.

``namespace_id`` cascades like ``memories`` does, so a board lives and dies
with its namespace. ``parent_id`` makes a reply; deleting a post takes its
thread with it. ``recipient`` is a persona name or ``*`` for everyone (``to``
is an SQLite keyword). ``kind`` and ``status`` are plain TEXT validated in
Python, not ``CHECK`` constraints, because SQLite cannot alter a constraint in
place and a new kind should not need a table rebuild.

``board_reads`` is one row per reader per post: unread is the absence of a
row, so marking read is an idempotent insert and the inbox is an anti-join.

Never pruned. A finished task drops out of the inbox by status, not by delete.
"""

from __future__ import annotations

import sqlite3

_SCHEMA_V17 = """
CREATE TABLE board_posts (
    id              TEXT PRIMARY KEY,
    namespace_id    TEXT NOT NULL REFERENCES namespaces(id) ON DELETE CASCADE,
    parent_id       TEXT REFERENCES board_posts(id) ON DELETE CASCADE,
    author          TEXT NOT NULL,
    author_session  TEXT,
    recipient       TEXT NOT NULL,
    kind            TEXT NOT NULL,
    status          TEXT NOT NULL,
    claimed_by      TEXT,
    body            TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE INDEX idx_board_posts_inbox ON board_posts(namespace_id, recipient, status);
CREATE INDEX idx_board_posts_parent ON board_posts(parent_id);

CREATE TABLE board_reads (
    post_id  TEXT NOT NULL REFERENCES board_posts(id) ON DELETE CASCADE,
    reader   TEXT NOT NULL,
    read_at  TEXT NOT NULL,
    PRIMARY KEY (post_id, reader)
);
"""


def _migration_017_board(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA_V17)


def _migration_018_author_origin(conn: sqlite3.Connection) -> None:
    """``board_posts.author_origin``: the machine a post was written on.

    A persona can run on several machines, and the inbox hid every post by the
    reader's own persona - so one machine's Beepboop could never reach the
    other's. The origin is the name of the owner token the writer's session was
    derived from. Nullable and never backfilled: an old post's origin is
    unknown, and unknown keeps the old rule.
    """
    conn.execute("ALTER TABLE board_posts ADD COLUMN author_origin TEXT")


def _migration_020_agent_sessions(conn: sqlite3.Connection) -> None:
    """``board_posts.author_agent`` and ``recipient_agent``: which agent session.

    Several sessions of one persona can run on one machine, and the inbox is
    per persona, so a reply meant for the session that asked reached all of
    them. ``author_agent`` is a hash of the writer's agent session (Claude
    Code's session id), never the raw id; ``recipient_agent`` is the session a
    reply is routed to. ``author_session`` is left as it was: it names the MCP
    connection, a different thing that hooks cannot see. Both nullable and
    never backfilled - unknown keeps the old rule, every session sees it.

    Resumable: each ALTER commits on its own, so a crash between them, or
    before the version is stamped, leaves a column behind at version 19. A
    column already present is skipped rather than failing every later start.
    """
    have = {row[1] for row in conn.execute("PRAGMA table_info(board_posts)")}
    for column in ("author_agent", "recipient_agent"):
        if column not in have:
            conn.execute(f"ALTER TABLE board_posts ADD COLUMN {column} TEXT")


def _migration_023_claimer(conn: sqlite3.Connection) -> None:
    """``board_posts.claimed_origin`` and ``claimed_agent``: which session claimed.

    A claim named only the persona, and one persona runs several sessions, so a
    twin could not tell its own claim from another session's. The claimer's
    machine and hashed agent session are recorded the same way a post records
    its author's. Nullable and never backfilled: an old claim's session is
    unknown, and unknown keeps the old rule. Resumable like 020: a column
    already present is skipped.
    """
    have = {row[1] for row in conn.execute("PRAGMA table_info(board_posts)")}
    for column in ("claimed_origin", "claimed_agent"):
        if column not in have:
            conn.execute(f"ALTER TABLE board_posts ADD COLUMN {column} TEXT")


def _migration_024_board_seen(conn: sqlite3.Connection) -> None:
    """``board_seen``: when the board last heard from each agent session.

    A reply routed to one session stays hidden from the persona's other
    sessions for the grace, so the session that asked reads it first. When that
    session is gone, the grace is pure delay. A session is live while the board
    has seen it lately - it posted, or checked its inbox - so each is stamped
    here by its hashed agent session (never the raw id). A session with no row
    was never seen, and keeps the grace: no evidence is not death. Resumable:
    IF NOT EXISTS.
    """
    conn.execute(
        "CREATE TABLE IF NOT EXISTS board_seen (" "agent TEXT PRIMARY KEY, seen_at TEXT NOT NULL)"
    )
