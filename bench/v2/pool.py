"""Candidate pooling for bench v2: who got to nominate memories for judging.

The judge can only grade what it is shown, so the answer key is only as good as
the pool. Several independent retrievers each nominate their top-k, and the
union is judged. Every retriever here is read-only and honours the question's
``asked_at`` so a memory written after the question was asked is never offered.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Mapping

from gingugu import search as search_mod
from gingugu.embeddings import cosine, unpack

from .schema import Question

Retriever = Callable[[Question, int], list[str]]

_ACT_SIGNALS = ("fetch", "update", "relate")


def build_pool(
    question: Question, retrievers: Mapping[str, Retriever], k: int
) -> dict[str, list[str]]:
    """Union of top-k lists, interleaved by rank; value lists the nominating retrievers."""
    lists = {name: retrievers[name](question, k)[:k] for name in sorted(retrievers)}
    pool: dict[str, list[str]] = {}
    for rank in range(max((len(v) for v in lists.values()), default=0)):
        for name, ids in lists.items():
            if rank < len(ids):
                pool.setdefault(ids[rank], []).append(name)
    return pool


def _namespace_ids(conn: sqlite3.Connection, names: tuple[str, ...]) -> list[str]:
    marks = ",".join("?" for _ in names)
    rows = conn.execute(f"SELECT id FROM namespaces WHERE name IN ({marks})", names).fetchall()
    return [r["id"] for r in rows]


def search_retriever(
    conn: sqlite3.Connection, *, embedder, weights: dict[str, float], decay_lambda: float
) -> Retriever:
    """The production hybrid search, time-boxed to the question's asked_at."""

    def run(question: Question, k: int) -> list[str]:
        ns: str | list[str] | None = None
        if question.namespaces:
            ids = _namespace_ids(conn, question.namespaces)
            if not ids:
                return []
            ns = ids[0] if len(ids) == 1 else ids
        found = search_mod.search(
            conn,
            query=question.query,
            namespace_id=ns,
            limit=k,
            weights=weights,
            decay_lambda=decay_lambda,
            embedder=embedder,
            created_before=question.asked_at,
        )
        return [m.id for m in found]

    return run


def dense_retriever(conn: sqlite3.Connection, embedder) -> Retriever:
    """Brute-force cosine over stored embeddings, independent of FTS and decay."""

    # Decoded once, on first use: a run asks ~1,400 questions of a frozen corpus,
    # and re-reading and unpacking every vector per question was the whole cost.
    rows: list[tuple[str, str, str, list[float]]] = []

    def load() -> None:
        sql = (
            "SELECT m.id, n.name AS ns, m.created_at, e.embedding FROM memory_embeddings e "
            "JOIN memories m ON m.id = e.memory_id JOIN namespaces n ON n.id = m.namespace_id "
            "WHERE m.confidence != 'deprecated'"
        )
        rows.extend(
            (r["id"], r["ns"], r["created_at"], unpack(r["embedding"])) for r in conn.execute(sql)
        )

    def run(question: Question, k: int) -> list[str]:
        vec = embedder.encode(question.query)
        if vec is None:
            return []
        if not rows:
            load()
        names = set(question.namespaces)
        scored = [
            (-cosine(vec, emb), mid)
            for mid, ns, created, emb in rows
            if len(emb) == len(vec)
            and (not names or ns in names)
            and (not question.asked_at or created < question.asked_at)
        ]
        scored.sort()
        return [mid for _, mid in scored[:k]]

    return run


def _log_id(question: Question) -> str | None:
    prefix = "query_log:"
    if question.source and question.source.startswith(prefix):
        return question.source[len(prefix) :]
    return None


def logged_retriever(conn: sqlite3.Connection) -> Retriever:
    """What the original query actually returned (and surfaced as extras) when it ran."""

    def run(question: Question, k: int) -> list[str]:
        qid = _log_id(question)
        if qid is None:
            return []
        row = conn.execute(
            "SELECT result_ids, extra_ids FROM query_log WHERE id = ?", (qid,)
        ).fetchone()
        if row is None:
            return []
        out: list[str] = []
        for col in ("result_ids", "extra_ids"):
            for mid in json.loads(row[col] or "[]"):
                if mid not in out:
                    out.append(mid)
        return out[:k]

    return run


def acted_retriever(conn: sqlite3.Connection) -> Retriever:
    """Memories the agent went on to fetch, update or relate after this query."""

    def run(question: Question, k: int) -> list[str]:
        qid = _log_id(question)
        if qid is None:
            return []
        marks = ",".join("?" for _ in _ACT_SIGNALS)
        rows = conn.execute(
            f"SELECT memory_id FROM query_acts WHERE query_id = ? AND act IN ({marks}) "
            "ORDER BY created_at, id",
            (qid, *_ACT_SIGNALS),
        ).fetchall()
        out: list[str] = []
        for r in rows:
            if r["memory_id"] not in out:
                out.append(r["memory_id"])
        return out[:k]

    return run
