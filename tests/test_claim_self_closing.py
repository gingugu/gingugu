"""An open claim closes when the brain already holds its outcome.

Two things settle one: another memory in the namespace records the ref
resolved, no earlier than the claim was made; or a newer memory supersedes the
one making it. Both are read, never written, so undoing the cause reopens the
claim.
"""

from __future__ import annotations

import json
import sqlite3

import pytest


def _payload(result) -> dict:
    return json.loads(result.content[0].text)


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "closing.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "gingugu")
    from gingugu.server import build_server

    return build_server()


async def _call(server, tool: str, **args) -> dict:
    return _payload(await server.call_tool(tool, args))


async def _store(server, title: str, content: str, **extra) -> str:
    out = await _call(
        server, "memory_store", title=title, content=content, type="workflow", **extra
    )
    return out["memory"]["id"]


async def _claims(server) -> dict:
    return (await _call(server, "memory_stats"))["stats"]["claims"]


async def _open_ids(server, mode: str = "open") -> set[str]:
    out = await _call(server, "memory_search", claims=mode)
    return {m["id"] for m in out["memories"]}


@pytest.mark.asyncio
async def test_a_later_resolution_closes_the_claim(server) -> None:
    await _store(server, "log", "PR #10 open, awaiting review")
    await _store(server, "done", "PR #10 merged to main")
    claims = await _claims(server)
    assert (claims["open"], claims["open_actionable"], claims["sample"]) == (0, 0, [])
    assert claims["self_closed"] == 1
    assert await _open_ids(server) == set()


@pytest.mark.asyncio
async def test_superseding_the_memory_closes_its_claims(server) -> None:
    old = await _store(server, "resume 1", "PR #10 open")
    new = await _store(server, "resume 2", "PR #10 open, one approval in")
    await _call(server, "memory_relate", source_id=new, target_id=old, relation_type="supersedes")
    assert await _open_ids(server) == {new}
    assert (await _claims(server))["open"] == 1


@pytest.mark.asyncio
async def test_correcting_the_resolution_reopens_the_claim(server) -> None:
    log = await _store(server, "log", "PR #10 open")
    done = await _store(server, "done", "PR #10 merged")
    assert await _open_ids(server) == set()
    await _call(server, "memory_update", memory_id=done, content="PR #11 merged, not that one")
    assert await _open_ids(server) == {log}


@pytest.mark.asyncio
async def test_deprecating_the_resolution_reopens_the_claim(server) -> None:
    log = await _store(server, "log", "PR #10 open")
    done = await _store(server, "done", "PR #10 merged")
    await _call(server, "memory_update", memory_id=done, confidence="deprecated")
    assert await _open_ids(server) == {log}


@pytest.mark.asyncio
async def test_a_claim_made_after_the_resolution_stays_open_as_contradicted(server) -> None:
    """Reopened, or one of the two is wrong: a person's call, so it is listed."""
    await _store(server, "done", "PR #10 closed")
    log = await _store(server, "reopened", "PR #10 open again")
    claims = await _claims(server)
    assert (claims["open"], claims["contradicted"], claims["self_closed"]) == (1, 1, 0)
    assert await _open_ids(server, "contradicted") == {log}


@pytest.mark.asyncio
async def test_another_repos_same_number_closes_nothing(server) -> None:
    log = await _store(server, "log", "PR #10 open")
    await _store(server, "elsewhere", "VendorOS PR #10 merged")
    assert await _open_ids(server) == {log}


@pytest.mark.asyncio
async def test_a_resolution_in_another_namespace_closes_nothing(server) -> None:
    log = await _store(server, "log", "PR #10 open")
    await _call(server, "memory_namespaces", action="create", name="other")
    await _store(server, "done", "gingugu PR #10 merged", namespace="other")
    assert log in await _open_ids(server)


@pytest.mark.asyncio
async def test_the_write_still_names_what_it_closed(server) -> None:
    log = await _store(server, "log", "PR #10 open")
    out = await _call(
        server, "memory_store", title="done", content="PR #10 merged", type="workflow"
    )
    (hit,) = out["contradicted_memories"]
    assert (hit["id"], hit["closed"]) == (log, True)


@pytest.mark.asyncio
async def test_a_self_closed_ref_counts_as_settled_for_review_hints(server, tmp_path) -> None:
    from gingugu.claim_queries import settled_ref_numbers

    log = await _store(server, "log", "PR #10 open")
    await _store(server, "done", "PR #10 merged")
    conn = sqlite3.connect(tmp_path / "closing.db")
    try:
        assert settled_ref_numbers(conn, [log]) == {log: frozenset({10})}
        assert settled_ref_numbers(conn)[log] == frozenset({10})
    finally:
        conn.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "edit", [{"confidence": "verified"}, {"content": "PR #10 closed. Typo fixed."}]
)
async def test_editing_an_old_outcome_does_not_make_it_newer(server, edit) -> None:
    done = await _store(server, "done", "PR #10 closed")
    log = await _store(server, "reopened", "PR #10 open again")
    out = await _call(server, "memory_update", memory_id=done, **edit)
    assert await _open_ids(server) == {log}
    assert all(not hit["closed"] for hit in out.get("contradicted_memories", []))


@pytest.mark.asyncio
async def test_a_note_edited_to_say_open_again_is_open(server) -> None:
    note = await _store(server, "status", "nothing in flight")
    await _store(server, "done", "PR #10 closed")
    await _call(server, "memory_update", memory_id=note, content="PR #10 open again")
    assert await _open_ids(server) == {note}


@pytest.mark.asyncio
async def test_an_unrelated_edit_does_not_reopen_a_closed_claim(server) -> None:
    log = await _store(server, "log", "PR #10 open")
    await _store(server, "done", "PR #10 merged")
    await _call(server, "memory_update", memory_id=log, content="PR #10 open. Typo fixed.")
    assert await _open_ids(server) == set()


@pytest.mark.asyncio
async def test_a_deprecated_write_closes_nothing_and_says_so(server) -> None:
    log = await _store(server, "log", "PR #10 open")
    out = await _call(
        server,
        "memory_store",
        title="wrong",
        content="PR #10 merged",
        type="workflow",
        confidence="deprecated",
    )
    assert await _open_ids(server) == {log}
    assert all(not hit["closed"] for hit in out.get("contradicted_memories", []))


@pytest.mark.asyncio
async def test_resolve_all_leaves_self_closed_claims_unstamped(server) -> None:
    """Stamping one by hand would stop it reopening when its cause is undone."""
    log = await _store(server, "log", "PR #10 open. PR #20 open")
    done = await _store(server, "done", "PR #10 merged")
    out = await _call(server, "memory_update", memory_id=log, resolve_claims="all")
    assert out["resolved_claims"] == ["gingugu#20"]
    await _call(server, "memory_update", memory_id=done, confidence="deprecated")
    assert await _open_ids(server) == {log}
