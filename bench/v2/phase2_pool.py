"""Phase 2 (rebuild #4): pool depth. Why grade-2 hits sit past BM25 rank 40, and fixes.

Diagnosis (2026-12-18, A/B/C, 733 grade-2 misses past rank 40): queries carry a
median of 10 content terms, the OR-query matches ~1,870 rows, and the target
covers FEWER query terms than the pool (3 vs 4.5) while being shorter (1,270 vs
1,920 chars): long memories collect distinct terms by chance and BM25 rewards it.
Yet 77% of those targets are in the semantic top 20.

Since 2026-12-18 production's bm25 weights are (2, 1, 2), chosen from this grid,
so ``base`` here is that, and a ``w=`` row is an absolute weighting.

Candidates, each one variable around production (replica checked against
``search()`` at the defaults on every question):
- ``cohort``: a deeper keyword pool and semantic cohort (dead fix #6 widened the
  pool ALONE; this moves both, as production's SEMANTIC_COHORT does);
- ``w``: FTS5 bm25 column weights (title, content, about);
- ``idf``: only the ``k`` rarest content terms go into the FTS query (new);
- ``cap``: entrant cap 10 - an explicit re-test of dead fix #5 on the judged
  instrument, which did not exist when #5 was measured.

    python -m bench.v2.phase2_pool abc --db <snap> --data-dir bench/local/v2 --out <dir>
        [--judge --budget 600]
    python -m bench.v2.phase2_pool d --db <snap> --out <dir>
    python -m bench.v2.phase2_pool lme --data ... --embed-cache ... --out <dir>
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

from gingugu import embeddings as emb
from gingugu import phrase_rank
from gingugu import search as search_mod
from gingugu.chunking import QUERY_STOPWORDS, cohort_vectors
from gingugu.config import _DEFAULT_WEIGHTS
from gingugu.search_common import build_filters

from .knobs import DEFAULT, Knobs, prepare, rank
from .sweep import BASE, summarize

DECAY_LAMBDA = 0.01
DEPTH = 200
PIECE_DEPTH = 120
_WORD = re.compile(r"\w+", re.UNICODE)

# name -> (knobs, prepare variant); a variant None shares the production prepare.
CONFIGS: dict[str, tuple[Knobs, tuple | None]] = {
    BASE: (DEFAULT, None),
    "cohort=60": (Knobs(cohort=60), None),
    "cohort=80": (Knobs(cohort=80), None),
    "cohort=120": (Knobs(cohort=120), None),
    "cap=10 (dead #5 re-test)": (Knobs(entrant_cap=10), None),
    "w=2,1,1": (DEFAULT, ("w", (2.0, 1.0, 1.0))),
    "w=4,1,1": (DEFAULT, ("w", (4.0, 1.0, 1.0))),
    "w=1,1,2": (DEFAULT, ("w", (1.0, 1.0, 2.0))),
    "idf=6": (DEFAULT, ("idf", 6)),
    "idf=8": (DEFAULT, ("idf", 8)),
}


COMBOS: dict[str, tuple[Knobs, tuple | None]] = {
    BASE: (DEFAULT, None),
    "w=1,1,2": (DEFAULT, ("w", (1.0, 1.0, 2.0))),
    "w=2,1,2": (DEFAULT, ("w", (2.0, 1.0, 2.0))),
    "w=2,1,2+cohort=80": (Knobs(cohort=80), ("w", (2.0, 1.0, 2.0))),
    "w=1,1,2+cohort=80": (Knobs(cohort=80), ("w", (1.0, 1.0, 2.0))),
}


def rarest_match(conn, query: str, filters, params, k: int) -> str | None:
    """The FTS MATCH of the ``k`` content terms with the fewest matching rows."""
    terms = list(dict.fromkeys(t for t in _WORD.findall(query) if t.lower() not in QUERY_STOPWORDS))
    if len(terms) <= k:
        return None  # nothing to prune: production's query
    where = " AND ".join(["memories_fts MATCH ?", *filters])
    df = {}
    for t in terms:
        df[t] = conn.execute(
            f"SELECT count(*) FROM memories_fts JOIN memories m ON m.rowid = memories_fts.rowid "
            f"WHERE {where}",
            [f'"{t}"', *params],
        ).fetchone()[0]
    keep = sorted(terms, key=lambda t: (df[t] == 0, df[t]))[:k]  # unmatched terms last
    return " OR ".join(f'"{t}"' for t in terms if t in keep)


def variant(conn, base, query, embedder, qvec, var, **kw):
    """A prepare with a different FTS side; head cosines are reused from ``base``."""
    if var[0] == "w":
        v = prepare(conn, query=query, embedder=None, bm25_weights=var[1], **kw)
    else:
        filters, params = build_filters(
            namespace_id=kw["namespace_id"], created_before=kw.get("created_before")
        )
        m = rarest_match(conn, query, filters, params, var[1])
        if m is None:
            return base
        v = prepare(conn, query=query, embedder=None, match=m, **kw)
    if v is None:
        return None
    v.head_sims = base.head_sims
    full = v.phrase_total >= phrase_rank.MIN_PAIRS
    promotable = {m for m, h in v.phrase_hits.items() if full and h == v.phrase_total}
    pieced = set(v.bm25[:PIECE_DEPTH]) | promotable
    for mid, vec in cohort_vectors(conn, embedder, query, sorted(pieced)).items():
        v.piece_sims[mid] = emb.cosine(qvec, vec)
    return v


def rank_all(conn, query, embedder, **kw) -> tuple[dict[str, list[str]], bool]:
    w = dict(_DEFAULT_WEIGHTS)
    kw = {"depth": DEPTH, "piece_depth": PIECE_DEPTH, **kw}
    base = prepare(conn, query=query, embedder=embedder, **kw)
    if base is None:
        return {n: [] for n in CONFIGS}, False
    qvec = embedder.encode(query)
    preps = {None: base}
    out = {}
    for name, (knobs, var) in CONFIGS.items():
        if var not in preps:
            preps[var] = variant(conn, base, query, embedder, qvec, var, **kw)
        p = preps[var]
        out[name] = (
            [] if p is None else rank(conn, p, knobs, weights=w, decay_lambda=DECAY_LAMBDA).final
        )
    prod = search_mod.search(
        conn, query=query, namespace_id=kw.get("namespace_id"), limit=10, weights=w,
        decay_lambda=DECAY_LAMBDA, embedder=embedder, created_before=kw.get("created_before"),
    )  # fmt: skip
    return out, out[BASE] != [m.id for m in prod]


def _ns(conn, q):
    from .pool import _namespace_ids

    ids = _namespace_ids(conn, q.namespaces) if q.namespaces else []
    if q.namespaces and not ids:
        return False
    return None if not ids else ids[0] if len(ids) == 1 else ids


def run_abc(a) -> dict:
    from gingugu.embeddings import FastEmbedProvider

    from .abc_knobs import METRICS, _per_question
    from .run import LockedCache, _c_labels, _pool_grades, judge_all
    from .schema import load_questions

    conn = sqlite3.connect(f"file:{a.db}?immutable=1", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    embedder = FastEmbedProvider()
    qs = [q for q in load_questions(a.data_dir / "questions.jsonl") if q.track in ("A", "B", "C")]
    ranked: dict[str, dict[str, list[str]]] = {n: {} for n in CONFIGS}
    bad, t0 = 0, time.time()
    for i, q in enumerate(qs):
        ns = _ns(conn, q)
        if ns is False:
            for n in CONFIGS:
                ranked[n][q.id] = []
            continue
        got, mis = rank_all(conn, q.query, embedder, namespace_id=ns, created_before=q.asked_at)
        bad += mis
        for n, ids in got.items():
            ranked[n][q.id] = ids
        if (i + 1) % 100 == 0:
            print(f"[phase2-abc] {i + 1}/{len(qs)} {time.time() - t0:.0f}s", file=sys.stderr)
    cache = LockedCache(a.data_dir / "judgments.jsonl")
    judge_set = set(a.judge_configs.split("|")) if a.judge_configs else set(CONFIGS)
    todo = []
    for q in qs:
        new = sorted({m for n, per in ranked.items() for m in per[q.id]
                      if n in judge_set and cache.get(q.id, m, "sonnet") is None})  # fmt: skip
        if new:
            todo.append((q, new))
    pairs = sum(len(m) for _, m in todo)
    print(f"unjudged pairs {pairs} in {len(todo)} questions", file=sys.stderr)
    if a.judge and pairs <= a.budget:
        judge_all(conn, todo, model="sonnet", cache=cache, workers=a.workers)
    c_labels = _c_labels(a.data_dir)
    grades = {}
    for q in qs:
        g = {m: v for per in ranked.values() for m in per[q.id]
             if (v := cache.get(q.id, m, "sonnet")) is not None}  # fmt: skip
        grades[q.id] = g | _pool_grades(cache, q, a.data_dir, "sonnet") | c_labels.get(q.id, {})
    per = {n: _per_question(qs, grades, r) for n, r in ranked.items()}
    unjudged = {n: sum(1 for q in qs for m in r[q.id] if m not in grades[q.id])
                for n, r in ranked.items()}  # fmt: skip
    tracks = per[BASE]
    return {
        "questions": len(qs), "rig_mismatches": bad, "unjudged_pairs_before": pairs,
        "judged": bool(a.judge and pairs <= a.budget), "unjudged_top10_hits": unjudged,
        "sweep": {t: summarize({n: per[n][t] for n in CONFIGS}, METRICS) for t in tracks},
    }  # fmt: skip


def run_d(a) -> dict:
    from gingugu.embeddings import FastEmbedProvider

    from .phase0_d import METRICS, _score, _superseded
    from .probes import LABELS_FILE, QUESTIONS_FILE
    from .schema import load_questions

    conn = sqlite3.connect(f"file:{a.db}?immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    embedder = FastEmbedProvider()
    labels = json.loads((a.out / LABELS_FILE).read_text())
    qs = [q for q in load_questions(a.out / QUESTIONS_FILE)
          if not _superseded(conn, next(iter(labels[q.id])))]  # fmt: skip
    scores = {n: {m: [] for m in METRICS} for n in CONFIGS}
    bad = 0
    for q in qs:
        (target,) = labels[q.id]
        got, mis = rank_all(conn, q.query, embedder, namespace_id=_ns(conn, q) or None)
        bad += mis
        for n, ids in got.items():
            for m, v in _score(target, ids).items():
                scores[n][m].append(v)
    return {"probes": len(qs), "rig_mismatches": bad, "sweep": summarize(scores, METRICS)}


def run_lme(a) -> dict:
    from gingugu.embeddings import FastEmbedProvider

    from .embed_cache import CachedEmbedder
    from .longmemeval import build_store, load_instances
    from .phase0_lme import METRICS, _metrics

    insts = [i for i in load_instances(a.data) if not i.abstention]
    embedder = CachedEmbedder(FastEmbedProvider(), a.embed_cache)
    scores = {n: {m: [] for m in METRICS} for n in CONFIGS}
    bad, t0 = 0, time.time()
    for i, inst in enumerate(insts):
        conn, sid_to_mid = build_store(inst, embedder)
        mid_to_sid = {m: s for s, m in sid_to_mid.items()}
        try:
            got, mis = rank_all(conn, inst.question, embedder, namespace_id=None)
        finally:
            conn.close()
        bad += mis
        gold = set(inst.answer_session_ids)
        for n, ids in got.items():
            for m, v in _metrics(gold, [mid_to_sid[x] for x in ids if x in mid_to_sid]).items():
                scores[n][m].append(v)
        if (i + 1) % 25 == 0:
            print(f"[phase2-lme] {i + 1}/{len(insts)} {time.time() - t0:.0f}s", file=sys.stderr)
    return {"questions": len(insts), "rig_mismatches": bad, "sweep": summarize(scores, METRICS)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("track", choices=["abc", "d", "lme"])
    ap.add_argument("--db", type=Path)
    ap.add_argument("--data-dir", type=Path)
    ap.add_argument("--data")
    ap.add_argument("--embed-cache")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--judge", action="store_true", help="abc: judge new hits (quota)")
    ap.add_argument("--budget", type=int, default=600, help="abc: most pairs to judge")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--judge-configs", help="abc: '|'-separated config names to judge for")
    ap.add_argument("--grid", default="single", choices=["single", "combos"])
    a = ap.parse_args()
    if a.grid == "combos":
        CONFIGS.clear()
        CONFIGS.update(COMBOS)
    report = {"abc": run_abc, "d": run_d, "lme": run_lme}[a.track](a)
    tag = ("-judged" if a.judge else "") + ("" if a.grid == "single" else f"-{a.grid}")
    (a.out / f"phase2-{a.track}{tag}.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "sweep"}))


if __name__ == "__main__":
    main()
