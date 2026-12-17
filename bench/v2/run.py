"""bench v2 pipeline: mine -> pool -> judge -> agree -> score, against a frozen brain.

Every stage writes its output under ``--out`` (keep it in gitignored
``bench/local/``: it is built from a private brain) and every stage is
resumable - the judge cache means a rerun only pays for what is new.

    python -m bench.v2.run --db <snapshot.db> --out bench/local/v2 all

Track D (unique-phrase probes) has its own two stages, ``mine-d`` and
``score-d``: its labels are proven by a corpus scan, so it needs no judge and
costs nothing to run. It writes only ``d_*`` files and ``report-d.json``.
"""

from __future__ import annotations

import argparse
import json
import random
import sqlite3
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from gingugu.config import _DEFAULT_WEIGHTS
from gingugu.embeddings import FastEmbedProvider

from .judge import Candidate, JudgeCache, JudgeError, Judgment, claude_cli_call, judge_question
from .latest import find_chains, latest_at_1, make_questions, stale_above_head
from .mine import mine
from .pool import (
    acted_retriever,
    build_pool,
    dense_retriever,
    logged_retriever,
    search_retriever,
)
from .probes import stage_mine_d, stage_score_d
from .schema import Question, load_questions, save_questions
from .score import aggregate

SEED = "bench-v2-2026-12-15"
POOL_K = 20
DECAY_LAMBDA = 0.01


class LockedCache(JudgeCache):
    """JudgeCache safe to share across judge threads (appends are serialized)."""

    _lock = threading.Lock()

    def put(self, j: Judgment) -> None:
        with self._lock:
            super().put(j)


def _open(db: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{db}?immutable=1", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def retrievers(conn: sqlite3.Connection, embedder) -> dict:
    """The systems under test, by name. ``hybrid`` is production recall."""
    weights = dict(_DEFAULT_WEIGHTS)
    return {
        "hybrid": search_retriever(
            conn, embedder=embedder, weights=weights, decay_lambda=DECAY_LAMBDA
        ),
        "bm25": search_retriever(conn, embedder=None, weights=weights, decay_lambda=DECAY_LAMBDA),
        "dense": dense_retriever(conn, embedder),
    }


def stage_mine(conn: sqlite3.Connection, out: Path, n_ab: int, n_c: int, model: str) -> None:
    qs = mine(conn, track="A", n=n_ab, seed=SEED) + mine(conn, track="B", n=n_ab, seed=SEED)
    made = make_questions(conn, find_chains(conn), n=n_c, seed=SEED, call=claude_cli_call(model))
    qs += [q for q, _ in made]
    c_labels = {q.id: grades for q, grades in made}
    save_questions(out / "questions.jsonl", qs)
    (out / "c_labels.json").write_text(json.dumps(c_labels, indent=1))
    print(f"mined {len(qs)} questions ({len(made)} track C)")


def stage_pool(conn: sqlite3.Connection, out: Path, embedder) -> None:
    rs = retrievers(conn, embedder) | {
        "logged": logged_retriever(conn),
        "acted": acted_retriever(conn),
    }
    c_labels = _c_labels(out)
    pools = {}
    for i, q in enumerate(load_questions(out / "questions.jsonl"), 1):
        pool = build_pool(q, rs, k=POOL_K)
        for mid in c_labels.get(q.id, {}):  # the chain itself is always judged context
            pool.setdefault(mid, []).append("chain")
        pools[q.id] = pool
        if i % 100 == 0:
            print(f"pooled {i}", file=sys.stderr)
    (out / "pools.json").write_text(json.dumps(pools))
    sizes = [len(p) for p in pools.values()]
    print(f"pooled {len(pools)} questions, mean pool {sum(sizes) / max(len(sizes), 1):.1f}")


def _c_labels(out: Path) -> dict[str, dict[str, int]]:
    path = out / "c_labels.json"
    return json.loads(path.read_text()) if path.exists() else {}


def _candidates(conn: sqlite3.Connection, ids: list[str]) -> list[Candidate]:
    out = []
    for mid in ids:
        r = conn.execute(
            "SELECT m.id, m.title, m.content, m.created_at, m.type, n.name AS ns FROM memories m "
            "JOIN namespaces n ON n.id = m.namespace_id WHERE m.id = ?",
            (mid,),
        ).fetchone()
        if r:
            out.append(
                Candidate(
                    r["id"], r["title"], r["content"], r["ns"], r["created_at"][:10], r["type"]
                )
            )
    return out


def judge_all(
    conn: sqlite3.Connection,
    work: list[tuple[Question, list[str]]],
    *,
    model: str,
    cache: JudgeCache,
    workers: int,
) -> dict[str, dict[str, int]]:
    """Grade each (question, memory ids) pair in parallel; failures are reported, not fatal."""
    call = claude_cli_call(model)
    jobs = [(q, _candidates(conn, ids)) for q, ids in work]
    results: dict[str, dict[str, int]] = {}
    failed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {
            pool.submit(judge_question, q, cands, call=call, judge=model, cache=cache): q
            for q, cands in jobs
        }
        for i, fut in enumerate(as_completed(futs), 1):
            q = futs[fut]
            try:
                results[q.id] = fut.result()
            except (JudgeError, OSError, TimeoutError) as exc:
                failed += 1
                print(f"judge failed {q.id}: {exc}", file=sys.stderr)
            if i % 50 == 0:
                print(f"judged {i}/{len(jobs)} ({failed} failed)", file=sys.stderr)
    return results


def stage_judge(conn: sqlite3.Connection, out: Path, model: str, workers: int) -> None:
    pools = json.loads((out / "pools.json").read_text())
    qs = load_questions(out / "questions.jsonl")
    cache = LockedCache(out / "judgments.jsonl")
    done = judge_all(conn, [(q, list(pools[q.id])) for q in qs], model=model, cache=cache,
                     workers=workers)  # fmt: skip
    print(f"judged {len(done)}/{len(qs)} questions with {model}")


def stage_agree(conn: sqlite3.Connection, out: Path, primary: str, check: str, workers: int):
    """Re-judge a 10% sample with a second model; report exact and binary (grade 2) agreement."""
    pools = json.loads((out / "pools.json").read_text())
    qs = load_questions(out / "questions.jsonl")
    sample = random.Random(SEED).sample(qs, max(1, len(qs) // 10))
    cache = LockedCache(out / "judgments.jsonl")
    judge_all(conn, [(q, list(pools[q.id])) for q in sample], model=check, cache=cache,
              workers=workers)  # fmt: skip
    pairs = [
        (a, b)
        for q in sample
        for mid in pools[q.id]
        if (a := cache.get(q.id, mid, primary)) is not None
        and (b := cache.get(q.id, mid, check)) is not None
    ]
    report = {"items": len(pairs), "exact": _share(pairs, lambda a, b: a == b)}
    report["kappa_grade2"] = _kappa([(a == 2, b == 2) for a, b in pairs])
    (out / "agreement.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report))


def _share(pairs, pred) -> float:
    return sum(pred(a, b) for a, b in pairs) / len(pairs) if pairs else 0.0


def _kappa(pairs: list[tuple[bool, bool]]) -> float:
    """Cohen's kappa for two binary raters."""
    n = len(pairs)
    if not n:
        return 0.0
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def stage_score(conn: sqlite3.Connection, out: Path, embedder, model: str, workers: int) -> None:
    qs = load_questions(out / "questions.jsonl")
    c_labels = _c_labels(out)
    cache = LockedCache(out / "judgments.jsonl")
    report = {}
    for name, retrieve in retrievers(conn, embedder).items():
        ranked = {q.id: retrieve(q, 10) for q in qs}
        # Lazy judging: anything this system surfaced that no pool nominated.
        missing = [(q, [m for m in ranked[q.id] if cache.get(q.id, m, model) is None]) for q in qs]
        judge_all(conn, [w for w in missing if w[1]], model=model, cache=cache, workers=workers)
        rows = []
        for q in qs:
            grades = {m: g for m in ranked[q.id] if (g := cache.get(q.id, m, model)) is not None}
            grades |= _pool_grades(cache, q, out, model)
            grades |= c_labels.get(q.id, {})  # structural labels win for the chain
            rows.append((q, grades, ranked[q.id]))
        block = aggregate(rows)
        block["C_latest"] = _latest_block(qs, c_labels, ranked)
        report[name] = block
        print(name, json.dumps(block["all"]))
    (out / "report.json").write_text(json.dumps(report, indent=1))


_POOLS: dict[str, dict] = {}


def _pool_grades(cache: JudgeCache, q: Question, out: Path, model: str) -> dict[str, int]:
    if not _POOLS:
        _POOLS.update(json.loads((out / "pools.json").read_text()))
    return {m: g for m in _POOLS.get(q.id, {}) if (g := cache.get(q.id, m, model)) is not None}


def _latest_block(qs, c_labels, ranked) -> dict[str, float]:
    cq = [q for q in qs if q.id in c_labels]
    if not cq:
        return {}
    heads = {q.id: next(m for m, g in c_labels[q.id].items() if g == 2) for q in cq}
    anc = {q.id: tuple(m for m, g in c_labels[q.id].items() if g == 0) for q in cq}
    return {
        "questions": len(cq),
        "latest@1": sum(latest_at_1(heads[q.id], ranked[q.id]) for q in cq) / len(cq),
        "stale_above_head": sum(stale_above_head(heads[q.id], anc[q.id], ranked[q.id]) for q in cq)
        / len(cq),
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m bench.v2.run")
    ap.add_argument(
        "stage", choices=["mine", "pool", "judge", "agree", "score", "mine-d", "score-d", "all"]
    )
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("bench/local/v2"))
    ap.add_argument("--n", type=int, default=600, help="questions per mined track (A, B)")
    ap.add_argument("--n-c", type=int, default=200, help="track C questions")
    ap.add_argument(
        "--n-d", type=int, default=None, help="track D probes (no LLM); default: all of them"
    )
    ap.add_argument("--judge", default="sonnet")
    ap.add_argument("--check", default="haiku")
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    conn = _open(a.db)
    embedder = FastEmbedProvider()
    if a.stage in ("mine", "all"):
        stage_mine(conn, a.out, a.n, a.n_c, a.check)
    if a.stage in ("pool", "all"):
        stage_pool(conn, a.out, embedder)
    if a.stage in ("judge", "all"):
        stage_judge(conn, a.out, a.judge, a.workers)
    if a.stage in ("agree", "all"):
        stage_agree(conn, a.out, a.judge, a.check, a.workers)
    if a.stage in ("score", "all"):
        stage_score(conn, a.out, embedder, a.judge, a.workers)
    if a.stage in ("mine-d", "all"):
        stage_mine_d(conn, a.out, a.n_d, SEED)
    if a.stage in ("score-d", "all"):
        stage_score_d(a.out, retrievers(conn, embedder))


if __name__ == "__main__":
    main()
