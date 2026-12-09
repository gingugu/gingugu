"""Governance bands, slice 1, over the live ``memory_dream`` tool.

``bands`` is a read action. The guardrail tests matter most: computing a band
must not write to ``memories``, ``relations`` or ``proposals``, and slice 1
must not change what ``list`` shows or in what order - ranking, suppress and
pre-fill are later slices, and none of them ever applies a proposal.
"""

from __future__ import annotations

import json

import pytest

from tests.bands_fixtures import edge, many


def _payload(result) -> dict:
    return json.loads(result.content[0].text)


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "bands.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "proj")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    from gingugu.server import build_server

    return build_server()


@pytest.fixture
def seeded(server):
    """The server's own DB with a B2 plain-edge class and a low-score row in it."""
    from gingugu.config import load_config
    from gingugu.database import Database
    from gingugu.namespaces import NamespaceManager
    from gingugu.storage import MemoryStore

    config = load_config()
    conn = Database(config.db_path).connect()
    store = MemoryStore(conn)
    ns = NamespaceManager(conn, config).get_or_create("proj").id
    many(edge, 5, conn, store, ns, "rejected")
    many(edge, 10, conn, store, ns, "accepted")
    # Pending rows: the B2-class one scores lowest, a tpl=1 one scores highest.
    low = edge(conn, store, ns, "pending", sim=0.81)
    high = edge(conn, store, ns, "pending", template=True, sim=0.95)
    return conn, low, high


def _counts(conn) -> tuple:
    return tuple(
        conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in ("memories", "relations", "proposals")
    )


async def test_bands_action_returns_the_class_table(server, seeded) -> None:
    res = _payload(await server.call_tool("memory_dream", {"action": "bands"}))
    assert res["ok"] is True
    table = {row["class"]: row for row in res["classes"]}
    assert table["edge:tpl=0:xns=0:sim=mid"]["band"] == "B2"
    assert table["edge:tpl=1:xns=0:sim=hi"]["band"] == "B0"
    assert res["params"] == {
        "n_up": 5,
        "n_min": 10,
        "suppress_n_min": 6,
        "suppress_upper": 0.25,
        "z": pytest.approx(1.6449, abs=1e-4),
    }


async def test_bands_on_an_empty_queue(server) -> None:
    res = _payload(await server.call_tool("memory_dream", {"action": "bands"}))
    assert res["ok"] is True
    assert res["classes"] == []


async def test_bands_with_an_unknown_namespace_is_a_structured_error(server) -> None:
    res = _payload(await server.call_tool("memory_dream", {"action": "bands", "namespace": "nope"}))
    assert res["ok"] is False
    assert "not found" in res["error"]


async def test_bands_scoped_to_a_namespace(server, seeded) -> None:
    res = _payload(await server.call_tool("memory_dream", {"action": "bands", "namespace": "proj"}))
    assert res["ok"] is True
    assert sum(row["decided"] for row in res["classes"]) == 15


async def test_bands_writes_nothing(server, seeded) -> None:
    conn, low, high = seeded
    statuses = dict(conn.execute("SELECT id, status FROM proposals").fetchall())
    before = _counts(conn)

    for _ in range(3):
        res = _payload(await server.call_tool("memory_dream", {"action": "bands"}))
        assert res["ok"] is True

    assert _counts(conn) == before
    assert dict(conn.execute("SELECT id, status FROM proposals").fetchall()) == statuses


async def test_slice_1_does_not_reorder_or_annotate_list(server, seeded) -> None:
    _, low, high = seeded
    await server.call_tool("memory_dream", {"action": "bands"})
    listed = _payload(await server.call_tool("memory_dream", {"action": "list", "kind": "edge"}))
    ids = [p["id"] for p in listed["proposals"]]
    # Still score order: the tpl=1 row (0.95) above the B2-class row (0.81).
    assert ids == [high, low]
    for proposal in listed["proposals"]:
        assert proposal["status"] == "pending"
        assert "band" not in proposal and "suggested_relation_type" not in proposal
