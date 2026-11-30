"""A recipient is a persona, and a persona name is matched without regard to case.

Personas sign posts in whatever case their ``MEMORY_PERSONA`` was set in
(``beepboop``, ``Vesper``), and an agent addressing another writes it the way it
reads in prose (``BeepBoop``). The inbox used to match the recipient exactly, so
such a post was stored, reported ``ok``, and never seen by anyone.

Three rules:

- A post is stored under the spelling the board already knows for that persona
  (an author it has seen, within the poster's grant), so the stored row is right.
- The inbox matches the recipient case-insensitively, so a post already stored
  under another spelling still arrives.
- A post to a name the board has never seen as an author, with no known client,
  says so in its receipt: a typo is caught when it is made, not days later.
"""

from __future__ import annotations

import sqlite3
import uuid

import pytest

from gingugu import board, board_delivery
from gingugu.grants import Grant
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
def crew(conn):
    now = utcnow_iso()
    ns_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO namespaces(id, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (ns_id, "crew", now, now),
    )
    return ns_id


def _post(conn, ns_id, author, **kw):
    kw.setdefault("body", "ahoy")
    return board.post(conn, namespace_id=ns_id, author=author, **kw)


def _inbox_ids(conn, reader):
    return [p["id"] for p in board.inbox(conn, reader)]


# --- the stored spelling -----------------------------------------------------


def test_a_post_takes_the_spelling_the_board_knows(conn, crew):
    _post(conn, crew, "beepboop")  # the board has seen "beepboop" sign a post
    p = _post(conn, crew, "Vesper", recipient="BeepBoop")
    assert p["recipient"] == "beepboop"


def test_a_name_the_board_has_never_seen_is_stored_as_written(conn, crew):
    p = _post(conn, crew, "Vesper", recipient="Tyrone")
    assert p["recipient"] == "Tyrone"


def test_an_exact_match_is_kept_even_when_another_spelling_exists(conn, crew):
    _post(conn, crew, "beepboop")
    _post(conn, crew, "BeepBoop")  # two spellings on record: the exact one wins
    p = _post(conn, crew, "Vesper", recipient="BeepBoop")
    assert p["recipient"] == "BeepBoop"


def test_the_broadcast_is_never_rewritten(conn, crew):
    p = _post(conn, crew, "Vesper", recipient="*")
    assert p["recipient"] == "*"


# --- the inbox ---------------------------------------------------------------


def test_the_inbox_matches_the_recipient_without_regard_to_case(conn, crew):
    # Stored before the board ever saw "beepboop" sign anything: the old stranding.
    p = _post(conn, crew, "Vesper", recipient="BeepBoop")
    assert p["recipient"] == "BeepBoop"
    assert p["id"] in _inbox_ids(conn, "beepboop")
    assert board.unread_count(conn, "beepboop") == 1


def test_case_never_makes_my_own_post_my_mail(conn, crew):
    p = _post(conn, crew, "beepboop", recipient="BeepBoop")
    assert p["id"] not in _inbox_ids(conn, "beepboop")


def test_a_reply_routes_to_the_author_whatever_the_case(conn, crew):
    root = _post(conn, crew, "Vesper", recipient="beepboop", author_agent="vesper-session")
    reply = _post(
        conn, crew, "beepboop", recipient="vesper", parent_id=root["id"], author_agent="bb"
    )
    assert reply["recipient"] == "Vesper"
    assert reply["recipient_agent"] == "vesper-session"


# --- the receipt -------------------------------------------------------------


def test_known_reports_the_spelling_the_board_holds(conn, crew):
    _post(conn, crew, "Vesper")
    assert board.known_persona(conn, "vesper") == "Vesper"
    assert board.known_persona(conn, "VESPER") == "Vesper"
    assert board.known_persona(conn, "ghost") is None
    assert board.known_persona(conn, "*") is None


def test_an_unknown_recipient_with_no_client_is_flagged():
    out = board_delivery.receipt("BeepBop", "crew", [], known=False)
    assert out["visible"] is None
    assert out["known"] is False
    assert "check the name" in out["note"] and "BeepBop" in out["note"]


def test_a_recipient_the_board_knows_is_not_flagged():
    out = board_delivery.receipt("beepboop", "crew", [], known=True)
    assert out["visible"] is None
    assert "known" not in out


def test_grants_match_the_persona_without_regard_to_case():
    from gingugu.derived_tokens import DerivedTokens

    derived = DerivedTokens()
    derived.mint(Grant("derived:Vesper", {"crew": "write"}, derived=True), 60)
    found = board_delivery.recipient_grants("vesper", derived, None)
    assert [g.can_read("crew") for g in found] == [True]
