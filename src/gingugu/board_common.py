"""What the board's store and its reading side share: limits, the post query.

``board`` writes and ``board_inbox`` reads; both need these, and keeping them
here is what lets ``board`` re-export the inbox without the two modules
importing each other.
"""

from __future__ import annotations

import sqlite3

BROADCAST = "*"
MAX_LIMIT = 200
ROUTE_GRACE_SECONDS = 3600  # a routed reply reaches every session after this long
# ...or as soon as its session has not been seen on the board for this long.
ROUTE_IDLE_SECONDS = 900

SELECT = (
    "SELECT p.id, p.parent_id, n.name AS namespace, p.namespace_id, p.author, p.author_session, "
    "p.author_origin, p.author_agent, p.recipient, p.recipient_agent, p.kind, p.status, "
    "p.claimed_by, p.claimed_origin, p.claimed_agent, p.body, p.created_at, p.updated_at "
    "FROM board_posts p JOIN namespaces n ON n.id = p.namespace_id"
)


def row(r: sqlite3.Row) -> dict:
    out = dict(r)
    out.pop("namespace_id", None)
    return out
