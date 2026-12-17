"""memory_context's ``resume`` field and ``max_chars`` budget (decision 2026-12-17;
baseline in bench/v2/context_payload.py: resume top-3 in 1.8% of real startups).

- ``resume``: {namespace: memory}. A resume note carries BOTH ``resume`` and
  ``start-here``; candidates resolve to their supersedes head (which need not
  keep the tags), newest head per namespace, served in full even under compact.
- Other resume notes leave the ranked ``memories`` list; so does the served one.
- ``max_chars`` (default 40,000) bounds the JSON payload. Trim order: drop
  ``namespace_id``, cap tags at 5, then drop ranked memories from the tail. Pins and
  the resume are never trimmed. ``truncated`` says what was cut; ``over_budget``
  says when the exempt part alone does not fit.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

DEFAULT_MAX_CHARS = 40_000


def _payload(result) -> dict:
    return json.loads(result.content[0].text)


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "resume.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "ship")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    from gingugu.server import build_server

    return build_server()


@pytest.fixture
def db(tmp_path):
    return lambda: sqlite3.connect(tmp_path / "resume.db")


async def _store(server, title, *, tags=None, namespace=None, content=None, type="workflow"):
    args = {
        "title": title,
        "content": content or f"body of {title}",
        "type": type,
        "dedupe_check": False,
        "relation_check": False,
    }
    if tags:
        args["tags"] = tags
    if namespace:
        args["namespace"] = namespace
    res = _payload(await server.call_tool("memory_store", args))
    assert res["ok"], res
    return res["memory"]["id"]


def _age(db, *ids: str) -> None:
    """created_at/updated_at one day apart, oldest first, so 'newest' is not a clock race."""
    conn = db()
    base = datetime.now(UTC) - timedelta(days=len(ids) + 1)
    for i, mid in enumerate(ids):
        ts = (base + timedelta(days=i)).isoformat()
        conn.execute(
            "UPDATE memories SET created_at = ?, updated_at = ? WHERE id = ?", (ts, ts, mid)
        )
    conn.commit()
    conn.close()


async def _context(server, **kwargs) -> dict:
    res = _payload(await server.call_tool("memory_context", kwargs))
    assert res["ok"], res
    return res


RESUME = "resume,start-here,session-end"


# --- the resume field -------------------------------------------------------


@pytest.mark.asyncio
async def test_resume_field_serves_the_newest_resume_note_in_full(server, db):
    old = await _store(server, "SESSION END old sail", tags=RESUME)
    new = await _store(server, "RESUME / START HERE new sail", tags=RESUME)
    _age(db, old, new)

    res = await _context(server, compact=True)

    assert res["resume"]["ship"]["id"] == new
    assert res["resume"]["ship"]["content"] == "body of RESUME / START HERE new sail"


@pytest.mark.asyncio
async def test_resume_notes_leave_the_ranked_list(server, db):
    old = await _store(server, "SESSION END old sail", tags=RESUME)
    new = await _store(server, "RESUME / START HERE new sail", tags=RESUME)
    other = await _store(server, "an ordinary decision")
    _age(db, old, new, other)

    res = await _context(server, task_hint="session end sail")

    ranked = {m["id"] for m in res["memories"]}
    assert other in ranked
    assert old not in ranked, "an older resume note must not compete for a ranked slot"
    assert new not in ranked, "the served resume must not be repeated in the ranked list"


@pytest.mark.asyncio
async def test_resume_follows_the_supersedes_chain_to_its_head(server, db):
    tagged = await _store(server, "SESSION END tagged", tags=RESUME)
    head = await _store(server, "SESSION END head without the tags", tags="session-end")
    _age(db, tagged, head)
    rel = _payload(
        await server.call_tool(
            "memory_relate",
            {"source_id": head, "target_id": tagged, "relation_type": "supersedes"},
        )
    )
    assert rel["ok"], rel

    res = await _context(server)

    assert res["resume"]["ship"]["id"] == head


@pytest.mark.asyncio
async def test_resume_tag_alone_is_not_a_resume_note(server):
    """Measured: `resume` alone also tags job-search resumes, rules and reflections."""
    cv = await _store(server, "BUILT the golden resume document", tags="resume,job-search")

    res = await _context(server)

    assert "ship" not in res.get("resume", {})
    assert cv in {m["id"] for m in res["memories"]}, "it is an ordinary memory and stays rankable"


@pytest.mark.asyncio
async def test_deprecated_resume_note_is_not_served(server, db):
    live = await _store(server, "RESUME live", tags=RESUME)
    dead = await _store(server, "RESUME deprecated", tags=RESUME)
    _age(db, live, dead)
    res = _payload(
        await server.call_tool("memory_update", {"memory_id": dead, "confidence": "deprecated"})
    )
    assert res["ok"], res

    assert (await _context(server))["resume"]["ship"]["id"] == live


@pytest.mark.asyncio
async def test_no_resume_note_means_no_resume_entry(server):
    await _store(server, "an ordinary decision")

    res = await _context(server)

    assert res.get("resume", {}) == {}


@pytest.mark.asyncio
async def test_resume_is_served_per_namespace(server, db):
    a = await _store(server, "RESUME ship", tags=RESUME)
    b = await _store(server, "RESUME dock", tags=RESUME, namespace="dock")
    _age(db, a, b)

    res = await _context(server, namespace="ship,dock")

    assert res["resume"]["ship"]["id"] == a
    assert res["resume"]["dock"]["id"] == b


# --- the budget -------------------------------------------------------------


async def _fill(server, n: int, size: int = 900, tags: str = "a,b,c,d,e,f,g,h") -> list[str]:
    return [
        await _store(server, f"filler {i}", content=f"filler {i} " + "x" * size, tags=tags)
        for i in range(n)
    ]


@pytest.mark.asyncio
async def test_payload_under_budget_is_untouched(server):
    await _fill(server, 3)

    res = await _context(server)

    assert "truncated" not in res
    assert all("namespace_id" in m for m in res["memories"])


@pytest.mark.asyncio
async def test_payload_respects_max_chars_and_reports_the_cut(server):
    await _fill(server, 10)

    res = await _context(server, limit=10, max_chars=5_000)

    assert len(json.dumps(res)) <= 5_000
    assert res["truncated"]["dropped"] > 0
    assert len(res["memories"]) == 10 - res["truncated"]["dropped"]


@pytest.mark.asyncio
async def test_redundant_fields_go_before_any_memory(server):
    """Dropping namespace_id alone is enough here, so no memory may be cut."""
    await _fill(server, 6, size=50)
    full = await _context(server, limit=6)
    saved = sum(len(json.dumps({"namespace_id": m["namespace_id"]})) for m in full["memories"])

    res = await _context(server, limit=6, max_chars=len(json.dumps(full)) - saved // 2)

    assert len(res["memories"]) == len(full["memories"])
    assert all("namespace_id" not in m for m in res["memories"])
    assert res["truncated"]["dropped"] == 0
    assert "namespace_id" in res["truncated"]["fields"]


TAG_CAP = 5


@pytest.mark.asyncio
async def test_tags_are_capped_before_any_memory(server):
    """Second trim step: tags capped at TAG_CAP, still before any memory is cut.

    The budget is set between "namespace_id dropped" and "namespace_id dropped
    AND tags capped", and it pays for the ``truncated`` report itself, which
    counts toward the budget like every other key.
    """
    many = ",".join(f"tag-number-{i:02d}" for i in range(20))
    await _fill(server, 6, size=50, tags=many)
    full = await _context(server, limit=6)
    no_ns = sum(len(json.dumps({"namespace_id": m["namespace_id"]})) for m in full["memories"])
    extra_tags = sum(len(json.dumps(m["tags"][TAG_CAP:])) for m in full["memories"])
    report = len(
        json.dumps(
            {"truncated": {"dropped": 0, "fields": ["namespace_id"], "tags_capped_at": TAG_CAP}}
        )
    )
    assert extra_tags > 4 * report, "the fixture must give the tag step real room"

    res = await _context(
        server, limit=6, max_chars=len(json.dumps(full)) - no_ns - extra_tags // 2 + report
    )

    assert len(res["memories"]) == len(full["memories"])
    assert all(len(m["tags"]) <= TAG_CAP for m in res["memories"])
    assert res["truncated"]["dropped"] == 0
    assert res["truncated"]["tags_capped_at"] == TAG_CAP


@pytest.mark.asyncio
async def test_ranked_memories_are_dropped_from_the_tail(server):
    await _fill(server, 8)
    full = await _context(server, limit=8)

    res = await _context(server, limit=8, max_chars=len(json.dumps(full)) // 2)

    assert res["truncated"]["dropped"] > 0
    kept = [m["id"] for m in res["memories"]]
    assert kept == [m["id"] for m in full["memories"]][: len(kept)]


@pytest.mark.asyncio
async def test_pins_and_resume_are_never_trimmed(server, db):
    pin = await _store(server, "the constitution", content="rule " * 400)
    assert _payload(await server.call_tool("memory_update", {"memory_id": pin, "pinned": True}))[
        "ok"
    ]
    resume = await _store(server, "RESUME big", tags=RESUME, content="state " * 400)
    await _fill(server, 5)

    res = await _context(server, max_chars=1_000)

    assert pin in {m["id"] for m in res["memories"]}
    assert res["resume"]["ship"]["id"] == resume
    assert res["over_budget"]["max_chars"] == 1_000
    assert res["over_budget"]["pinned_chars"] > 0
    assert res["over_budget"]["resume_chars"] > 0


@pytest.mark.asyncio
async def test_default_budget_is_40k(server):
    await _fill(server, 60, size=1_500)

    res = await _context(server, limit=60)

    assert len(json.dumps(res)) <= DEFAULT_MAX_CHARS
    assert res["truncated"]["dropped"] > 0


@pytest.mark.asyncio
async def test_max_chars_must_be_positive(server):
    res = _payload(await server.call_tool("memory_context", {"max_chars": 0}))

    assert res["ok"] is False
