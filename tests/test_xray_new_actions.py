"""Self-test G3/G4/S3: overview's test_only, the importers action, and summary mode.

Gaps the 2026-12-17 dead-code scan had to work around outside X-ray (bench/xray):

- G3: overview's ``unreachable`` treats tests as roots, so code only tests keep
  alive was invisible. ``store.overview`` adds ``test_only`` (non-test files no
  entry point reaches but a test does, packages excluded, paged with the same
  limit/offset as ``unreachable``) and ``test_only_total``; both None when the
  snapshot has no entry point.
- G4: in remote mode the snapshot lives on the brain and nothing returned direct
  importers. ``store.importers(conn, snapshot_id, files)`` and ``code_xray
  action="importers" files=...`` return, per known file, its direct importers and
  direct imports (``path``, ``kind``, ``certain``; implicit edges and package nodes
  left out, like ``overview``'s ``imported_by``) with totals, plus ``unknown`` for
  names not in the snapshot. Like ``blast`` it is answered from the snapshot, so it
  works under ``gingugu serve`` with a fingerprint and through the proxy.
- S3: a full ``surface`` answer was 125 KB. ``code_xray`` takes ``summary=True``:
  any answer keeps its scalars, ``totals``, ``text``, ``caveat``, ``freshness`` and
  ``snapshot``, and drops every list and every other nested object
  (``xray.summary.shrink``). The default is unchanged.
"""

from __future__ import annotations

import json
import sqlite3
import uuid

import pytest

from gingugu.migrations import migrate
from gingugu.models import utcnow_iso
from gingugu.xray import store, summary
from tests.test_xray_tool import _payload, _repo


def _brain(files, edges):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    migrate(conn)
    ns, now = str(uuid.uuid4()), utcnow_iso()
    conn.execute(
        "INSERT INTO namespaces(id, name, created_at, updated_at) VALUES (?, 'n', ?, ?)",
        (ns, now, now),
    )
    body = {
        "fingerprint": "b" * 64,
        "extractor_version": 1,
        "commit": None,
        "files": [{"path": p, "is_test": t, "is_entry": e} for p, t, e in files],
        "edges": [
            {"src": s, "dst": d, "kind": "module", "certain": True, "implicit": i}
            for s, d, i in edges
        ],
        "unresolved": 0,
        "dynamic": 0,
        "external": 0,
        "parse_errors": [],
        "skipped": [],
    }
    return conn, store.ingest(conn, ns, body)["snapshot_id"]


FILES = [
    ("main.py", False, True),
    ("a.py", False, False),
    ("b.py", False, False),
    ("c.py", False, False),
    ("tests/test_b.py", True, False),
]
EDGES = [("main.py", "a.py", False), ("tests/test_b.py", "b.py", False), ("b.py", "a.py", False)]


def test_overview_names_what_only_tests_keep_alive():
    conn, sid = _brain(FILES, EDGES)
    ov = store.overview(conn, sid)
    assert ov["unreachable"] == ["c.py"]
    assert ov["test_only"] == ["b.py"] and ov["test_only_total"] == 1


def test_overview_test_only_is_none_without_entries():
    conn, sid = _brain([(p, t, False) for p, t, _ in FILES], EDGES)
    ov = store.overview(conn, sid)
    assert ov["test_only"] is None and ov["test_only_total"] is None


def test_importers_lists_direct_neighbours_both_ways():
    conn, sid = _brain(FILES, EDGES)
    out = store.importers(conn, sid, ["a.py", "b.py", "nope.py"])
    a, b = out["files"]
    assert a["path"] == "a.py" and a["importers_total"] == 2
    assert {i["path"] for i in a["importers"]} == {"main.py", "b.py"}
    assert a["imports"] == [] and a["imports_total"] == 0
    assert [i["path"] for i in b["imports"]] == ["a.py"]
    assert {"path", "kind", "certain"} <= set(a["importers"][0])
    assert out["unknown"] == ["nope.py"]


def test_importers_leaves_implicit_edges_out():
    conn, sid = _brain(FILES, [("main.py", "a.py", True), ("b.py", "a.py", False)])
    a = store.importers(conn, sid, ["a.py"])["files"][0]
    assert [i["path"] for i in a["importers"]] == ["b.py"]


def test_shrink_keeps_scalars_totals_and_text_and_drops_rows():
    big = {
        "ok": True,
        "freshness": "current",
        "entries": [{"x": 1}] * 500,
        "unreached": [1, 2],
        "totals": {"entries": 500},
        "text": "GINGUGU X-RAY SURFACE: ...",
        "caveat": "c",
        "snapshot": {"id": "s"},
        "coverage": {"resolved": 1},
    }
    small = summary.shrink(big)
    assert small == {
        "ok": True,
        "freshness": "current",
        "totals": {"entries": 500},
        "text": "GINGUGU X-RAY SURFACE: ...",
        "caveat": "c",
        "snapshot": {"id": "s"},
        "summary": True,
    }
    assert summary.shrink({"ok": False, "error": "x"}) == {"ok": False, "error": "x"}


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "repo")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    from gingugu.server import build_server

    return build_server()


async def _x(server, **args) -> dict:
    return _payload(await server.call_tool("code_xray", args))


async def test_the_importers_action_answers_from_the_snapshot(server, tmp_path):
    repo = _repo(tmp_path)
    out = await _x(server, action="importers", files="pkg/core.py", path=str(repo))
    assert out["ok"], out
    f = out["files"][0]
    assert f["path"] == "pkg/core.py" and [i["path"] for i in f["importers"]] == ["pkg/svc.py"]
    assert (await _x(server, action="importers", path=str(repo)))["ok"] is False


async def test_overview_through_the_tool_carries_test_only(server, tmp_path):
    out = await _x(server, action="overview", path=str(_repo(tmp_path)))
    assert "test_only" in out and "test_only_total" in out


async def test_summary_mode_shrinks_any_action(server, tmp_path, monkeypatch):
    repo = str(_repo(tmp_path))
    full = await _x(server, action="surface", path=repo)
    small = await _x(server, action="surface", path=repo, summary=True)
    assert small["summary"] is True and "entries" not in small and small["text"] == full["text"]
    assert len(json.dumps(small)) < len(json.dumps(full))
    ov = await _x(server, action="overview", path=repo, summary=True)
    assert "top" not in ov and "roots" not in ov and ov["ok"]
