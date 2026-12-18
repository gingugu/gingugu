"""Phase 1 (rebuild #4): question words as filler in the FTS query.

Missed LongMemEval multi-session evidence is a passing user remark inside a long
session, while the question's own words ("how", "many", "much", "when", "me",
"get") are not in ``QUERY_STOPWORDS`` and match nearly every session's assistant
prose. Lead 1 showed filler words decide ranks despite IDF. This measures an
extended list on Track E, Track D (live) and the judged A/B/C tracks (existing
judgments only; unjudged hits score 0, so a delta is a lower bound).

Only what production would change is changed: ``build_match_query`` and
``choose_piece`` read the module-level ``QUERY_STOPWORDS`` at call time, so the
variant patches that set; the query vector is the same in both arms.

    python -m bench.v2.phase1_stop lme --data ... --embed-cache ... --out <dir>
    python -m bench.v2.phase1_stop d --db <snapshot.db> --out <dir>
    python -m bench.v2.phase1_stop abc --db <snapshot.db> --data-dir bench/local/v2 --out <dir>
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sqlite3
import sys
import time
from pathlib import Path

from gingugu import chunking
from gingugu import search as search_mod
from gingugu.config import _DEFAULT_WEIGHTS

from .ci import paired_bootstrap
from .knobs import DEFAULT, prepare, rank
from .sweep import MAX_COHORT

DECAY_LAMBDA = 0.01
# Since the change shipped, production's list IS the extended one; the base arm
# reproduces the list before it, so this harness still measures the switch.
QUESTION_WORDS = chunking.QUESTION_WORDS
BASE_WORDS = chunking.FILLER_WORDS
EXTENDED = BASE_WORDS | QUESTION_WORDS


@contextlib.contextmanager
def stopwords(words: frozenset[str]):
    old = chunking.QUERY_STOPWORDS
    chunking.QUERY_STOPWORDS = words
    search_mod.QUERY_STOPWORDS = words
    try:
        yield
    finally:
        chunking.QUERY_STOPWORDS = old
        search_mod.QUERY_STOPWORDS = old


def both(conn, query, embedder, **kw) -> tuple[list[str], list[str], bool]:
    """(base top-10, extended top-10, replica != production; production is the extended list)."""
    w = dict(_DEFAULT_WEIGHTS)
    out = []
    for words in (BASE_WORDS, EXTENDED):
        with stopwords(words):
            prep = prepare(conn, query=query, embedder=embedder, piece_depth=MAX_COHORT, **kw)
            if prep is None:
                out.append([])
                continue
            out.append(rank(conn, prep, DEFAULT, weights=w, decay_lambda=DECAY_LAMBDA).final)
    ns = kw.get("namespace_id")
    prod = search_mod.search(
        conn, query=query, namespace_id=ns, limit=10, weights=w, decay_lambda=DECAY_LAMBDA,
        embedder=embedder, created_before=kw.get("created_before"),
    )  # fmt: skip
    return out[0], out[1], out[1] != [m.id for m in prod]


def _ci(var: list[float], base: list[float]) -> dict[str, float]:
    d, lo, hi = paired_bootstrap(var, base)
    return {"base": round(sum(base) / len(base), 4), "delta": round(d, 4),
            "lo": round(lo, 4), "hi": round(hi, 4)}  # fmt: skip


def run_lme(a) -> dict:
    from gingugu.embeddings import FastEmbedProvider

    from .embed_cache import CachedEmbedder
    from .longmemeval import build_store, load_instances
    from .phase0_lme import METRICS, _metrics

    insts = [i for i in load_instances(a.data) if not i.abstention][: a.limit]
    emb = CachedEmbedder(FastEmbedProvider(), a.embed_cache)
    per = {arm: {t: {m: [] for m in METRICS} for t in ("all", "multi-session")} for arm in "be"}
    bad, t0 = 0, time.time()
    for i, inst in enumerate(insts):
        conn, sid_to_mid = build_store(inst, emb)
        mid_to_sid = {m: s for s, m in sid_to_mid.items()}
        try:
            b, e, mis = both(conn, inst.question, emb, namespace_id=None, depth=len(sid_to_mid) + 1)
        finally:
            conn.close()
        bad += mis
        gold = set(inst.answer_session_ids)
        for arm, ids in (("b", b), ("e", e)):
            scores = _metrics(gold, [mid_to_sid[m] for m in ids if m in mid_to_sid])
            for t in ("all", inst.question_type):
                if t in per[arm]:
                    for m, v in scores.items():
                        per[arm][t][m].append(v)
        if (i + 1) % 25 == 0:
            print(f"[stop-lme] {i + 1}/{len(insts)} {time.time() - t0:.0f}s", file=sys.stderr)
    return {"questions": len(insts), "rig_mismatches": bad,
            "deltas": {t: {m: _ci(per["e"][t][m], per["b"][t][m]) for m in METRICS}
                       for t in per["b"]}}  # fmt: skip


def run_d(a) -> dict:
    from gingugu.embeddings import FastEmbedProvider

    from .phase0_d import FTS_DEPTH, METRICS, _score, _superseded
    from .pool import _namespace_ids
    from .probes import LABELS_FILE, QUESTIONS_FILE
    from .schema import load_questions

    conn = sqlite3.connect(f"file:{a.db}?immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    emb = FastEmbedProvider()
    labels = json.loads((a.out / LABELS_FILE).read_text())
    qs = [q for q in load_questions(a.out / QUESTIONS_FILE)
          if not _superseded(conn, next(iter(labels[q.id])))][: a.limit]  # fmt: skip
    per = {arm: {m: [] for m in METRICS} for arm in "be"}
    bad = 0
    for q in qs:
        (target,) = labels[q.id]
        ids = _namespace_ids(conn, q.namespaces) if q.namespaces else []
        ns = None if not ids else ids[0] if len(ids) == 1 else ids
        b, e, mis = both(conn, q.query, emb, namespace_id=ns, depth=FTS_DEPTH)
        bad += mis
        for arm, got in (("b", b), ("e", e)):
            for m, v in _score(target, got).items():
                per[arm][m].append(v)
    return {"probes": len(qs), "rig_mismatches": bad,
            "deltas": {m: _ci(per["e"][m], per["b"][m]) for m in METRICS}}  # fmt: skip


def run_abc(a) -> dict:
    from gingugu.embeddings import FastEmbedProvider

    from .abc_knobs import FTS_DEPTH, METRICS, _per_question
    from .pool import _namespace_ids
    from .run import LockedCache, _c_labels, _pool_grades, judge_all
    from .schema import load_questions

    conn = sqlite3.connect(f"file:{a.db}?immutable=1", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    emb = FastEmbedProvider()
    qs = [q for q in load_questions(a.data_dir / "questions.jsonl") if q.track in ("A", "B", "C")]
    ranked: dict[str, dict[str, list[str]]] = {"b": {}, "e": {}}
    bad = 0
    for q in qs:
        ids = _namespace_ids(conn, q.namespaces) if q.namespaces else []
        if q.namespaces and not ids:
            ranked["b"][q.id] = ranked["e"][q.id] = []
            continue
        ns = None if not ids else ids[0] if len(ids) == 1 else ids
        b, e, mis = both(conn, q.query, emb, namespace_id=ns, depth=FTS_DEPTH,
                         created_before=q.asked_at)  # fmt: skip
        ranked["b"][q.id], ranked["e"][q.id] = b, e
        bad += mis
    cache = LockedCache(a.data_dir / "judgments.jsonl")
    if a.judge:
        # The bench v2 lazy-judging path (run.stage_score): grade what no pool nominated.
        todo = []
        for q in qs:
            new = {m for arm in ranked.values() for m in arm[q.id]}
            new = sorted(m for m in new if cache.get(q.id, m, "sonnet") is None)
            if new:
                todo.append((q, new))
        print(f"judging {sum(len(m) for _, m in todo)} pairs in {len(todo)} questions",
              file=sys.stderr)  # fmt: skip
        judge_all(conn, todo, model="sonnet", cache=cache, workers=a.workers)
    c_labels = _c_labels(a.data_dir)
    grades = {}
    for q in qs:
        g = {m: v for arm in ranked.values() for m in arm[q.id]
             if (v := cache.get(q.id, m, "sonnet")) is not None}  # fmt: skip
        grades[q.id] = g | _pool_grades(cache, q, a.data_dir, "sonnet") | c_labels.get(q.id, {})
    unjudged = sum(1 for q in qs for m in ranked["e"][q.id] if m not in grades[q.id])
    base, var = _per_question(qs, grades, ranked["b"]), _per_question(qs, grades, ranked["e"])
    deltas = {t: {m: _ci(var[t][m], base[t][m]) for m in METRICS} for t in base}
    return {"questions": len(qs), "rig_mismatches": bad, "unjudged_top10_hits": unjudged,
            "deltas": deltas}  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("track", choices=["lme", "d", "abc"])
    ap.add_argument("--data")
    ap.add_argument("--embed-cache")
    ap.add_argument("--db", type=Path)
    ap.add_argument("--data-dir", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--judge", action="store_true", help="abc: judge unjudged hits (quota)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    run = {"lme": run_lme, "d": run_d, "abc": run_abc}[a.track]
    report = run(a)
    (a.out / f"phase1-stop-{a.track}{a.tag}.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
