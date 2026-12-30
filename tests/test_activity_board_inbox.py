"""Reading board mail is delivery, not someone using the brain.

A remote ``gingugu board watch`` re-reads its inbox through the ``board`` tool
on a timer (``board_watch_remote.REFRESH_S``), around the clock, whether or not
anyone is at a keyboard. If that read stamped the heartbeat, one live watcher
would hold the brain "active" forever and ``gingugu dream --if-idle`` would
never run. A local watch reads the database directly and has never stamped;
these tests hold the remote path to the same rule, over the real tool surface.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from gingugu import activity, board_watch_remote
from gingugu.config import load_config
from gingugu.database import Database

LONG_AGO = datetime.now(UTC) - timedelta(hours=3)


def _payload(result) -> dict:
    return json.loads(result.content[0].text)


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "mail.db"
    monkeypatch.setenv("MEMORY_DB_PATH", str(path))
    monkeypatch.setenv("MEMORY_NAMESPACE", "mail")
    monkeypatch.setenv("MEMORY_PERSONA", "watcher")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    return path


@pytest.fixture
def server(db_path):
    from gingugu.server import build_server

    return build_server()


def _rewind(db_path) -> None:
    """Set the heartbeat to three hours ago, as after a quiet night."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        "UPDATE activity SET last_active_at = ?, source = 'rewound' WHERE id = 1",
        (LONG_AGO.isoformat(),),
    )
    conn.commit()
    conn.close()


def _heartbeat(db_path) -> tuple[datetime, str]:
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT last_active_at, source FROM activity WHERE id = 1").fetchone()
    conn.close()
    return datetime.fromisoformat(row[0]), row[1]


@pytest.mark.asyncio
async def test_an_inbox_read_leaves_the_heartbeat_alone(server, db_path) -> None:
    _rewind(db_path)

    res = _payload(await server.call_tool("board", {"action": "inbox"}))

    assert res["ok"] is True, res
    assert _heartbeat(db_path) == (LONG_AGO, "rewound")


@pytest.mark.asyncio
async def test_a_watch_polling_all_night_does_not_hold_the_gate_shut(server, db_path) -> None:
    """The failure as it was measured: polls every REFRESH_S, gate never opens."""
    _rewind(db_path)
    threshold = load_config().dream_idle_minutes * 60
    assert board_watch_remote.REFRESH_S < threshold, "the poll must be able to starve the gate"

    for _ in range(3):
        await server.call_tool("board", {"action": "inbox", "since": "2026-01-01T00:00:00+00:00"})

    db = Database(db_path)
    try:
        assert activity.is_idle_for(db.connect(), threshold)
    finally:
        db.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "arguments",
    [
        {"action": "post", "body": "anyone there?"},
        {"action": "nonsense"},
    ],
    ids=["post", "unknown-action"],
)
async def test_every_other_board_call_is_still_use(server, db_path, arguments) -> None:
    """Only the read is exempt. Posting is someone reaching for the brain, and a
    call the board refuses still came from a caller doing something."""
    _rewind(db_path)

    await server.call_tool("board", arguments)

    stamped, source = _heartbeat(db_path)
    assert source == "board_"
    assert (datetime.now(UTC) - stamped).total_seconds() < 30


@pytest.mark.asyncio
async def test_other_tools_named_like_a_read_still_stamp(server, db_path) -> None:
    """The exemption is one tool and one action, not "anything read-only":
    a recall is the clearest sign there is that someone is working."""
    _rewind(db_path)

    await server.call_tool("memory_recall", {"query": "inbox"})

    stamped, source = _heartbeat(db_path)
    assert source == "memory_recall"
    assert (datetime.now(UTC) - stamped).total_seconds() < 30


@pytest.mark.parametrize(
    ("tool", "arguments", "expected"),
    [
        ("board_", {"action": "inbox"}, False),
        ("board_", {"action": "inbox", "since": "x", "limit": 5}, False),
        ("board_", {"action": "INBOX"}, True),
        ("board_", {"action": "post"}, True),
        ("board_", {"action": "claim", "post_id": "p"}, True),
        ("board_", {}, True),
        ("board_", {"action": None}, True),
        ("memory_stats", {"action": "inbox"}, True),
        ("memory_recall", {"query": "q"}, True),
    ],
)
def test_counts_as_use(tool, arguments, expected) -> None:
    assert activity.counts_as_use(tool, arguments) is expected
