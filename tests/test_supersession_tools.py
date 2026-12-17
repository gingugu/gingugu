"""memory_recall and memory_search: superseded hits resolve to their head.

The tool surface (decided 2026-12-16): both tools resolve by default, the head
carries ``resolved_from`` (the ids it stands for, compact mode too), and
``include_superseded=True`` returns the raw ranking with no ``resolved_from``.
"""

from __future__ import annotations

import json

import pytest


def _payload(result) -> dict:
    return json.loads(result.content[0].text)


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "sup.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "proj-x")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")  # BM25 only: deterministic
    from gingugu.server import build_server

    return build_server()


async def _store(server, title: str, content: str) -> str:
    out = _payload(
        await server.call_tool(
            "memory_store",
            {"content": content, "title": title, "type": "workflow", "namespace": "proj-x"},
        )
    )
    assert out["ok"], out
    return out["memory"]["id"]


async def _chain(server) -> tuple[str, str]:
    old = await _store(server, "zebra rollout plan", "zebra zebra steps for the rollout")
    head = await _store(server, "rollout plan, current", "use the new pipeline instead")
    out = _payload(
        await server.call_tool(
            "memory_relate",
            {"source_id": head, "target_id": old, "relation_type": "supersedes"},
        )
    )
    assert out["ok"], out
    return old, head


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["memory_recall", "memory_search"])
@pytest.mark.parametrize("compact", [False, True])
async def test_tool_returns_the_head_with_resolved_from(server, tool, compact) -> None:
    old, head = await _chain(server)
    out = _payload(await server.call_tool(tool, {"query": "zebra", "compact": compact}))
    assert out["ok"], out
    ids = [m["id"] for m in out["memories"]]
    assert ids == [head]
    assert out["memories"][0]["resolved_from"] == [old]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["memory_recall", "memory_search"])
async def test_include_superseded_returns_the_raw_ranking(server, tool) -> None:
    old, head = await _chain(server)
    out = _payload(await server.call_tool(tool, {"query": "zebra", "include_superseded": True}))
    assert out["ok"], out
    assert [m["id"] for m in out["memories"]] == [old]
    assert "resolved_from" not in out["memories"][0]


@pytest.mark.asyncio
@pytest.mark.parametrize("tool", ["memory_recall", "memory_search"])
async def test_plain_hits_have_no_resolved_from_key(server, tool) -> None:
    await _store(server, "zebra notes", "zebra facts")
    out = _payload(await server.call_tool(tool, {"query": "zebra"}))
    assert out["ok"], out
    assert out["memories"] and all("resolved_from" not in m for m in out["memories"])
