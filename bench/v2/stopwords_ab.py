"""Does dropping stopwords from the FTS query help real queries? (rebuild #4 lead 1)

``build_match_query`` ORs every token, stopwords included, so a question like
"what did we say about X" matches nearly every memory on its filler words.
Phase 0 measured a unique phrase landing at a median BM25 rank of 121 on track D.
But track D's queries come from one template, so the finding may be the
template's, not real use's: this runs the same switch on track D (live
targets, $0) AND on judged tracks A/B/C (real agent queries and prompts, lazy
judging of new hits), with paired bootstrap CIs. The variant drops
``chunking.QUERY_STOPWORDS`` (production's own list) and keeps the query whole
when every token is a stopword, so nothing that matched before returns nothing.

Since build_match_query drops the same list (2026-12-17), both arms run the same
production query; the harness stays as the record of how the switch was measured.

    python -m bench.v2.stopwords_ab --db <snapshot.db> --out bench/local/v2 [--count-only]
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from pathlib import Path

from gingugu.chunking import QUERY_STOPWORDS
from gingugu.config import _DEFAULT_WEIGHTS

from .abc_knobs import METRICS, _per_question
from .ci import paired_bootstrap
from .knobs import DEFAULT, prepare, rank
from .pool import _namespace_ids
from .probes import LABELS_FILE, QUESTIONS_FILE
from .run import DECAY_LAMBDA, LockedCache, _c_labels, _latest_block, _pool_grades, judge_all
from .schema import load_questions
from .sweep import MAX_COHORT

_WORD = re.compile(r"\w+", re.UNICODE)
FTS_DEPTH = 200


def strip_stopwords(query: str) -> str:
    """The query without stopwords, or unchanged when nothing else is left."""
    words = _WORD.findall(query)
    kept = [w for w in words if w.lower() not in QUERY_STOPWORDS]
    return " ".join(kept) if kept else query


def _rank(conn, q, query: str, embedder) -> list[str]:
    ids = _namespace_ids(conn, q.namespaces) if q.namespaces else []
    if q.namespaces and not ids:
        return []
    ns = None if not ids else ids[0] if len(ids) == 1 else ids
    prep = prepare(
        conn,
        query=query,
        namespace_id=ns,
        embedder=embedder,
        depth=FTS_DEPTH,
        piece_depth=MAX_COHORT,
        created_before=q.asked_at,
    )
    if prep is None:
        return []
    w = dict(_DEFAULT_WEIGHTS)
    return rank(conn, prep, DEFAULT, weights=w, decay_lambda=DECAY_LAMBDA).final


def rank_both(conn, qs, embedder) -> dict[str, dict[str, list[str]]]:
    out: dict[str, dict[str, list[str]]] = {"base": {}, "no_stop": {}}
    for q in qs:
        out["base"][q.id] = _rank(conn, q, q.query, embedder)
        stripped = strip_stopwords(q.query)
        out["no_stop"][q.id] = (
            out["base"][q.id] if stripped == q.query else _rank(conn, q, stripped, embedder)
        )
    return out


def _deltas(per, base) -> dict:
    block = {}
    for track in base:
        block[track] = {}
        for m in METRICS:
            d, lo, hi = paired_bootstrap(per[track][m], base[track][m])
            block[track][m] = {"delta": round(d, 4), "lo": round(lo, 4), "hi": round(hi, 4)}
    return block


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--judge", default="sonnet")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--count-only", action="store_true")
    a = ap.parse_args()
    from gingugu.embeddings import FastEmbedProvider

    conn = sqlite3.connect(f"file:{a.db}?immutable=1", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    emb = FastEmbedProvider()
    report: dict = {}

    # Track D, live targets: the labels are proven, so no judge.
    dq = load_questions(a.out / QUESTIONS_FILE)
    dlab = json.loads((a.out / LABELS_FILE).read_text())
    dr = rank_both(conn, dq, emb)
    dgrades = {q.id: dlab[q.id] for q in dq}
    report["D"] = _deltas(
        _per_question(dq, dgrades, dr["no_stop"]), _per_question(dq, dgrades, dr["base"])
    )
    report["D_changed"] = sum(1 for q in dq if strip_stopwords(q.query) != q.query)

    # Tracks A/B/C: judged, lazily for hits no pool nominated.
    qs = [q for q in load_questions(a.out / "questions.jsonl") if q.track in ("A", "B", "C")]
    ranked = rank_both(conn, qs, emb)
    report["ABC_changed"] = sum(1 for q in qs if strip_stopwords(q.query) != q.query)
    cache = LockedCache(a.out / "judgments.jsonl")
    todo = [
        (q, [m for m in ranked["no_stop"][q.id] if cache.get(q.id, m, a.judge) is None]) for q in qs
    ]
    todo = [t for t in todo if t[1]]
    print(f"unjudged pairs: {sum(len(m) for _, m in todo)} in {len(todo)} questions")
    if a.count_only:
        print(json.dumps(report, indent=1))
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
    report["ABC"] = _deltas(
        _per_question(qs, grades, ranked["no_stop"]), _per_question(qs, grades, ranked["base"])
    )
    report["C_latest"] = {
        "base": _latest_block(qs, c_labels, ranked["base"]),
        "no_stop": _latest_block(qs, c_labels, ranked["no_stop"]),
    }
    (a.out / "stopwords-ab.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
