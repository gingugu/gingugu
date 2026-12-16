"""Track E: a LongMemEval adapter, so our retrieval gets a public, comparable number.

Our own tracks measure against questions we mined ourselves. LongMemEval is the
outside yardstick: each question ships its own haystack of chat sessions and the
ids of the sessions holding the evidence. The adapter ingests one memory per
session into a fresh in-memory brain, asks the question through the production
search path, and scores the ranked session ids with the official retrieval
metrics (binary relevance). Abstention questions (``_abs``) have no gold
session and are skipped, as the official evaluation does.
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from gingugu import search as search_mod
from gingugu.config import _DEFAULT_WEIGHTS, Config
from gingugu.database import migrate
from gingugu.embeddings import EmbeddingProvider, NullEmbeddingProvider
from gingugu.models import Confidence, MemoryType
from gingugu.namespaces import NamespaceManager
from gingugu.storage import MemoryStore

Retrieve = Callable[["Instance", int], list[str]]


@dataclass(frozen=True)
class Instance:
    question_id: str
    question_type: str
    question: str
    question_date: str
    sessions: tuple[tuple[str, str, list[dict[str, Any]]], ...]
    answer_session_ids: tuple[str, ...]
    abstention: bool


def load_instances(path: str | Path) -> list[Instance]:
    with open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    out: list[Instance] = []
    for r in raw:
        sessions = tuple(
            (sid, date, turns)
            for sid, date, turns in zip(
                r["haystack_session_ids"],
                r["haystack_dates"],
                r["haystack_sessions"],
                strict=True,
            )
        )
        out.append(
            Instance(
                question_id=r["question_id"],
                question_type=r["question_type"],
                question=r["question"],
                question_date=r["question_date"],
                sessions=sessions,
                answer_session_ids=tuple(r.get("answer_session_ids") or ()),
                abstention="_abs" in r["question_id"],
            )
        )
    return out


def session_text(turns: Sequence[dict[str, Any]]) -> str:
    return "\n".join(f"{t['role']}: {t['content']}" for t in turns)


def parse_lme_date(s: str) -> str:
    """'2023/05/30 (Tue) 10:00' -> '2023-05-30T10:00:00+00:00'."""
    date_part, _, rest = s.partition(" (")
    time_part = rest.partition(") ")[2] or "00:00"
    dt = datetime.strptime(f"{date_part} {time_part}", "%Y/%m/%d %H:%M")
    return dt.strftime("%Y-%m-%dT%H:%M:00+00:00")


def _title(session_id: str, turns: Sequence[dict[str, Any]]) -> str:
    for t in turns:
        if t.get("role") == "user" and t.get("content"):
            return t["content"][:80]
    return f"session {session_id}"


def build_store(
    inst: Instance, embedder: EmbeddingProvider | None
) -> tuple[sqlite3.Connection, dict[str, str]]:
    """One memory per session, backdated to the session date (plain SQL, harness-only)."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    migrate(conn)
    cfg = Config(
        db_path=Path(":memory:"),
        namespace=None,
        namespace_path=None,
        auto_context_limit=10,
        decay_lambda=0.01,
    )
    ns = NamespaceManager(conn, cfg).get_or_create("lme")
    store = MemoryStore(conn, embedder=embedder or NullEmbeddingProvider())
    sid_to_mid: dict[str, str] = {}
    for sid, date, turns in inst.sessions:
        mem = store.create(
            namespace_id=ns.id,
            type=MemoryType("context"),
            title=_title(sid, turns),
            content=session_text(turns),
            confidence=Confidence("verified"),
        )
        stamp = parse_lme_date(date)
        conn.execute(
            "UPDATE memories SET created_at = ?, updated_at = ?, last_accessed = ?, "
            "last_confirmed = CASE WHEN last_confirmed IS NULL THEN NULL ELSE ? END "
            "WHERE id = ?",
            (stamp, stamp, stamp, stamp, mem.id),
        )
        sid_to_mid[sid] = mem.id
    conn.commit()
    return conn, sid_to_mid


def search_sessions(
    inst: Instance,
    k: int,
    embedder: EmbeddingProvider | None,
    weights: dict[str, float] | None = None,
    decay_lambda: float = 0.01,
) -> list[str]:
    conn, sid_to_mid = build_store(inst, embedder)
    try:
        found = search_mod.search(
            conn,
            query=inst.question,
            limit=k,
            weights=weights if weights else dict(_DEFAULT_WEIGHTS),
            decay_lambda=decay_lambda,
            embedder=embedder,
        )
    finally:
        conn.close()
    mid_to_sid = {m: s for s, m in sid_to_mid.items()}
    return [mid_to_sid[m.id] for m in found if m.id in mid_to_sid]


def recall_any(gold: set[str], ranked: Sequence[str], k: int) -> float:
    return 1.0 if gold & set(ranked[:k]) else 0.0


def recall_all(gold: set[str], ranked: Sequence[str], k: int) -> float:
    return 1.0 if gold and gold <= set(ranked[:k]) else 0.0


def ndcg_any(gold: set[str], ranked: Sequence[str], k: int) -> float:
    if not gold:
        return 0.0
    dcg = sum(1 / math.log2(i + 2) for i, sid in enumerate(ranked[:k]) if sid in gold)
    idcg = sum(1 / math.log2(i + 2) for i in range(min(len(gold), k)))
    return dcg / idcg


def _block(rows: list[dict[str, float]], ks: Sequence[int]) -> dict[str, float]:
    block: dict[str, float] = {"questions": len(rows)}
    for key in (f"{m}@{k}" for k in ks for m in ("recall_any", "recall_all", "ndcg_any")):
        block[key] = sum(r[key] for r in rows) / len(rows) if rows else 0.0
    return block


def evaluate(
    instances: Sequence[Instance], retrieve: Retrieve, ks: Sequence[int] = (5, 10)
) -> dict[str, Any]:
    rows: list[tuple[str, dict[str, float]]] = []
    skipped = 0
    for inst in instances:
        if inst.abstention:
            skipped += 1
            continue
        ranked = retrieve(inst, max(ks))
        gold = set(inst.answer_session_ids)
        row: dict[str, float] = {}
        for k in ks:
            row[f"recall_any@{k}"] = recall_any(gold, ranked, k)
            row[f"recall_all@{k}"] = recall_all(gold, ranked, k)
            row[f"ndcg_any@{k}"] = ndcg_any(gold, ranked, k)
        rows.append((inst.question_type, row))
    types = sorted({t for t, _ in rows})
    return {
        "all": _block([r for _, r in rows], ks),
        "by_type": {t: _block([r for tt, r in rows if tt == t], ks) for t in types},
        "skipped_abstention": skipped,
    }


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="LongMemEval retrieval benchmark (track E)")
    ap.add_argument("--data", required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-embeddings", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--embed-cache", help="sqlite file caching session vectors across runs")
    args = ap.parse_args(argv)

    instances = load_instances(args.data)[: args.limit]
    embedder: EmbeddingProvider | None = None
    if not args.no_embeddings:
        from gingugu.embeddings import FastEmbedProvider

        embedder = FastEmbedProvider()
        if args.embed_cache:
            from .embed_cache import CachedEmbedder

            embedder = CachedEmbedder(embedder, args.embed_cache)
    done = 0

    def retrieve(inst: Instance, k: int) -> list[str]:
        nonlocal done
        done += 1
        if done % 25 == 0:
            print(f"[lme] {done} questions", file=sys.stderr)
        return search_sessions(inst, k, embedder)

    text = json.dumps(evaluate(instances, retrieve), indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
