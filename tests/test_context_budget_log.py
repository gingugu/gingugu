"""memory_context logs what the client received, not the pre-trim list."""

from __future__ import annotations

import json
import sqlite3

import pytest


@pytest.mark.asyncio
async def test_query_log_lists_exactly_the_returned_memories(tmp_path, monkeypatch):
    db_path = tmp_path / "log.db"
    monkeypatch.setenv("MEMORY_DB_PATH", str(db_path))
    monkeypatch.setenv("MEMORY_NAMESPACE", "ship")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    from gingugu.server import build_server

    server = build_server()
    for i in range(10):
        res = await server.call_tool(
            "memory_store",
            {"title": f"filler {i}", "content": "x" * 900, "type": "fact", "dedupe_check": False},
        )
        assert json.loads(res.content[0].text)["ok"]

    res = await server.call_tool(
        "memory_context", {"task_hint": "filler", "limit": 10, "max_chars": 4_000}
    )
    payload = json.loads(res.content[0].text)
    assert payload["truncated"]["dropped"] > 0
    returned = [m["id"] for m in payload["memories"]]

    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT result_ids FROM query_log WHERE tool = 'context' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    conn.close()
    assert json.loads(row[0]) == returned
