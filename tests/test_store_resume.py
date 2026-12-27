"""memory_store's side of the resume-note contract (read side: context_resume.py).

A resume note is served by ``memory_context`` only when it carries BOTH ``resume``
and ``start-here``. Leaving that to the writer failed in practice (2026-12-20: a
sink note tagged ``resume`` alone, so the session after it was handed the note
before). So the server owns the contract at write time:

- ``resume=True`` adds both tags and relates the new note **supersedes** the
  namespace's current resume head, found before the new note exists.
- A note tagged ``resume`` without ``start-here`` gets a ``resume_warning``: it
  will not be served, and the writer learns that while the note is in hand.
"""

from __future__ import annotations

import json
import sqlite3

import pytest


def _payload(result) -> dict:
    return json.loads(result.content[0].text)


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "store-resume.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "ship")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    from gingugu.server import build_server

    return build_server()


@pytest.fixture
def db(tmp_path):
    return lambda: sqlite3.connect(tmp_path / "store-resume.db")


async def _store(server, title, **extra) -> dict:
    args = {
        "title": title,
        "content": f"body of {title}",
        "type": "workflow",
        "dedupe_check": False,
        "relation_check": False,
        **extra,
    }
    res = _payload(await server.call_tool("memory_store", args))
    assert res["ok"], res
    return res


async def _served(server, namespace="ship") -> str | None:
    res = _payload(await server.call_tool("memory_context", {"namespace": namespace}))
    assert res["ok"], res
    note = res["resume"].get(namespace)
    return note["id"] if note else None


def _supersedes(db, source_id: str) -> list[str]:
    with db() as conn:
        rows = conn.execute(
            "SELECT target_id FROM relations WHERE source_id = ? AND relation_type = 'supersedes'",
            (source_id,),
        ).fetchall()
    return [r[0] for r in rows]


async def test_resume_true_adds_both_tags_and_keeps_the_callers(server):
    res = await _store(server, "sink note", tags="rebuild,resume", resume=True)

    tags = res["memory"]["tags"]
    assert {"resume", "start-here", "rebuild"} <= set(tags)
    assert len(tags) == len(set(tags))


async def test_resume_true_supersedes_the_current_resume(server, db):
    old = await _store(server, "old sink", tags="resume,start-here")
    new = await _store(server, "new sink", resume=True)

    assert new["resume"] == {"supersedes": old["memory"]["id"]}
    assert _supersedes(db, new["memory"]["id"]) == [old["memory"]["id"]]
    assert await _served(server) == new["memory"]["id"]


async def test_resume_true_with_no_previous_resume_supersedes_nothing(server, db):
    new = await _store(server, "first sink", resume=True)

    assert new["resume"] == {"supersedes": None}
    assert _supersedes(db, new["memory"]["id"]) == []
    assert await _served(server) == new["memory"]["id"]


async def test_resume_true_supersedes_the_chain_head_not_the_tagged_ancestor(server, db):
    tagged = await _store(server, "tagged sink", tags="resume,start-here")
    head = await _store(server, "untagged follow-up")
    await server.call_tool(
        "memory_relate",
        {
            "source_id": head["memory"]["id"],
            "target_id": tagged["memory"]["id"],
            "relation_type": "supersedes",
        },
    )

    new = await _store(server, "next sink", resume=True)

    assert new["resume"] == {"supersedes": head["memory"]["id"]}


async def test_resume_true_leaves_other_namespaces_alone(server, db):
    other = await _store(server, "other repo sink", tags="resume,start-here", namespace="dock")
    new = await _store(server, "this repo sink", resume=True)

    assert new["resume"] == {"supersedes": None}
    assert await _served(server, "dock") == other["memory"]["id"]


async def test_resume_tag_without_start_here_warns_and_is_not_served(server):
    old = await _store(server, "proper sink", tags="resume,start-here")
    bad = await _store(server, "half-tagged sink", tags="resume,release")

    assert "start-here" in bad["resume_warning"]
    assert "resume=True" in bad["resume_warning"]
    assert await _served(server) == old["memory"]["id"]


async def test_resume_tag_is_matched_after_normalization(server):
    bad = await _store(server, "shouty sink", tags="RESUME")

    assert "resume_warning" in bad


@pytest.mark.parametrize("tags", [None, "release,rebuild", "resume,start-here"])
async def test_no_warning_when_the_note_is_not_a_half_tagged_resume(server, tags):
    res = await _store(server, "plain note", **({"tags": tags} if tags else {}))

    assert "resume_warning" not in res
    assert "resume" not in res


async def test_resume_true_never_warns(server):
    res = await _store(server, "sink", tags="resume", resume=True)

    assert "resume_warning" not in res


def test_the_sink_skill_teaches_resume_true():
    from gingugu.bootstrap._files import read_template

    section = read_template("sink-the-ship.md.tmpl").split("## Leave a resume note")[1]
    assert "resume=True" in section
