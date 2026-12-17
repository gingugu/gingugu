"""Judged A/B/C check for fusion knob candidates (rebuild #4, Phase B).

Track D and LongMemEval cannot see what a lower RRF k costs: a smaller k widens
the relevance spread, which shrinks the weight of the freshness / access /
confidence priors, and LongMemEval's priors are uniform. Tracks A, B and C are
real agent queries, real prompts and latest-state questions on a real brain, so
they are where that trade shows up.

Each candidate runs through the traced replica (``knobs.rank``), which is
checked against production ``search()`` at the defaults on every question.
Hits no pool nominated are judged lazily into the shared cache, exactly as
``run.py score`` does, then every candidate is scored against the defaults with
paired bootstrap CIs per track.

    python -m bench.v2.abc_knobs --db <snapshot.db> --out bench/local/v2 \\
        --candidate 5,0.5 --candidate 10,0.5 --candidate 10,0.75 [--count-only]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from gingugu.config import _DEFAULT_WEIGHTS

from .ci import paired_bootstrap
from .knobs import DEFAULT, Knobs, prepare, rank
from .metrics import answerable
from .pool import _namespace_ids, search_retriever
from .run import DECAY_LAMBDA, LockedCache, _c_labels, _latest_block, _pool_grades, judge_all
from .schema import load_questions
from .score import score_question
from .sweep import MAX_COHORT

METRICS = ("mrr", "ndcg@10", "recall@10")
FTS_DEPTH = 200


def parse_candidate(text: str) -> Knobs:
    k, w = text.split(",")
    return Knobs(rrf_k=int(k), w_sem=float(w))


def label(k: Knobs) -> str:
    return f"k={k.rrf_k},w_sem={k.w_sem}"


def rank_all(conn, qs, embedder, cands: list[Knobs]) -> tuple[dict, int]:
    """{label: {qid: [ids]}} for the defaults and every candidate; replica mismatches."""
    w = dict(_DEFAULT_WEIGHTS)
    prod = search_retriever(conn, embedder=embedder, weights=w, decay_lambda=DECAY_LAMBDA)
    out: dict[str, dict[str, list[str]]] = {label(c): {} for c in [DEFAULT, *cands]}
    mismatches = 0
    for q in qs:
        ids = _namespace_ids(conn, q.namespaces) if q.namespaces else []
        if q.namespaces and not ids:
            for c in out:
                out[c][q.id] = []
            continue
        ns = None if not ids else ids[0] if len(ids) == 1 else ids
        prep = prepare(
            conn,
            query=q.query,
            namespace_id=ns,
            embedder=embedder,
            depth=FTS_DEPTH,
            piece_depth=MAX_COHORT,
            created_before=q.asked_at,
        )
        for c in [DEFAULT, *cands]:
            ranked = (
                []
                if prep is None
                else rank(conn, prep, c, weights=w, decay_lambda=DECAY_LAMBDA).final
            )
            out[label(c)][q.id] = ranked
        if out[label(DEFAULT)][q.id] != prod(q, 10):
            mismatches += 1
    return out, mismatches


def _per_question(qs, grades, ranked) -> dict[str, dict[str, list[float]]]:
    """{track: {metric: [score per answerable question]}}, answerable on the union grades."""
    per: dict[str, dict[str, list[float]]] = {}
    for q in qs:
        if not answerable(grades[q.id]):
            continue
        s = score_question(grades[q.id], ranked[q.id])
        for track in ("all", q.track):
            block = per.setdefault(track, {m: [] for m in METRICS})
            for m in METRICS:
                block[m].append(s[m])
    return per


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--candidate", action="append", required=True, help="k,w_sem")
    ap.add_argument("--judge", default="sonnet")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--count-only", action="store_true")
    a = ap.parse_args()
    from gingugu.embeddings import FastEmbedProvider

    conn = sqlite3.connect(f"file:{a.db}?immutable=1", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    qs = [q for q in load_questions(a.out / "questions.jsonl") if q.track in ("A", "B", "C")]
    cands = [parse_candidate(c) for c in a.candidate]
    ranked, mismatches = rank_all(conn, qs, FastEmbedProvider(), cands)
    print(f"replica mismatches vs production: {mismatches}/{len(qs)}")
    cache = LockedCache(a.out / "judgments.jsonl")
    missing = {}
    for per in ranked.values():
        for q in qs:
            new = [m for m in per[q.id] if cache.get(q.id, m, a.judge) is None]
            missing.setdefault(q.id, set()).update(new)
    todo = [(q, sorted(missing[q.id])) for q in qs if missing[q.id]]
    print(f"unjudged (question, memory) pairs: {sum(len(m) for _, m in todo)} in {len(todo)} q")
    if a.count_only:
        return
    judge_all(conn, todo, model=a.judge, cache=cache, workers=a.workers)
    c_labels = _c_labels(a.out)
    grades = {}
    for q in qs:
        g = {
            m: v
            for per in ranked.values()
            for m in per[q.id]
            if (v := cache.get(q.id, m, a.judge)) is not None
        }
        grades[q.id] = g | _pool_grades(cache, q, a.out, a.judge) | c_labels.get(q.id, {})
    base = _per_question(qs, grades, ranked[label(DEFAULT)])
    report: dict = {"replica_mismatches": mismatches, "questions": len(qs), "configs": {}}
    for c in cands:
        per = _per_question(qs, grades, ranked[label(c)])
        block = {}
        for track in base:
            block[track] = {}
            for m in METRICS:
                d, lo, hi = paired_bootstrap(per[track][m], base[track][m])
                mean = sum(per[track][m]) / len(per[track][m])
                block[track][m] = {
                    "mean": round(mean, 4),
                    "delta": round(d, 4),
                    "lo": round(lo, 4),
                    "hi": round(hi, 4),
                }
        block["C_latest"] = _latest_block(qs, c_labels, ranked[label(c)])
        report["configs"][label(c)] = block
    report["base_C_latest"] = _latest_block(qs, c_labels, ranked[label(DEFAULT)])
    (a.out / "phase-b-abc.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
