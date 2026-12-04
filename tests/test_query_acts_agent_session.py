"""An act finds the hook prompt that surfaced its memory.

Measured 2026-12-03 on the live brain: 0 of 376 hook sessions matched an act
session. The prompt hook logged Claude Code's raw session id, while every act
carried the MCP session id, so the user's own words could never be tied to
what was done with their results. Both sides already know one shared name for
the conversation, the agent session (``agent_session.key`` of
``CLAUDE_CODE_SESSION_ID``, forwarded by a proxy in ``X-Gingugu-Agent-Session``):
the hook now logs under that key, and an act looks for its query under the MCP
session and the agent session both.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from gingugu import agent_session, prompt_hook, query_acts, query_log
from gingugu.database import Database
from gingugu.migrations import migrate

RAW = "7d1ef1c5-d236-43dc-b598-4fcfdf40cd6c"
KEY = agent_session.key(RAW)


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    migrate(c)
    return c


def _log(conn, tool: str, session: str, results: list[str], text: str = "q") -> str:
    query_log.record(
        conn,
        tool=tool,
        query=text,
        result_ids=results,
        namespaces=["ns"],
        session_id=session,
    )
    return conn.execute("SELECT id FROM query_log ORDER BY rowid DESC LIMIT 1").fetchone()[0]


def _act(conn) -> tuple:
    return conn.execute(
        "SELECT session_id, query_id, rank FROM query_acts ORDER BY rowid DESC LIMIT 1"
    ).fetchone()


# --- query_acts.record --------------------------------------------------------


def test_an_act_is_tied_to_the_hook_prompt_of_its_agent_session(conn):
    hook_q = _log(conn, "hook", KEY, ["m9", "m1"], text="the user's own words")
    query_acts.record(conn, act="fetch", memory_ids=["m1"], session_id="mcp-1", agent_session=KEY)
    session, qid, rank = _act(conn)
    assert (qid, rank) == (hook_q, 2)
    assert session == "mcp-1"  # the act row still names the MCP session that acted


def test_the_newest_query_wins_across_both_sessions(conn):
    _log(conn, "recall", "mcp-1", ["m2", "m1"])
    newer = _log(conn, "hook", KEY, ["m1"])
    query_acts.record(conn, act="update", memory_ids=["m1"], session_id="mcp-1", agent_session=KEY)
    assert _act(conn)[1:] == (newer, 1)


def test_an_mcp_query_newer_than_the_hook_prompt_still_wins(conn):
    _log(conn, "hook", KEY, ["m1"])
    newer = _log(conn, "recall", "mcp-1", ["m3", "m1"])
    query_acts.record(conn, act="update", memory_ids=["m1"], session_id="mcp-1", agent_session=KEY)
    assert _act(conn)[1:] == (newer, 2)


def test_another_agent_sessions_prompt_is_never_borrowed(conn):
    _log(conn, "hook", agent_session.key("someone-else"), ["m1"])
    query_acts.record(conn, act="fetch", memory_ids=["m1"], session_id="mcp-1", agent_session=KEY)
    assert _act(conn)[1:] == (None, None)


def test_without_an_agent_session_only_the_mcp_session_is_searched(conn):
    _log(conn, "hook", KEY, ["m1"])
    mcp_q = _log(conn, "recall", "mcp-1", ["m1"])
    query_acts.record(conn, act="fetch", memory_ids=["m1"], session_id="mcp-1")
    assert _act(conn)[1:] == (mcp_q, 1)


def test_an_agent_session_alone_still_ties_the_act(conn):
    hook_q = _log(conn, "hook", KEY, ["m1"])
    query_acts.record(conn, act="fetch", memory_ids=["m1"], session_id=None, agent_session=KEY)
    assert _act(conn)[1:] == (hook_q, 1)


# --- the hook logs the key, never the raw id ----------------------------------


@pytest.fixture
def brain(tmp_path):
    path = tmp_path / "memories.db"
    database = Database(path)
    database.connect()
    database.close()
    return path


def _sessions(path) -> list:
    c = sqlite3.connect(path)
    try:
        return [r[0] for r in c.execute("SELECT session_id FROM query_log ORDER BY rowid")]
    finally:
        c.close()


def test_the_prompt_hook_logs_the_agent_session_key(brain):
    prompt_hook.log_prompt(brain, RAW, "words", ["m1"], ["crow"])
    assert _sessions(brain) == [KEY]
    assert RAW not in brain.read_bytes().decode("latin-1")


def test_a_tripwire_logs_the_agent_session_key(brain):
    from gingugu.tool_hook import _log_trip

    _log_trip(brain, RAW, "rm -rf build", ["m1"], ["crow"])
    assert _sessions(brain) == [KEY]


def test_an_unusable_session_id_is_logged_as_none(brain):
    prompt_hook.log_prompt(brain, "not a session id!", "words", ["m1"], ["crow"])
    assert _sessions(brain) == [None]


# --- end to end: a tool call finds the hook prompt -----------------------------


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "qa.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "gingugu")
    monkeypatch.setenv(agent_session.ENV, RAW)
    monkeypatch.setattr("gingugu.storage_derived.current_session_id", lambda: "mcp-1")
    from gingugu.server import build_server

    return build_server(), tmp_path / "qa.db"


async def _call(srv, tool: str, **kwargs) -> dict:
    return json.loads((await srv.call_tool(tool, kwargs)).content[0].text)


async def test_a_fetch_after_a_hook_prompt_names_that_prompt(server):
    srv, path = server
    out = await _call(
        srv, "memory_store", title="ledger replay", content="ledger replay", type="fact"
    )
    hit = out["memory"]["id"]
    prompt_hook.log_prompt(path, RAW, "why did the exporter stall", [hit], ["gingugu"])
    await _call(srv, "memory_search", ids=hit)
    c = sqlite3.connect(path)
    try:
        row = c.execute(
            "SELECT q.tool, q.query, a.rank FROM query_acts a "
            "JOIN query_log q ON q.id = a.query_id ORDER BY a.rowid DESC LIMIT 1"
        ).fetchone()
    finally:
        c.close()
    assert row == ("hook", "why did the exporter stall", 1)
