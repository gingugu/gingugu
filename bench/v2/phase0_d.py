"""Phase 0, track D: where each probe's target is lost, and what each knob does.

For every probe the target's rank is traced through BM25 -> semantic -> fused
relevance -> composite score -> final list. A miss is bucketed by the FIRST
stage that put it out of reach, so the buckets add up and point at one place.

    python -m bench.v2.phase0_d --db <snapshot.db> --out bench/local/v2

Rig check first: at production knobs the replica must return exactly what
``search()`` returns, for every probe. Mismatches are counted and reported;
a non-zero count means the attribution is not describing production.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from pathlib import Path

from gingugu import search as search_mod
from gingugu.config import _DEFAULT_WEIGHTS

from .knobs import DEFAULT, prepare, rank
from .pool import _namespace_ids
from .probes import LABELS_FILE, QUESTIONS_FILE, kind_of
from .schema import load_questions
from .sweep import BASE, MAX_COHORT, configs, summarize

FTS_DEPTH = 1000
DECAY_LAMBDA = 0.01
REL_ONLY = {"relevance": 1.0, "freshness": 0.0, "access": 0.0, "confidence": 0.0}
METRICS = ("rr", "hit@1", "hit@10")


def bucket(target: str, prep_bm25: list[str], t) -> str:
    """The first stage that lost a target missing from the final top 10."""
    full = prep_bm25.index(target) + 1 if target in prep_bm25 else None
    if full is None:
        return "not_in_fts" if target not in t.sem_rank else "sem_only_ranked_low"
    if target not in t.bm25_rank:
        return "fts_beyond_pool" if target not in t.sem_rank else "beyond_pool_sem_low"
    if t.fused_rank[target] > 10:
        return "fusion_out" if full <= 10 else "pool_not_lifted"
    if t.composite_rank[target] > 10:
        return "composite_out"
    return "supersession_out"


def _score(target: str, final: list[str]) -> dict[str, float]:
    r = final.index(target) + 1 if target in final else None
    return {"rr": 1.0 / r if r else 0.0, "hit@1": float(r == 1), "hit@10": float(r is not None)}


def run(
    conn: sqlite3.Connection,
    out: Path,
    embedder,
    limit: int | None = None,
    live: bool = False,
    grid: str = "knobs",
) -> dict:
    qs = load_questions(out / QUESTIONS_FILE)[:limit]
    labels = json.loads((out / LABELS_FILE).read_text())
    if live:
        # Since 0.64.0 a superseded target is served as its newest version, by
        # design; a probe aimed at it scores that as a miss. Measured: 284 of
        # 1,006 probes. ``live`` keeps only probes whose target is current.
        qs = [q for q in qs if not _superseded(conn, next(iter(labels[q.id])))]
    w = dict(_DEFAULT_WEIGHTS)
    cfgs = configs(grid)
    scores = {name: {m: [] for m in METRICS} for name in [*cfgs, "rel_only"]}
    rows, mismatches = [], 0
    for q in qs:
        (target,) = labels[q.id]
        ids = _namespace_ids(conn, q.namespaces) if q.namespaces else []
        ns = None if not ids else ids[0] if len(ids) == 1 else ids
        prep = prepare(
            conn, query=q.query, namespace_id=ns, embedder=embedder,
            depth=FTS_DEPTH, piece_depth=MAX_COHORT,
        )  # fmt: skip
        prod = search_mod.search(
            conn, query=q.query, namespace_id=ns, limit=10, weights=w,
            decay_lambda=DECAY_LAMBDA, embedder=embedder,
        )  # fmt: skip
        traces = {name: rank(conn, prep, k, weights=w, decay_lambda=DECAY_LAMBDA)
                  for name, k in cfgs.items()}  # fmt: skip
        traces["rel_only"] = rank(conn, prep, DEFAULT, weights=REL_ONLY, decay_lambda=DECAY_LAMBDA)
        base = traces[BASE]
        mismatches += base.final != [m.id for m in prod]
        for name, t in traces.items():
            for m, v in _score(target, t.final).items():
                scores[name][m].append(v)
        full = prep.bm25.index(target) + 1 if target in prep.bm25 else None
        rows.append({
            "id": q.id, "kind": kind_of(q), "final": _rank(target, base.final),
            "bm25_full": full, "bm25": base.bm25_rank.get(target),
            "sem": base.sem_rank.get(target), "fused": base.fused_rank.get(target),
            "composite": base.composite_rank.get(target),
            "bucket": None if target in base.final else bucket(target, prep.bm25, base),
            "top1_lost": _top1_stage(target, base),
        })  # fmt: skip
    report = {
        "probes": len(qs),
        "rig_mismatches": mismatches,
        "buckets": _buckets(rows),
        "top1_lost": _counts(rows, "top1_lost"),
        "sweep": summarize(scores, METRICS),
    }
    name = (
        "phase0-d"
        + ("-live" if live else "")
        + ("" if grid == "knobs" else f"-{grid}")
        + (f"-smoke{limit}" if limit else "")
        + ".json"
    )
    (out / name).write_text(json.dumps({**report, "rows": rows}, indent=1))
    return report


def _superseded(conn: sqlite3.Connection, mid: str) -> bool:
    from gingugu.supersession import superseded_clause

    sql = f"SELECT 1 FROM memories m WHERE m.id = ? AND {superseded_clause('m')}"
    return conn.execute(sql, (mid,)).fetchone() is not None


def _rank(target: str, final: list[str]) -> int | None:
    return final.index(target) + 1 if target in final else None


def _top1_stage(target: str, t) -> str | None:
    """For a target BM25 ranked #1 that did not finish #1: which stage moved it."""
    if t.bm25_rank.get(target) != 1 or (t.final and t.final[0] == target):
        return None
    if t.fused_rank.get(target) != 1:
        return "fusion"
    if t.composite_rank.get(target) != 1:
        return "composite"
    return "supersession"


def _counts(rows: list[dict], key: str) -> dict[str, dict[str, int]]:
    out: dict[str, Counter] = {"all": Counter()}
    for r in rows:
        if r[key] is None:
            continue
        out["all"][r[key]] += 1
        out.setdefault(r["kind"], Counter())[r[key]] += 1
    return {k: dict(v) for k, v in out.items()}


def _buckets(rows: list[dict]) -> dict[str, dict[str, int]]:
    return _counts(rows, "bucket")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--live", action="store_true", help="only probes whose target is current")
    ap.add_argument("--grid", default="knobs", choices=["knobs", "rrf"])
    a = ap.parse_args()
    from gingugu.embeddings import FastEmbedProvider

    conn = sqlite3.connect(f"file:{a.db}?immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    report = run(conn, a.out, FastEmbedProvider(), a.limit, a.live, a.grid)
    print(json.dumps({k: v for k, v in report.items() if k != "sweep"}, indent=1))


if __name__ == "__main__":
    main()
