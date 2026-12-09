"""Seed helpers for the governance-bands tests: proposal rows with a chosen class.

Rows are written straight into ``proposals`` so a test controls ``status`` and
``decided_at`` exactly - ``ProposalQueue.decide`` stamps the wall clock, and the
streak rule is about order. Every row gets fresh memories because the identity
index allows one proposal per (kind, subject, object).
"""

from __future__ import annotations

import itertools
import json
import sqlite3
import uuid

from gingugu.models import MemoryType
from gingugu.storage import MemoryStore

TEMPLATE_A = "Reflection (2026-08-17, 16th sail): one"
TEMPLATE_B = "Reflection (2026-09-10, 20th sail): two"
PLAIN_A = "deploy rollback notes"
PLAIN_B = "release checklist notes"

_clock = itertools.count()


def tick() -> str:
    """A strictly increasing decided_at, so insertion order is not the order."""
    n = next(_clock)
    return f"2026-09-04T{n // 3600 % 24:02d}:{n // 60 % 60:02d}:{n % 60:02d}+00:00"


def _mem(store: MemoryStore, ns_id: str, title: str) -> str:
    return store.create(namespace_id=ns_id, type=MemoryType.FACT, title=title, content="c").id


def _insert(
    conn: sqlite3.Connection,
    *,
    kind: str,
    ns_id: str,
    subject: str,
    obj: str | None,
    score: float,
    evidence: dict,
    status: str,
    decided_at: str | None,
    pid: str | None,
) -> str:
    pid = pid or str(uuid.uuid4())
    conn.execute(
        "INSERT INTO proposals(id, pass_name, kind, namespace_id, subject_id, object_id,"
        " score, evidence, status, created_at, decided_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            pid,
            {"edge": "orphans", "cluster": "clusters", "core": "centrality"}[kind],
            kind,
            ns_id,
            subject,
            obj,
            score,
            json.dumps(evidence, sort_keys=True),
            status,
            "2026-09-03T00:00:00+00:00",
            decided_at,
        ),
    )
    conn.commit()
    return pid


def edge(
    conn,
    store,
    ns_id,
    status,
    *,
    template=False,
    sim=0.85,
    decided_at=None,
    pid=None,
    other_ns_id=None,
):
    """One edge proposal. ``template`` makes it ``tpl=1``; default class is
    ``edge:tpl=0:xns=0:sim=mid``."""
    a, b = (TEMPLATE_A, TEMPLATE_B) if template else (PLAIN_A, PLAIN_B)
    subject = _mem(store, ns_id, a)
    obj = _mem(store, other_ns_id or ns_id, b)
    if status != "pending" and decided_at is None:
        decided_at = tick()
    return _insert(
        conn,
        kind="edge",
        ns_id=ns_id,
        subject=subject,
        obj=obj,
        score=sim,
        evidence={
            "similarity": sim,
            "orphan_title": a,
            "candidate_title": b,
            "relation_type": None,
        },
        status=status,
        decided_at=decided_at,
        pid=pid,
    )


def cluster(conn, store, ns_id, status, *, size=5, namespaces=None, decided_at=None):
    """One cluster proposal; default class ``cluster:size=m:xns=0``."""
    anchor = _mem(store, ns_id, "anchor")
    if status != "pending" and decided_at is None:
        decided_at = tick()
    return _insert(
        conn,
        kind="cluster",
        ns_id=ns_id,
        subject=anchor,
        obj=None,
        score=1.0,
        evidence={
            "size": size,
            "members": [anchor] * size,
            "namespaces": namespaces or ["proj"],
        },
        status=status,
        decided_at=decided_at,
        pid=None,
    )


def core(conn, store, ns_id, status, *, rank=2, decided_at=None):
    """One core proposal; the class depends on ``ns_id``'s name and ``rank``."""
    subject = _mem(store, ns_id, "a rule")
    if status != "pending" and decided_at is None:
        decided_at = tick()
    return _insert(
        conn,
        kind="core",
        ns_id=ns_id,
        subject=subject,
        obj=None,
        score=1.0,
        evidence={"rank_position": rank, "pagerank": 0.01},
        status=status,
        decided_at=decided_at,
        pid=None,
    )


def many(fn, n, *args, **kwargs) -> list[str]:
    return [fn(*args, **kwargs) for _ in range(n)]


def by_class(table: list[dict]) -> dict[str, dict]:
    return {row["class"]: row for row in table}
