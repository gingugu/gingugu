"""Board replies that reach the party they are meant for (task board rows 2 and 3).

Row 2, addressing. A reply with no ``to`` goes to the author of the post it
answers - unless that author is me. "Me" was one session, so a new session
replying in a thread an earlier session of the same persona started addressed
that old session, not the other party (measured 2026-12-03: the reply meant for
Vesper went to an ended beepboop session). Now, when the post answered is my own
persona's (this session, a sibling or a twin), the reply goes to the most recent
other persona in the thread. A thread only my own sessions ever spoke in keeps
the session rule, so sibling mail still works.

Row 3, the routed-reply grace. A reply routed to one session is hidden from the
persona's other sessions for ``ROUTE_GRACE_SECONDS``, so the session that asked
gets it first. When that session is gone, the hour is pure delay (measured
2026-12-03: Vesper's replies reached the live session an hour late). A session
is live while it was seen on the board - it posted, or checked its inbox, which
the prompt hook does on every prompt - within ``ROUTE_IDLE_SECONDS``. A reply
routed to a session not seen in that window reaches every session at once. A
session the board has never seen keeps the grace: no evidence is not death.

Stamping and the idle cutoff both read ``board_inbox.datetime``, the clock the
grace tests already drive.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from gingugu import agent_session, board, board_inbox
from gingugu.migrations import migrate
from gingugu.models import utcnow_iso

A = agent_session.key("11111111-aaaa-4aaa-8aaa-111111111111")  # beepboop, the asker
B = agent_session.key("22222222-bbbb-4bbb-8bbb-222222222222")  # beepboop, a later session
V = agent_session.key("33333333-cccc-4ccc-8ccc-333333333333")  # vesper
MAC = "mac-a"


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    migrate(c)
    yield c
    c.close()


@pytest.fixture
def ns(conn):
    now = utcnow_iso()
    ns_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO namespaces(id, name, created_at, updated_at) VALUES (?, 'crew', ?, ?)",
        (ns_id, now, now),
    )
    return ns_id


@pytest.fixture
def clock(monkeypatch):
    real = datetime.now(UTC)
    state = {"now": real}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return state["now"]

    monkeypatch.setattr(board_inbox, "datetime", Clock)

    def at(seconds: float) -> None:
        state["now"] = real + timedelta(seconds=seconds)

    return at


def _ids(posts) -> list[str]:
    return [p["id"] for p in posts]


def _me(conn, ns, agent, origin=MAC, **kw):
    return board.post(
        conn,
        namespace_id=ns,
        author="beepboop",
        body=kw.pop("body", "hi"),
        author_origin=origin,
        author_agent=agent,
        **kw,
    )


def _vesper(conn, ns, parent_id, body="!"):
    return board.post(
        conn, namespace_id=ns, author="Vesper", body=body, parent_id=parent_id, author_agent=V
    )


# --- row 2: addressing --------------------------------------------------------


@pytest.mark.parametrize("origin", [MAC, "mac-b"])  # a sibling here, a twin elsewhere
def test_a_new_session_replying_to_its_own_personas_root_reaches_the_other_party(conn, ns, origin):
    ask = _me(conn, ns, A, recipient="Vesper", body="retest?")
    answer = _vesper(conn, ns, ask["id"])
    reply = _me(conn, ns, B, origin=origin, body="shipped", parent_id=ask["id"])
    assert reply["recipient"] == "Vesper"
    assert reply["recipient_agent"] == V  # routed to the session that answered
    assert answer["recipient_agent"] == A  # unchanged: her answer was for the asker


def test_replying_to_my_siblings_later_post_still_reaches_the_other_party(conn, ns):
    ask = _me(conn, ns, A, recipient="Vesper", body="retest?")
    _vesper(conn, ns, ask["id"])
    mine = _me(conn, ns, A, body="thanks", parent_id=ask["id"])
    reply = _me(conn, ns, B, body="and it shipped", parent_id=mine["id"])
    assert reply["recipient"] == "Vesper"


def test_a_thread_only_my_sessions_spoke_in_keeps_the_sibling_rule(conn, ns):
    ask = _me(conn, ns, A, body="anyone?")
    reply = _me(conn, ns, B, body="me", parent_id=ask["id"])
    assert (reply["recipient"], reply["recipient_agent"]) == ("beepboop", A)


def test_an_explicit_to_still_wins(conn, ns):
    ask = _me(conn, ns, A, recipient="Vesper", body="retest?")
    _vesper(conn, ns, ask["id"])
    reply = _me(conn, ns, B, body="old session?", parent_id=ask["id"], recipient="beepboop")
    assert reply["recipient"] == "beepboop"


# --- row 3: a routed reply to a session that is gone -------------------------


def _routed_to_a(conn, ns):
    """beepboop session A asks Vesper; Vesper's answer is routed to A."""
    ask = _me(conn, ns, A, recipient="Vesper", body="retest?")
    answer = _vesper(conn, ns, ask["id"])
    assert answer["recipient_agent"] == A
    return answer


def test_a_reply_routed_to_a_session_not_seen_lately_reaches_every_session(conn, ns, clock):
    answer = _routed_to_a(conn, ns)
    clock(board.ROUTE_IDLE_SECONDS + 60)  # A has not posted or checked mail since
    assert _ids(board.inbox(conn, "beepboop", origin=MAC, agent=B)) == [answer["id"]]
    assert board.unread_count(conn, "beepboop", MAC, B) == 1


def test_include_read_shows_it_too(conn, ns, clock):
    answer = _routed_to_a(conn, ns)
    clock(board.ROUTE_IDLE_SECONDS + 60)
    seen = board.inbox(conn, "beepboop", include_read=True, origin=MAC, agent=B)
    assert answer["id"] in _ids(seen)


def test_a_live_session_keeps_its_route(conn, ns, clock):
    _routed_to_a(conn, ns)
    clock(board.ROUTE_IDLE_SECONDS // 3)
    assert _ids(board.inbox(conn, "beepboop", origin=MAC, agent=B)) == []


def test_checking_mail_keeps_a_session_live(conn, ns, clock):
    answer = _routed_to_a(conn, ns)
    clock(board.ROUTE_IDLE_SECONDS - 60)
    assert _ids(board.inbox(conn, "beepboop", origin=MAC, agent=A)) == [answer["id"]]
    clock(board.ROUTE_IDLE_SECONDS + 60)  # A checked its mail two minutes ago
    assert _ids(board.inbox(conn, "beepboop", origin=MAC, agent=B)) == []


def test_a_session_the_board_never_saw_keeps_the_grace(conn, ns, clock):
    answer = _routed_to_a(conn, ns)
    conn.execute(
        "UPDATE board_posts SET recipient_agent = 'never-seen' WHERE id = ?", (answer["id"],)
    )
    clock(board.ROUTE_IDLE_SECONDS + 60)
    assert _ids(board.inbox(conn, "beepboop", origin=MAC, agent=B)) == []
    clock(board.ROUTE_GRACE_SECONDS + 60)
    assert _ids(board.inbox(conn, "beepboop", origin=MAC, agent=B)) == [answer["id"]]


def test_the_prompt_hooks_mail_check_stamps_its_session(tmp_path):
    # The hook reads on a read-only connection, so the stamp needs its own write;
    # without it a session that only reads mail would look dead after the window.
    from gingugu.board_hook import unread_local
    from gingugu.database import Database

    path = tmp_path / "memories.db"
    Database(path).connect()
    unread_local(path, "beepboop", None, set(), agent=A)
    c = sqlite3.connect(path)
    try:
        assert c.execute("SELECT agent FROM board_seen").fetchall() == [(A,)]
    finally:
        c.close()


def test_a_store_before_024_reads_mail_without_stamping(conn, ns):
    conn.execute("DROP TABLE board_seen")
    _routed_to_a(conn, ns)  # posting must not fail on the missing table
    assert board.inbox(conn, "beepboop", origin=MAC, agent=B) == []


def test_the_idle_window_is_shorter_than_the_grace():
    assert 0 < board.ROUTE_IDLE_SECONDS < board.ROUTE_GRACE_SECONDS
