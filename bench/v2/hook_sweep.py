"""Track B head-to-head: re-tuned prompt-hook gate vs search() with a cutoff.

Two families of injection policy, scored on the same 600 real prompts:

- ``gate``: the hook's own sweep -> lexical -> ``recall_gate.select``, over a
  grid of bar x margin x require_lexical (cap stays 3).
- ``search``: production search(), filtered to what the hook may inject
  (actionable types, not pinned), injecting top-1 only when its composite
  score - or its lead over #2 - clears a percentile cutoff.

Both are time-boxed to the prompt's ``asked_at`` (the sweep is filtered here;
``hook_gate`` does not do that). Without ``--judge`` it reports how many picks
are ungraded; with it, those are graded first.

    python -m bench.v2.hook_sweep --out bench/local/v2 [--judge]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from gingugu import search as search_mod
from gingugu.config import _DEFAULT_WEIGHTS
from gingugu.embeddings import FastEmbedProvider
from gingugu.recall_gate import ACTIONABLE_TYPES, GateConfig, select
from gingugu.recall_sweep import lexical_matches, sweep

from .hook_gate import JUDGE, JUDGE_WORKERS, SNAPSHOT
from .pool import _namespace_ids
from .run import DECAY_LAMBDA, LockedCache, _open, judge_all
from .schema import load_questions

BARS = (0.68, 0.70, 0.72, 0.74, 0.76, 0.78, 0.80)
MARGINS = (0.05, 0.10, 0.15)
PCTS = (0.0, 0.25, 0.5, 0.75, 0.9)


def _search_top(conn, emb, q, eligible: set[str]) -> list[tuple[str, float]]:
    ns = None
    if q.namespaces:
        ids = _namespace_ids(conn, q.namespaces)
        if not ids:
            return []
        ns = ids[0] if len(ids) == 1 else ids
    found = search_mod.search(
        conn, query=q.query, namespace_id=ns, limit=10, weights=dict(_DEFAULT_WEIGHTS),
        decay_lambda=DECAY_LAMBDA, embedder=emb, created_before=q.asked_at,
    )  # fmt: skip
    return [(m.id, m.score or 0.0) for m in found if m.id in eligible][:2]


def collect(out: Path, db: Path) -> list[dict]:
    """Per prompt: the time-boxed sweep, lexical ids, and eligible search top-2."""
    qs = [q for q in load_questions(out / "questions.jsonl") if q.track == "B"]
    emb = FastEmbedProvider()
    conn = _open(db)
    raw = sqlite3.connect(f"file:{db}?immutable=1", uri=True)
    born = dict(raw.execute("SELECT id, created_at FROM memories"))
    eligible = {
        r[0]
        for r in raw.execute(
            "SELECT id, type FROM memories WHERE pinned = 0 AND confidence != 'deprecated'"
        )
        if r[1] in ACTIONABLE_TYPES
    }
    wide = GateConfig(bar=0.0, margin=-1.0)
    rows = []
    for q in qs:
        ns = list(q.namespaces)
        cands = sweep(raw, list(emb.encode(q.query)), ns, config=wide)
        if q.asked_at:
            cands = [c for c in cands if born.get(c.id, "") < q.asked_at]
        rows.append(
            {
                "q": q,
                "cands": cands,
                "lex": lexical_matches(raw, q.query, ns),
                "top": _search_top(conn, emb, q, eligible),
            }
        )
    return rows


def policies(rows: list[dict]) -> dict[str, list[list[str]]]:
    """Every policy's picks, per prompt, in prompt order."""
    out: dict[str, list[list[str]]] = {}
    for bar in BARS:
        for margin in MARGINS:
            for lex in (True, False):
                cfg = GateConfig(bar=bar, margin=margin, require_lexical=lex)
                key = f"gate bar={bar:.2f} margin={margin:.2f} lex={'y' if lex else 'n'}"
                out[key] = [
                    [c.id for c in select(r["cands"], lexical_ids=r["lex"], config=cfg)]
                    for r in rows
                ]
    scores = sorted(r["top"][0][1] for r in rows if r["top"])
    leads = sorted(
        r["top"][0][1] - (r["top"][1][1] if len(r["top"]) > 1 else 0.0) for r in rows if r["top"]
    )
    for p in PCTS:
        t = scores[int(len(scores) * p)]
        out[f"search score>=p{int(p * 100)} ({t:.3f})"] = [
            [r["top"][0][0]] if r["top"] and r["top"][0][1] >= t else [] for r in rows
        ]
        lt = leads[int(len(leads) * p)]
        out[f"search lead>=p{int(p * 100)} ({lt:.3f})"] = [
            (
                [r["top"][0][0]]
                if r["top"] and r["top"][0][1] - (r["top"][1][1] if len(r["top"]) > 1 else 0) >= lt
                else []
            )
            for r in rows
        ]
    return out


def score(rows, picks, cache) -> dict:
    n = len(rows)
    g = {0: 0, 1: 0, 2: 0, "U": 0}
    fired = served = 0
    for r, ids in zip(rows, picks, strict=True):
        qid = r["q"].id
        fired += bool(ids)
        grades = [cache.get(qid, m, JUDGE) for m in ids]
        for x in grades:
            g["U" if x is None else x] += 1
        served += 2 in grades
    total = sum(g.values())
    return {
        "fired": fired, "picks": total, "g2": g[2], "g1": g[1], "g0": g[0], "U": g["U"],
        "prec": g[2] / total if total else 0.0, "noise_per100": 100 * g[0] / n,
        "served": served,
    }  # fmt: skip


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, default=Path("bench/local/v2"))
    ap.add_argument("--db", type=Path, default=None, help=f"default: <out>/{SNAPSHOT}")
    ap.add_argument("--judge", action="store_true", help="grade ungraded picks (LLM calls)")
    args = ap.parse_args(argv)
    db = args.db or args.out / SNAPSHOT
    cache = LockedCache(args.out / "judgments.jsonl")
    pools = json.loads((args.out / "pools.json").read_text())
    rows = collect(args.out, db)
    pol = policies(rows)
    todo: dict[str, set[str]] = {}
    for picks in pol.values():
        for r, ids in zip(rows, picks, strict=True):
            for m in ids:
                if cache.get(r["q"].id, m, JUDGE) is None:
                    todo.setdefault(r["q"].id, set()).add(m)
    print(f"ungraded: {sum(map(len, todo.values()))} pairs over {len(todo)} prompts")
    if args.judge and todo:
        byq = {r["q"].id: r["q"] for r in rows}
        work = [(byq[qid], sorted(ids)) for qid, ids in todo.items()]
        judge_all(_open(db), work, model=JUDGE, cache=cache, workers=JUDGE_WORKERS)
    answerable = sum(
        any(cache.get(r["q"].id, m, JUDGE) == 2 for m in pools.get(r["q"].id, {})) for r in rows
    )
    print(f"prompts {len(rows)}; answerable per pool {answerable}")
    res = {k: score(rows, v, cache) for k, v in pol.items()}
    (args.out / "hook-sweep.json").write_text(json.dumps(res, indent=1))
    print(f"{'policy':44} fired picks  g2  g1  g0   U  prec noise/100 served")
    for k, s in sorted(res.items(), key=lambda kv: -kv[1]["served"]):
        print(
            f"{k:44} {s['fired']:5} {s['picks']:5} {s['g2']:3} {s['g1']:3} {s['g0']:3}"
            f" {s['U']:3} {s['prec']:5.0%} {s['noise_per100']:9.1f} {s['served']:6}"
        )


if __name__ == "__main__":
    main()
