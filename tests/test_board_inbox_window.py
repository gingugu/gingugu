"""The inbox's limit keeps the NEWEST posts, still read oldest first, and says when it cut.

Regression: the limit used to apply to an oldest-first list, so once more posts matched
than the limit, the newest - the ones an agent is looking for - silently fell off.
"""

from __future__ import annotations

import json
import sqlite3
import uuid

import pytest

from gingugu import board, board_common
from gingugu.migrations import migrate
from gingugu.models import utcnow_iso


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    migrate(c)
    yield c
    c.close()


@pytest.fixture
def alpha(conn):
    now = utcnow_iso()
    ns_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO namespaces(id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (ns_id, "alpha", now, now),
    )
    return ns_id


def _posts(conn, ns_id, n: int) -> list[str]:
    return [
        board.post(conn, namespace_id=ns_id, author="tyrone", body=f"post {i}")["body"]
        for i in range(n)
    ]


def _backdate(conn, created: dict[str, str]) -> None:
    for body, ts in created.items():
        conn.execute("UPDATE board_posts SET created_at = ? WHERE body = ?", (ts, body))


def test_the_limit_keeps_the_newest_posts_in_reading_order(conn, alpha):
    bodies = _posts(conn, alpha, 5)
    got = [p["body"] for p in board.inbox(conn, "beepboop", limit=2)]
    assert got == bodies[-2:]


def test_the_newest_are_kept_by_time_not_by_insert_order(conn, alpha):
    _posts(conn, alpha, 3)
    # Inserted last but stamped first: a twin's post synced in late, say.
    _backdate(
        conn,
        {
            "post 0": "2026-12-03T10:00:00+00:00",
            "post 1": "2026-12-03T12:00:00+00:00",
            "post 2": "2026-12-03T09:00:00+00:00",
        },
    )
    got = [p["body"] for p in board.inbox(conn, "beepboop", limit=2)]
    assert got == ["post 0", "post 1"]


def test_read_posts_are_windowed_the_same_way(conn, alpha):
    bodies = _posts(conn, alpha, 4)
    for p in board.inbox(conn, "beepboop"):
        board.thread(conn, p["id"], "beepboop")
    got = [p["body"] for p in board.inbox(conn, "beepboop", include_read=True, limit=3)]
    assert got == bodies[-3:]


def test_the_clamp_also_keeps_the_newest(conn, alpha, monkeypatch):
    # The hooks and `board watch` ask for MAX_LIMIT: a backlog past it must not hide
    # the post that just arrived.
    monkeypatch.setattr(board, "MAX_LIMIT", 3)
    monkeypatch.setattr(board_common, "MAX_LIMIT", 3)  # the clamp lives here
    bodies = _posts(conn, alpha, 6)
    got = [p["body"] for p in board.inbox(conn, "beepboop", limit=board.MAX_LIMIT)]
    assert got == bodies[-3:]


def test_count_matches_what_the_inbox_would_return_unlimited(conn, alpha):
    _posts(conn, alpha, 4)
    assert board.count(conn, "beepboop") == 4
    first = board.inbox(conn, "beepboop", limit=1)[0]
    board.thread(conn, first["id"], "beepboop")
    assert board.count(conn, "beepboop") == 3
    assert board.count(conn, "beepboop", include_read=True) == 4
    assert board.unread_count(conn, "beepboop") == 3


# --- the tool says when it cut ---------------------------------------------


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "board.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "alpha")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    monkeypatch.setenv("MEMORY_PERSONA", "tyrone")
    monkeypatch.delenv("MEMORY_SERVER_ROLE", raising=False)
    from gingugu.server import build_server

    return build_server()


async def _board(server, **args) -> dict:
    return json.loads((await server.call_tool("board", args)).content[0].text)


async def test_the_tool_flags_a_truncated_inbox(server, monkeypatch):
    for i in range(3):
        assert (await _board(server, action="post", body=f"m{i}", to="beepboop"))["ok"]
    monkeypatch.setenv("MEMORY_PERSONA", "beepboop")

    cut = await _board(server, action="inbox", limit=2)
    assert [p["body"] for p in cut["posts"]] == ["m1", "m2"]
    assert cut["total"] == 3
    assert cut["truncated"] is True

    whole = await _board(server, action="inbox", limit=5)
    assert whole["total"] == 3
    assert whole["truncated"] is False

    # `since` pages forward from a cursor, and `total` counts from it too.
    page = await _board(server, action="inbox", since="", limit=2)
    assert [p["body"] for p in page["posts"]] == ["m0", "m1"]
    assert page["truncated"] is True
    rest = await _board(server, action="inbox", since=page["posts"][-1]["created_at"])
    assert [p["body"] for p in rest["posts"]][-1] == "m2"
    assert rest["total"] == len(rest["posts"])
