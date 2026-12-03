"""``board watch`` announces a routed reply that turns visible after its grace.

A reply routed to one session reaches the persona's other sessions only once it has
sat unread for ``ROUTE_GRACE_SECONDS``, but it keeps its own ``created_at``. By then
the watcher has usually delivered something newer, so a cursor that trusted
``created_at`` alone called the reply delivered and it was never announced. The
cursor now looks back one grace and remembers what it delivered inside that window.
"""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime, timedelta

from gingugu import board, board_inbox
from gingugu.board_watch_emit import Cursor, Emitter, drain, next_page
from tests.test_board_inbox_window import alpha, conn  # noqa: F401

T = "2026-12-03T12:00:00.000000+00:00"


def _at(seconds: float) -> str:
    return (datetime.fromisoformat(T) + timedelta(seconds=seconds)).isoformat()


def _post(pid: str, at: str = T) -> dict:
    return {
        "id": pid,
        "parent_id": None,
        "author": "tyrone",
        "author_origin": None,
        "recipient": "beepboop",
        "kind": "message",
        "namespace": "alpha",
        "body": pid,
        "created_at": at,
    }


def _bodies(out: io.StringIO) -> list[str]:
    return [json.loads(line)["body"] for line in out.getvalue().splitlines() if line.strip()]


# --- the cursor ---------------------------------------------------------------


def test_an_older_post_not_yet_delivered_is_not_passed():
    cursor = Cursor(None)
    cursor.advance(_post("newer", _at(60)))
    assert not cursor.passed(_post("late", _at(0)))  # inside the lookback, never delivered
    cursor.advance(_post("late", _at(0)))
    assert cursor.passed(_post("late", _at(0)))
    assert cursor.at == _at(60)  # delivering an older post never moves the cursor back


def test_a_post_older_than_the_lookback_counts_as_delivered():
    cursor = Cursor(None)
    cursor.advance(_post("newer", _at(0)))
    assert cursor.passed(_post("ancient", _at(-Cursor.lookback_s() - 1)))


def test_since_starts_one_lookback_before_the_cursor():
    cursor = Cursor(None)
    assert cursor.since() == ""  # nothing delivered: from the first post
    cursor.advance(_post("a", _at(0)))
    assert cursor.since() == _at(-Cursor.lookback_s())


def test_the_delivered_set_survives_a_reload_and_is_pruned(tmp_path):
    path = tmp_path / "cursor.json"
    cursor = Cursor(path)
    cursor.advance(_post("old", _at(0)))
    cursor.advance(_post("mid", _at(10)))
    cursor.advance(_post("new", _at(Cursor.lookback_s() + 5)))  # pushes "old" out
    again = Cursor(path)
    assert again.passed(_post("mid", _at(10)))
    assert not again.passed(_post("other", _at(10)))
    assert "old" not in json.loads(path.read_text())["seen"]


def test_an_old_format_cursor_file_still_loads(tmp_path):
    path = tmp_path / "cursor.json"
    path.write_text(json.dumps({"created_at": T, "ids": ["ff"]}))
    cursor = Cursor(path)
    assert cursor.passed(_post("ff"))
    assert not cursor.passed(_post("aa"))


# --- paging -------------------------------------------------------------------


def test_drain_walks_a_lookback_wider_than_a_page(conn, alpha):  # noqa: F811
    def fetch(since, since_id):
        return board.inbox(conn, "beepboop", since=since, since_id=since_id, limit=3)

    for i in range(7):
        board.post(conn, namespace_id=alpha, author="tyrone", body=f"old {i}")
    out = io.StringIO()
    emitter = Emitter(out, io.StringIO())
    assert drain(fetch, emitter, 3) == 7
    board.post(conn, namespace_id=alpha, author="tyrone", body="new")
    # The lookback re-reads seven delivered posts, more than a page, and must not stall.
    assert drain(fetch, emitter, 3) == 1
    assert _bodies(out) == [f"old {i}" for i in range(7)] + ["new"]


def test_a_routed_reply_is_announced_when_its_grace_runs_out(
    conn, alpha, monkeypatch  # noqa: F811
):
    routed = board.post(conn, namespace_id=alpha, author="tyrone", body="for another session")
    conn.execute(
        "UPDATE board_posts SET recipient_agent = 'other-session' WHERE id = ?", (routed["id"],)
    )
    board.post(conn, namespace_id=alpha, author="tyrone", body="for everyone")

    real_now = datetime.now(UTC)
    clock = {"now": real_now}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["now"]

    monkeypatch.setattr(board_inbox, "datetime", Clock)

    def fetch(since, since_id):
        return board.inbox(
            conn, "beepboop", agent="watcher", since=since, since_id=since_id, limit=50
        )

    out = io.StringIO()
    emitter = Emitter(out, io.StringIO())
    assert drain(fetch, emitter, 50) == 1  # the routed reply is still in its grace
    clock["now"] = real_now + timedelta(seconds=board.ROUTE_GRACE_SECONDS + 1)
    assert drain(fetch, emitter, 50) == 1
    assert drain(fetch, emitter, 50) == 0  # and only once
    assert _bodies(out) == ["for everyone", "for another session"]


# --- ties: more posts at one timestamp than a page holds ----------------------


def _tie(db, n: int, ns_id: str) -> list[str]:
    bodies = [
        board.post(db, namespace_id=ns_id, author="tyrone", body=f"tied {i}")["body"]
        for i in range(n)
    ]
    db.execute("UPDATE board_posts SET created_at = ?", (T,))  # Windows' coarse clock
    return bodies


def test_since_id_pages_through_tied_timestamps(conn, alpha):  # noqa: F811
    _tie(conn, 5, alpha)
    first = board.inbox(conn, "beepboop", since="", limit=2)
    rest = board.inbox(conn, "beepboop", since=T, since_id=first[-1]["id"], limit=10)
    assert [p["body"] for p in first + rest] == [f"tied {i}" for i in range(5)]
    assert board.count(conn, "beepboop", since=T, since_id=first[-1]["id"]) == 3


def test_drain_gets_through_more_ties_than_a_page(conn, alpha):  # noqa: F811
    bodies = _tie(conn, 7, alpha)

    def fetch(since, since_id):
        return board.inbox(conn, "beepboop", since=since, since_id=since_id, limit=3)

    out = io.StringIO()
    assert drain(fetch, Emitter(out, io.StringIO()), 3) == 7
    assert _bodies(out) == bodies  # ties keep insertion order, as the window does


def test_next_page_is_a_keyset_and_stops_when_it_cannot_move():
    page = [_post("a", _at(0)), _post("b", _at(0))]
    assert next_page(page, ("", None), 3) is None
    assert next_page(page, ("", None), 2) == (_at(0), "b")
    # A brain that ignores the cursor serves the same page again: stop, never spin.
    assert next_page(page, (_at(0), "b"), 2) is None
