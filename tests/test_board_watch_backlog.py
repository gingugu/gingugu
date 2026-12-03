"""``board watch`` pages forward from its cursor: a backlog past the limit is drained in
order, never skipped and never a wall in front of new mail.

The watcher does not mark anything read, so its inbox only grows until the agent reads.
A fixed window cannot serve it: the oldest N wedge it behind posts it already delivered,
the newest N skip whatever fell off the bottom. ``since`` (the cursor) can.
"""

from __future__ import annotations

import io
import json
import threading
import time

import anyio

from gingugu import board, board_common, board_watch
from gingugu.board_watch_remote import watch_remote
from tests.proxy_fixtures import make_brain, serving
from tests.test_board_inbox_window import _backdate, _posts, alpha, conn  # noqa: F401
from tests.test_board_watch import _db, _lines, _post, local  # noqa: F401


def test_since_pages_forward_oldest_first(conn, alpha):  # noqa: F811
    _posts(conn, alpha, 5)
    stamps = {f"post {i}": f"2026-12-03T1{i}:00:00+00:00" for i in range(5)}
    _backdate(conn, stamps)
    first = [p["body"] for p in board.inbox(conn, "beepboop", since="", limit=2)]
    assert first == ["post 0", "post 1"]
    # Inclusive: the cursor's own timestamp comes back, and its id set drops what it saw.
    page = [p["body"] for p in board.inbox(conn, "beepboop", since=stamps["post 1"], limit=2)]
    assert page == ["post 1", "post 2"]
    assert board.count(conn, "beepboop", since=stamps["post 3"]) == 2


def test_a_local_watch_drains_a_backlog_past_the_limit_in_order(
    local, tmp_path, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(board, "MAX_LIMIT", 3)
    monkeypatch.setattr(board_common, "MAX_LIMIT", 3)  # the clamp lives here
    for i in range(7):
        _post(local, body=f"old {i}")
    out = io.StringIO()
    stop = threading.Event()
    t = threading.Thread(
        target=board_watch.watch_local,
        args=(tmp_path / "brain.db", "beepboop", board_watch.Emitter(out)),
        kwargs={"interval": 0.05, "stop": stop},
    )
    t.start()
    try:
        deadline = time.monotonic() + 5
        while len(_lines(out)) < 7 and time.monotonic() < deadline:
            time.sleep(0.05)
        writer = _db(tmp_path / "brain.db")
        _post(writer, body="new")
        writer.close()
        deadline = time.monotonic() + 5
        while len(_lines(out)) < 8 and time.monotonic() < deadline:
            time.sleep(0.05)
    finally:
        stop.set()
        t.join(5)
    assert [line["body"] for line in _lines(out)] == [f"old {i}" for i in range(7)] + ["new"]


async def test_a_remote_watch_drains_a_backlog_in_one_fetch(tmp_path, monkeypatch):
    monkeypatch.setattr(board, "MAX_LIMIT", 2)
    monkeypatch.setattr(board_common, "MAX_LIMIT", 2)  # the clamp lives here
    brain = make_brain(tmp_path, monkeypatch)
    async with serving(brain.app()) as served:
        from gingugu.config import load_config
        from gingugu.database import Database
        from gingugu.namespaces import NamespaceManager

        database = Database(tmp_path / "brain.db")
        db = database.connect()
        ns = NamespaceManager(db, load_config()).get_or_create("crow")
        for i in range(5):
            board.post(db, namespace_id=ns.id, author="beepboop", recipient="tyrone", body=f"m{i}")
        db.commit()
        database.close()

        out = io.StringIO()
        with anyio.fail_after(15):
            await watch_remote(
                served.url, brain.machine, "tyrone", board_watch.Emitter(out), once=True
            )
    bodies = [json.loads(line)["body"] for line in out.getvalue().splitlines() if line]
    assert bodies == [f"m{i}" for i in range(5)]
