"""Phase 1 (rebuild #4) on the judged tracks A/B/C, WITHOUT new judging.

Track D and LongMemEval cannot tell whether a phrase re-rank or entrant pieces
hurt real agent queries and prompts; A/B/C can. This scores each phase-1
candidate on the judgments already in the cache and reports how many top-10
hits are unjudged (an unjudged hit scores as grade 0, so a candidate that
surfaces new memories is UNDER-scored: the delta is a lower bound). Judging the
gap costs quota and is a separate, approved step (``abc_knobs`` does it).

    python -m bench.v2.phase1_abc --db <snapshot.db> --data-dir bench/local/v2 --out <dir>

Reads ``questions.jsonl``, ``judgments.jsonl``, ``pools.json``, ``c_labels.json``
from ``--data-dir``; writes only ``<out>/phase1-abc.json``.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from gingugu.config import _DEFAULT_WEIGHTS

from . import phase1_entrants as p1
from .abc_knobs import FTS_DEPTH, METRICS, _per_question
from .ci import paired_bootstrap
from .knobs import Knobs, prepare, rank
from .pool import _namespace_ids, search_retriever
from .run import DECAY_LAMBDA, LockedCache, _c_labels, _pool_grades
from .schema import load_questions
from .sweep import BASE, MAX_COHORT

CANDIDATES = {
    BASE: Knobs(),
    "max_piece,cap=5": Knobs(entrant_vec="max_piece"),
    "phrase=40": Knobs(phrase_depth=40),
    "phrase=80": Knobs(phrase_depth=80),
    "phrase=200": Knobs(phrase_depth=200),
    "phrase=200+max_piece": Knobs(phrase_depth=200, entrant_vec="max_piece"),
    "phrase=40,min=0.5": Knobs(phrase_depth=40, phrase_min=0.5),
    "phrase=40,min=1.0": Knobs(phrase_depth=40, phrase_min=1.0),
    "phrase=200,min=0.5": Knobs(phrase_depth=200, phrase_min=0.5),
    "phrase=200,min=1.0": Knobs(phrase_depth=200, phrase_min=1.0),
}


def _ci(vals: list[float], base: list[float]) -> dict[str, float]:
    d, lo, hi = paired_bootstrap(vals, base)
    mean = sum(vals) / len(vals) if vals else 0.0
    return {"mean": round(mean, 4), "delta": round(d, 4), "lo": round(lo, 4), "hi": round(hi, 4)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--judge", default="sonnet")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    from gingugu.embeddings import FastEmbedProvider

    conn = sqlite3.connect(f"file:{a.db}?immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    emb = FastEmbedProvider()
    w = dict(_DEFAULT_WEIGHTS)
    qs = [q for q in load_questions(a.data_dir / "questions.jsonl") if q.track in ("A", "B", "C")]
    prod = search_retriever(conn, embedder=emb, weights=w, decay_lambda=DECAY_LAMBDA)
    ranked: dict[str, dict[str, list[str]]] = {n: {} for n in CANDIDATES}
    mismatches = 0
    for q in qs:
        ids = _namespace_ids(conn, q.namespaces) if q.namespaces else []
        ns = None if not ids else ids[0] if len(ids) == 1 else ids
        prep = None
        if not (q.namespaces and not ids):
            prep = prepare(
                conn, query=q.query, namespace_id=ns, embedder=emb, depth=FTS_DEPTH,
                piece_depth=MAX_COHORT, created_before=q.asked_at,
            )  # fmt: skip
        if prep is not None and prep.head_sims:
            p1.fill_pieces(conn, prep, emb.encode(q.query), q.query)
            p1.fill_phrases(prep, q.query)
        for n, k in CANDIDATES.items():
            t = None if prep is None else rank(conn, prep, k, weights=w, decay_lambda=DECAY_LAMBDA)
            ranked[n][q.id] = [] if t is None else t.final
        mismatches += ranked[BASE][q.id] != (prod(q, 10) if prep is not None else [])
    cache = LockedCache(a.data_dir / "judgments.jsonl")
    c_labels = _c_labels(a.data_dir)
    grades = {}
    for q in qs:
        g = {m: v for per in ranked.values() for m in per[q.id]
             if (v := cache.get(q.id, m, a.judge)) is not None}  # fmt: skip
        grades[q.id] = g | _pool_grades(cache, q, a.data_dir, a.judge) | c_labels.get(q.id, {})
    unjudged = {
        n: sum(1 for q in qs for m in per[q.id] if m not in grades[q.id])
        for n, per in ranked.items()
    }
    base = _per_question(qs, grades, ranked[BASE])
    report: dict = {"questions": len(qs), "replica_mismatches": mismatches,
                    "unjudged_top10_hits": unjudged, "configs": {}}  # fmt: skip
    for n in CANDIDATES:
        per = _per_question(qs, grades, ranked[n])
        report["configs"][n] = {t: {m: _ci(per[t][m], base[t][m]) for m in METRICS} for t in base}
    (a.out / f"phase1-abc{a.tag}.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "configs"}))


if __name__ == "__main__":
    main()
