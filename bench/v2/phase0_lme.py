"""Phase 0, track E: why multi-session questions miss, and what each knob does.

Each LongMemEval question ships its own haystack, so its brain is built once
(session vectors from the embed cache) and every knob configuration is ranked
on that one build. Per question it records where EVERY evidence session sat at
each stage, plus what might explain a miss: how many query terms the session
shares, how long it is, how old it is relative to the haystack.

    python -m bench.v2.phase0_lme --data bench/local/v2/lme/longmemeval_m_cleaned.json \
        --embed-cache bench/local/v2/lme/embed-cache.db --out bench/local/v2

Rig check as in phase0_d: at production knobs the replica must equal search().
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from gingugu import search as search_mod
from gingugu.chunking import query_terms
from gingugu.config import _DEFAULT_WEIGHTS

from .knobs import DEFAULT, prepare, rank
from .longmemeval import build_store, load_instances, ndcg_any, recall_all, recall_any
from .phase0_d import REL_ONLY
from .sweep import BASE, MAX_COHORT, configs, summarize

DECAY_LAMBDA = 0.01
METRICS = ("recall_all@5", "recall_all@10", "recall_any@5", "ndcg_any@10")


def _metrics(gold: set[str], ranked: list[str]) -> dict[str, float]:
    return {
        "recall_all@5": recall_all(gold, ranked, 5),
        "recall_all@10": recall_all(gold, ranked, 10),
        "recall_any@5": recall_any(gold, ranked, 5),
        "ndcg_any@10": ndcg_any(gold, ranked, 10),
    }


def evidence_rows(inst, conn, sid_to_mid, prep, base) -> list[dict]:
    """One row per evidence session: its rank at each stage and its features."""
    terms = set(query_terms(inst.question))
    by_date = sorted(inst.sessions, key=lambda s: s[1])
    age_rank = {sid: i / max(1, len(by_date) - 1) for i, (sid, _, _) in enumerate(by_date)}
    out = []
    for sid in inst.answer_session_ids:
        mid = sid_to_mid.get(sid)
        if mid is None:
            continue
        text = conn.execute("SELECT title, content FROM memories WHERE id = ?", (mid,)).fetchone()
        body = f"{text[0]} {text[1]}".lower()
        out.append({
            "final": base.final.index(mid) + 1 if mid in base.final else None,
            "bm25_full": prep.bm25.index(mid) + 1 if mid in prep.bm25 else None,
            "sem": base.sem_rank.get(mid), "fused": base.fused_rank.get(mid),
            "composite": base.composite_rank.get(mid),
            "term_overlap": sum(1 for t in terms if t in body) / max(1, len(terms)),
            "chars": len(text[1]), "age": round(age_rank[sid], 3),
        })  # fmt: skip
    return out


def run(instances, embedder, out: Path, tag: str, grid: str = "knobs") -> dict:
    w = dict(_DEFAULT_WEIGHTS)
    cfgs = configs(grid)
    scores = {n: {m: [] for m in METRICS} for n in [*cfgs, "rel_only"]}
    rows, mismatches, t0 = [], 0, time.time()
    for i, inst in enumerate(instances):
        conn, sid_to_mid = build_store(inst, embedder)
        mid_to_sid = {m: s for s, m in sid_to_mid.items()}
        try:
            prep = prepare(
                conn, query=inst.question, namespace_id=None, embedder=embedder,
                depth=len(sid_to_mid) + 1, piece_depth=MAX_COHORT,
            )  # fmt: skip
            if prep is None:
                continue
            prod = search_mod.search(
                conn, query=inst.question, limit=10, weights=w,
                decay_lambda=DECAY_LAMBDA, embedder=embedder,
            )  # fmt: skip
            traces = {n: rank(conn, prep, k, weights=w, decay_lambda=DECAY_LAMBDA)
                      for n, k in cfgs.items()}  # fmt: skip
            traces["rel_only"] = rank(
                conn, prep, DEFAULT, weights=REL_ONLY, decay_lambda=DECAY_LAMBDA
            )
            mismatches += traces[BASE].final != [m.id for m in prod]
            gold = set(inst.answer_session_ids)
            for n, t in traces.items():
                ranked = [mid_to_sid[m] for m in t.final if m in mid_to_sid]
                for m, v in _metrics(gold, ranked).items():
                    scores[n][m].append(v)
            ev = evidence_rows(inst, conn, sid_to_mid, prep, traces[BASE])
            rows.append({"qid": inst.question_id, "type": inst.question_type, "evidence": ev})
        finally:
            conn.close()
        if (i + 1) % 10 == 0:
            print(f"[phase0-lme] {i + 1}/{len(instances)} {time.time() - t0:.0f}s", file=sys.stderr)
    report = {
        "questions": len(rows),
        "rig_mismatches": mismatches,
        "multi_session": _multi(rows),
        "sweep": summarize(scores, METRICS),
        "sweep_multi": summarize(
            {n: {m: [v for v, r in zip(s[m], rows, strict=True) if r["type"] == "multi-session"]
                 for m in METRICS} for n, s in scores.items()},
            METRICS,
        ),  # fmt: skip
    }
    (out / f"phase0-lme{tag}.json").write_text(json.dumps({**report, "rows": rows}, indent=1))
    return report


def _multi(rows: list[dict]) -> dict:
    """Partial hits (>=1 evidence in top 5 but not all) and found-vs-missed features."""
    multi = [r for r in rows if r["type"] == "multi-session"]
    partial = [r for r in multi if any(e["final"] and e["final"] <= 5 for e in r["evidence"])
               and not all(e["final"] and e["final"] <= 5 for e in r["evidence"])]  # fmt: skip
    found = [e for r in multi for e in r["evidence"] if e["final"] and e["final"] <= 5]
    missed = [e for r in multi for e in r["evidence"] if not (e["final"] and e["final"] <= 5)]

    def mean(es, k):
        vals = [e[k] for e in es if e[k] is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    def share(es, pred):
        return round(sum(1 for e in es if pred(e)) / len(es), 3) if es else None

    def feats(es):
        return {
            "n": len(es),
            "term_overlap": mean(es, "term_overlap"),
            "chars": mean(es, "chars"),
            "age": mean(es, "age"),
            "bm25_top10": share(es, lambda e: e["bm25_full"] and e["bm25_full"] <= 10),
            "bm25_top40": share(es, lambda e: e["bm25_full"] and e["bm25_full"] <= 40),
            "not_in_fts": share(es, lambda e: e["bm25_full"] is None),
            "sem_top10": share(es, lambda e: e["sem"] and e["sem"] <= 10),
            "fused_top10": share(es, lambda e: e["fused"] and e["fused"] <= 10),
        }

    def none_in_top5(r) -> bool:
        return not any(e["final"] and e["final"] <= 5 for e in r["evidence"])

    return {
        "questions": len(multi),
        "evidence_per_question": mean([{"n": len(r["evidence"])} for r in multi], "n"),
        "partial_top5": len(partial),
        "none_top5": sum(1 for r in multi if none_in_top5(r)),
        "found_top5": feats(found),
        "missed_top5": feats(missed),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--embed-cache", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--type", help="only this question_type")
    ap.add_argument("--grid", default="knobs", choices=["knobs", "rrf"])
    a = ap.parse_args()
    from gingugu.embeddings import FastEmbedProvider

    from .embed_cache import CachedEmbedder

    insts = [i for i in load_instances(a.data) if not i.abstention]
    if a.type:
        insts = [i for i in insts if i.question_type == a.type]
    insts = insts[: a.limit]
    kind, cap = a.type or "all", a.limit or "n"
    tag = "" if a.limit is None and a.type is None else f"-{kind}-{cap}"
    emb = CachedEmbedder(FastEmbedProvider(), a.embed_cache)
    if a.grid != "knobs":
        tag += f"-{a.grid}"
    report = run(insts, emb, a.out, tag, a.grid)
    print(json.dumps({k: v for k, v in report.items() if not k.startswith("sweep")}, indent=1))


if __name__ == "__main__":
    main()
