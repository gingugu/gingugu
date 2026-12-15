"""bench v2: mining tracks A and B out of query_log."""

from __future__ import annotations

import sqlite3

import pytest

from bench.v2.mine import HOOK_CLEAN_SINCE, mine
from gingugu.database import migrate


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    migrate(c)
    return c


def _log(conn, qid, tool, query, ns="gingugu", at="2026-12-01T10:00:00+00:00", results="[]"):
    conn.execute(
        "INSERT INTO query_log (id, session_id, tool, query, namespaces, result_ids, created_at) "
        "VALUES (?, 's', ?, ?, ?, ?, ?)",
        (qid, tool, query, ns, results, at),
    )


def test_track_a_takes_agent_tools_only(conn):
    _log(conn, "q1", "recall", "release process for gingugu")
    _log(conn, "q2", "search", "DESI-667 decision record")
    _log(conn, "q3", "context", "fix the auth bug in serve")
    _log(conn, "q4", "hook", "can you cut the release now")
    _log(conn, "q5", "tripwire", "git push --force origin main")
    qs = mine(conn, track="A", n=10, seed="s")
    assert sorted(q.source for q in qs) == ["query_log:q1", "query_log:q2", "query_log:q3"]
    assert all(q.track == "A" for q in qs)


def test_track_b_takes_clean_hook_prompts_only(conn):
    _log(conn, "h1", "hook", "can you cut the release now", at="2026-12-02T00:00:00+00:00")
    _log(
        conn,
        "h2",
        "hook",
        "<task-notification> <task-id>x</task-id> done",
        at="2026-12-02T00:00:00+00:00",
    )
    _log(conn, "h3", "hook", "old prompt from before the strip", at="2026-10-15T00:00:00+00:00")
    qs = mine(conn, track="B", n=10, seed="s")
    assert [q.source for q in qs] == ["query_log:h1"]
    assert HOOK_CLEAN_SINCE <= "2026-12-02"


def test_track_b_skips_subagent_handbacks_but_keeps_pastes(conn):
    at = "2026-12-02T00:00:00+00:00"
    _log(conn, "h1", "hook", '  <agent-message from="a1"> [Subagent hand-back] report', at=at)
    _log(conn, "h2", "hook", '<pasted_content id="x"> my notes on the rollout', at=at)
    assert [q.source for q in mine(conn, track="B", n=10, seed="s")] == ["query_log:h2"]


def test_since_overrides_default_window(conn):
    _log(conn, "h3", "hook", "old prompt from before the strip", at="2026-10-15T00:00:00+00:00")
    assert len(mine(conn, track="B", n=10, seed="s", since="2026-10-01")) == 1


def test_short_queries_are_dropped(conn):
    _log(conn, "q1", "recall", "  x  ")
    _log(conn, "q2", "recall", "a real question here")
    assert [q.source for q in mine(conn, track="A", n=10, seed="s")] == ["query_log:q2"]


def test_dedupe_on_normalized_text_keeps_earliest(conn):
    _log(conn, "late", "recall", "Release   Process", at="2026-12-03T00:00:00+00:00")
    _log(conn, "early", "recall", "release process", at="2026-12-01T00:00:00+00:00")
    qs = mine(conn, track="A", n=10, seed="s")
    assert [q.source for q in qs] == ["query_log:early"]


def test_question_fields(conn):
    _log(conn, "abcdef1234567890", "recall", "release process", ns="gingugu, crow,")
    (q,) = mine(conn, track="A", n=10, seed="s")
    assert q.id == "A-abcdef123456"
    assert q.namespaces == ("gingugu", "crow")
    assert q.asked_at == "2026-12-01T10:00:00+00:00"
    assert q.query == "release process"


def test_sampling_is_deterministic_and_seeded(conn):
    for i in range(50):
        _log(conn, f"q{i:03d}", "recall", f"question number {i}")
    a = mine(conn, track="A", n=10, seed="one")
    b = mine(conn, track="A", n=10, seed="one")
    c = mine(conn, track="A", n=10, seed="two")
    assert len(a) == 10
    assert [q.id for q in a] == [q.id for q in b]
    assert [q.id for q in a] != [q.id for q in c]


def test_bad_track_rejected(conn):
    with pytest.raises(ValueError):
        mine(conn, track="C", n=10, seed="s")
