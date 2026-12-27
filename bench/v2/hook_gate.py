"""Track B (real user prompts): what the prompt hook's gate injects vs what
production search() ranks, graded with the existing judge cache.

The hook does not call search(): it runs its own sweep -> lexical -> gate
pipeline (``gingugu.recall_pick``), so retrieval changes never reach it. This
measures both on the same prompts. Read-only: an immutable snapshot, and no
judging calls unless ``--judge`` - a pick nobody judged is reported as ``U``.

    python -m bench.v2.hook_gate --out bench/local/v2

Writes ``hook-vs-search.json`` (one row per prompt) under ``--out``. Caveat:
the sweep is not time-boxed to the prompt's ``asked_at``; search() is.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter
from pathlib import Path

from gingugu.config import _DEFAULT_WEIGHTS
from gingugu.embeddings import FastEmbedProvider
from gingugu.recall_gate import GateConfig, select
from gingugu.recall_sweep import lexical_matches, sweep

from .pool import search_retriever
from .run import DECAY_LAMBDA, LockedCache, _open, judge_all
from .schema import load_questions

SNAPSHOT = "brain-bench-2026-12-15.db"
JUDGE = "sonnet"
JUDGE_WORKERS = 4


def measure(out: Path, db: Path, cfg: GateConfig, *, judge: bool = False) -> list[dict]:
    """One row per track B prompt: the gate's picks, search()'s top 3, grades.

    With ``judge``, any pick or search hit the cache has no grade for is sent to
    the judge first (``run.judge_all``), so the report has no ``U`` left in it.
    """
    qs = [q for q in load_questions(out / "questions.jsonl") if q.track == "B"]
    cache = LockedCache(out / "judgments.jsonl")
    pools = json.loads((out / "pools.json").read_text())
    emb = FastEmbedProvider()
    conn = _open(db)
    raw = sqlite3.connect(f"file:{db}?immutable=1", uri=True)
    search = search_retriever(
        conn, embedder=emb, weights=dict(_DEFAULT_WEIGHTS), decay_lambda=DECAY_LAMBDA
    )

    found = []
    for q in qs:
        ns = list(q.namespaces)
        cands = sweep(raw, list(emb.encode(q.query)), ns, config=cfg)
        lex = lexical_matches(raw, q.query, ns)
        picked = [c.id for c in select(cands, lexical_ids=lex, config=cfg)]
        ranked = sorted(cands, key=lambda c: c.similarity, reverse=True)
        median = ranked[len(ranked) // 2].similarity if ranked else 0.0
        found.append((q, picked, search(q, 3), ranked[0] if ranked else None, median, lex))

    if judge:
        work = [
            (q, [m for m in dict.fromkeys(p + s) if cache.get(q.id, m, JUDGE) is None])
            for q, p, s, *_ in found
        ]
        work = [w for w in work if w[1]]
        print(f"judging {sum(len(ids) for _, ids in work)} pairs over {len(work)} prompts")
        judge_all(conn, work, model=JUDGE, cache=cache, workers=JUDGE_WORKERS)

    def grade(qid: str, mid: str):
        g = cache.get(qid, mid, JUDGE)
        return "U" if g is None else g

    return [
        {
            "id": q.id,
            "q": q.query[:120],
            "answerable": any(cache.get(q.id, m, JUDGE) == 2 for m in pools.get(q.id, {})),
            "picked": [(m, grade(q.id, m)) for m in picked],
            "top_sim": round(top.similarity, 3) if top else None,
            "top_gap": round(top.similarity - median, 3) if top else None,
            "top_lex": (top.id in lex) if top else None,
            "search3": [(m, grade(q.id, m)) for m in s3],
        }
        for q, picked, s3, top, median, lex in found
    ]


def report(rows: list[dict], cfg: GateConfig) -> None:
    n = len(rows)
    fired = [r for r in rows if r["picked"]]
    print(f"B prompts: {n}; answerable (grade 2 in pool): {sum(r['answerable'] for r in rows)}")
    picked = Counter(g for r in fired for _, g in r["picked"])
    print(f"gate fired: {len(fired)} ({len(fired) / n:.1%}); picked grades {dict(picked)}")
    why: Counter[str] = Counter()
    for r in rows:
        if r["picked"] or r["top_sim"] is None:
            continue
        if r["top_sim"] < cfg.bar:
            why[f"below bar {cfg.bar}"] += 1
        elif r["top_gap"] < cfg.margin:
            why[f"margin < {cfg.margin}"] += 1
        elif not r["top_lex"]:
            why["no lexical match"] += 1
        else:
            why["other (type/suppressed)"] += 1
    print("silent because (top candidate):", dict(why))
    sims = sorted(r["top_sim"] for r in rows if r["top_sim"] is not None)
    pcts = [sims[int(len(sims) * p)] for p in (0.1, 0.25, 0.5, 0.75, 0.9)]
    print("top cosine p10/25/50/75/90:", pcts)
    for k in (1, 3):
        grades = Counter(g for r in rows for _, g in r["search3"][:k])
        print(f"search top-{k} grades:", dict(grades))
    ans = [r for r in rows if r["answerable"]]
    hit1 = sum(1 for r in ans if r["search3"] and r["search3"][0][1] == 2)
    hitg = sum(1 for r in ans if any(g == 2 for _, g in r["picked"]))
    print(f"answerable: search top-1 grade 2 in {hit1}/{len(ans)}; ", end="")
    print(f"gate injects a grade 2 in {hitg}/{len(ans)}")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=Path("bench/local/v2"))
    ap.add_argument("--db", type=Path, default=None, help=f"default: <out>/{SNAPSHOT}")
    ap.add_argument("--judge", action="store_true", help="grade unjudged picks first (LLM calls)")
    args = ap.parse_args(argv)
    cfg = GateConfig()
    rows = measure(args.out, args.db or args.out / SNAPSHOT, cfg, judge=args.judge)
    (args.out / "hook-vs-search.json").write_text(json.dumps(rows, indent=1))
    report(rows, cfg)


if __name__ == "__main__":
    main()
