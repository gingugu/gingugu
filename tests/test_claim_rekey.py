"""A closure recorded by hand survives its claim moving to another repo.

The extractor learning that "sidecar PR #7" is the sidecar's #7 changes the
claim's key, not the fact that a person already closed it.
"""

from __future__ import annotations

import sqlite3

import pytest

from gingugu import claim_sync
from gingugu.claim_rederive import rederive_claims
from gingugu.claims import Claim
from gingugu.migrations import migrate

NOW = "2026-01-01T00:00:00+00:00"


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    migrate(c)
    for ns in ("api-gateway", "acme-copilot-sidecar"):
        c.execute(
            "INSERT INTO namespaces(id, name, created_at, updated_at) VALUES (?,?,?,?)",
            (ns, ns, NOW, NOW),
        )
    yield c
    c.close()


def _old_claims(conn, content: str, *refs: str) -> None:
    """A memory whose stored claims were keyed by an older extractor."""
    conn.execute(
        "INSERT INTO memories(id, namespace_id, type, title, content, confidence, "
        "created_at, updated_at, last_accessed, access_count) "
        "VALUES ('m','api-gateway','workflow','t',?,'verified',?,?,?,0)",
        (content, NOW, NOW, NOW),
    )
    claims = [Claim("pr", ref, "open", "old") for ref in refs]
    claim_sync.sync_claims(conn, "m", claims, now=NOW)


def _rows(conn) -> dict[str, bool]:
    rows = conn.execute("SELECT ref, resolved_at FROM memory_claims").fetchall()
    return {r["ref"]: r["resolved_at"] is not None for r in rows}


def _close(conn, ref: str) -> None:
    assert claim_sync.mark_resolved(conn, memory_id="m", ref=ref, resolved_by=None, now=NOW)


def test_a_hand_closure_follows_the_ref_to_its_repo(conn) -> None:
    _old_claims(conn, "sidecar PR #7 open", "api-gateway#7")
    _close(conn, "api-gateway#7")
    rederive_claims(conn)
    assert _rows(conn) == {"acme-copilot-sidecar#7": True}


def test_a_ref_the_memory_already_holds_keeps_its_own_closure(conn) -> None:
    _old_claims(conn, "sidecar PR #7 open", "api-gateway#7", "acme-copilot-sidecar#7")
    _close(conn, "api-gateway#7")
    rederive_claims(conn)
    assert _rows(conn) == {"acme-copilot-sidecar#7": False}


def test_a_number_now_split_across_two_repos_is_not_guessed(conn) -> None:
    text = "sidecar PR #7 open. VendorOS PR #7 open"
    _old_claims(conn, text, "api-gateway#7")
    _close(conn, "api-gateway#7")
    rederive_claims(conn)
    assert _rows(conn) == {"acme-copilot-sidecar#7": False, "VendorOS#7": False}


def test_a_re_read_claim_is_dated_by_its_memory_not_by_the_migration(conn) -> None:
    """Closing compares claim dates, so a re-read must not make old prose new."""
    _old_claims(conn, "sidecar PR #7 open. PR #8 open", "api-gateway#8")
    conn.execute("UPDATE memory_claims SET created_at = '2026-06-01T00:00:00+00:00'")
    rederive_claims(conn)
    dates = {r[0] for r in conn.execute("SELECT created_at FROM memory_claims")}
    assert dates == {NOW}
