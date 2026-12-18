"""Phase 1 (rebuild #4): score entrants on their pieces, not only their head.

Phase 0 found LongMemEval multi-session misses are a recall gap: 31% of missed
evidence sessions sit past the 40-deep keyword cohort, where a memory is scored
on its HEAD vector only - the first 510 tokens of a ~3,700-token session. Pieces
were only ever measured for cohort members (status.md 1d); "piece vectors beyond
the cohort" was left untested. This rig measures it on Track E (LongMemEval M)
and Track D (unique-phrase probes, live targets), with the replica checked
against production ``search()`` at the defaults on every question.

    python -m bench.v2.phase1_entrants lme --data .../longmemeval_m_cleaned.json \\
        --embed-cache .../embed-cache.db --out <dir> [--type multi-session] [--limit N]
    python -m bench.v2.phase1_entrants d --db <snapshot.db> --out <dir> [--limit N]

Bench-only: nothing in ``src/`` changes.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np

from gingugu import search as search_mod
from gingugu.chunking import QUERY_STOPWORDS, choose_piece, query_terms
from gingugu.config import _DEFAULT_WEIGHTS
from gingugu.embedding_text import embedding_input

from .knobs import DEFAULT, Knobs, Prepared, prepare, rank
from .sweep import BASE, MAX_COHORT, summarize

DECAY_LAMBDA = 0.01


GRID = "entrants"


def configs() -> dict[str, Knobs]:
    out = {BASE: DEFAULT}
    if GRID == "gated":
        for depth in (40, 200):
            for m in (0.5, 1.0):
                out[f"phrase={depth},min={m}"] = Knobs(phrase_depth=depth, phrase_min=m)
        return out
    if GRID == "phrase":
        for depth in (40, 80, 200):
            out[f"phrase={depth}"] = Knobs(phrase_depth=depth)
            out[f"phrase={depth}+max_piece"] = Knobs(phrase_depth=depth, entrant_vec="max_piece")
        return out
    for mode in ("max_piece", "lex_piece"):
        for cap in (5, 10, 20):
            for floor in (0.55, 0.65):
                out[f"{mode},cap={cap},floor={floor}"] = Knobs(
                    entrant_vec=mode, entrant_cap=cap, floor=floor
                )
    return out


def fill_pieces(conn: sqlite3.Connection, prep: Prepared, qvec, query: str) -> None:
    """Every row's best piece cosine, and the lexical piece for deep keyword matches."""
    where = " AND ".join(["c.embedding IS NOT NULL", *prep.filters])
    rows = conn.execute(
        "SELECT c.memory_id, c.chunk, c.start_char, c.end_char, c.embedding FROM memory_chunks c "
        f"JOIN memories m ON m.id = c.memory_id WHERE {where}",
        prep.filter_params,
    ).fetchall()
    if not rows:
        return
    q = np.asarray(qvec, dtype=np.float64)
    mat = np.frombuffer(b"".join(r[4] for r in rows), dtype="<f4").reshape(len(rows), -1)
    mat = mat.astype(np.float64)
    sims = (mat @ q) / (np.linalg.norm(mat, axis=1) * np.linalg.norm(q))
    by_mid: dict[str, dict[int, float]] = {}
    for r, s in zip(rows, sims, strict=True):
        by_mid.setdefault(r[0], {})[r[1]] = float(s)
    for mid, per in by_mid.items():
        prep.max_piece_sims[mid] = max(per.values())
    # Lexical choice beyond the cohort: keyword matches past MAX_COHORT only.
    deep = [m for m in prep.bm25[MAX_COHORT:] if m in by_mid]
    if not deep:
        return
    terms = query_terms(query)
    marks = ", ".join("?" for _ in deep)
    spans: dict[str, list[tuple[int, int, int]]] = {}
    for r in conn.execute(
        f"SELECT memory_id, chunk, start_char, end_char FROM memory_chunks "
        f"WHERE memory_id IN ({marks}) ORDER BY memory_id, chunk",
        deep,
    ):
        spans.setdefault(r[0], []).append((r[1], r[2], r[3]))
    for r in conn.execute(
        f"SELECT id, title, content, about FROM memories WHERE id IN ({marks})", deep
    ):
        text = embedding_input(r["title"], r["content"], r["about"])
        sp = spans.get(r["id"], [])
        chosen = choose_piece(terms, [text[s:e] for _, s, e in sp]) if sp else 0
        if chosen:
            prep.lex_deep_sims[r["id"]] = by_mid[r["id"]].get(sp[chosen][0], 0.0)


_TOK = re.compile(r"\w+", re.UNICODE)


def query_bigrams(query: str) -> set[tuple[str, str]]:
    """Adjacent word pairs of the query, minus pairs that are both filler."""
    toks = [t.lower() for t in _TOK.findall(query)]
    return {
        (a, b)
        for a, b in zip(toks, toks[1:], strict=False)
        if not (a in QUERY_STOPWORDS and b in QUERY_STOPWORDS)
    }


def fill_phrases(prep: Prepared, query: str, depth: int = 200) -> None:
    grams = query_bigrams(query)
    prep.phrase_total = len(grams)
    if not grams:
        return
    for mid in prep.bm25[:depth]:
        row = prep.rows.get(mid)
        if row is None:
            continue
        toks = [t.lower() for t in _TOK.findall(f"{row['title']} {row['content']}")]
        prep.phrase_hits[mid] = len(grams & set(zip(toks, toks[1:], strict=False)))


def _rank_all(conn, prep, query, embedder, ns=None):
    w = dict(_DEFAULT_WEIGHTS)
    qvec = embedder.encode(query)
    fill_pieces(conn, prep, qvec, query)
    fill_phrases(prep, query)
    prod = search_mod.search(
        conn, query=query, namespace_id=ns, limit=10, weights=w,
        decay_lambda=DECAY_LAMBDA, embedder=embedder,
    )  # fmt: skip
    traces = {n: rank(conn, prep, k, weights=w, decay_lambda=DECAY_LAMBDA)
              for n, k in configs().items()}  # fmt: skip
    return traces, traces[BASE].final != [m.id for m in prod]


def run_lme(a) -> dict:
    from gingugu.embeddings import FastEmbedProvider

    from .embed_cache import CachedEmbedder
    from .longmemeval import build_store, load_instances
    from .phase0_lme import METRICS, _metrics

    insts = [i for i in load_instances(a.data) if not i.abstention]
    if a.type:
        insts = [i for i in insts if i.question_type == a.type]
    insts = insts[: a.limit]
    embedder = CachedEmbedder(FastEmbedProvider(), a.embed_cache)
    scores = {n: {m: [] for m in METRICS} for n in configs()}
    types, mismatches, t0 = [], 0, time.time()
    for i, inst in enumerate(insts):
        conn, sid_to_mid = build_store(inst, embedder)
        mid_to_sid = {m: s for s, m in sid_to_mid.items()}
        try:
            prep = prepare(
                conn, query=inst.question, namespace_id=None, embedder=embedder,
                depth=len(sid_to_mid) + 1, piece_depth=MAX_COHORT,
            )  # fmt: skip
            if prep is None:
                continue
            traces, bad = _rank_all(conn, prep, inst.question, embedder)
            mismatches += bad
            gold = set(inst.answer_session_ids)
            for n, t in traces.items():
                ranked = [mid_to_sid[m] for m in t.final if m in mid_to_sid]
                for m, v in _metrics(gold, ranked).items():
                    scores[n][m].append(v)
            types.append(inst.question_type)
        finally:
            conn.close()
        if (i + 1) % 10 == 0:
            print(f"[phase1-lme] {i + 1}/{len(insts)} {time.time() - t0:.0f}s", file=sys.stderr)
    multi = [j for j, t in enumerate(types) if t == "multi-session"]
    return {
        "questions": len(types),
        "rig_mismatches": mismatches,
        "sweep": summarize(scores, METRICS),
        "sweep_multi": (
            summarize(
                {n: {m: [v[j] for j in multi] for m, v in s.items()} for n, s in scores.items()},
                METRICS,
            )
            if multi and len(multi) != len(types)
            else None
        ),
    }


def run_d(a) -> dict:
    from gingugu.embeddings import FastEmbedProvider

    from .phase0_d import FTS_DEPTH, METRICS, _score, _superseded
    from .pool import _namespace_ids
    from .probes import LABELS_FILE, QUESTIONS_FILE
    from .schema import load_questions

    conn = sqlite3.connect(f"file:{a.db}?immutable=1", uri=True)
    conn.row_factory = sqlite3.Row
    embedder = FastEmbedProvider()
    qs = load_questions(a.out / QUESTIONS_FILE)
    labels = json.loads((a.out / LABELS_FILE).read_text())
    qs = [q for q in qs if not _superseded(conn, next(iter(labels[q.id])))][: a.limit]
    scores = {n: {m: [] for m in METRICS} for n in configs()}
    mismatches, t0 = 0, time.time()
    for i, q in enumerate(qs):
        (target,) = labels[q.id]
        ids = _namespace_ids(conn, q.namespaces) if q.namespaces else []
        ns = None if not ids else ids[0] if len(ids) == 1 else ids
        prep = prepare(
            conn, query=q.query, namespace_id=ns, embedder=embedder,
            depth=FTS_DEPTH, piece_depth=MAX_COHORT,
        )  # fmt: skip
        traces, bad = _rank_all(conn, prep, q.query, embedder, ns)
        mismatches += bad
        for n, t in traces.items():
            for m, v in _score(target, t.final).items():
                scores[n][m].append(v)
        if (i + 1) % 50 == 0:
            print(f"[phase1-d] {i + 1}/{len(qs)} {time.time() - t0:.0f}s", file=sys.stderr)
    return {"probes": len(qs), "rig_mismatches": mismatches, "sweep": summarize(scores, METRICS)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("track", choices=["lme", "d"])
    ap.add_argument("--data")
    ap.add_argument("--embed-cache")
    ap.add_argument("--db", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--type")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--grid", default="entrants", choices=["entrants", "phrase", "gated"])
    a = ap.parse_args()
    global GRID
    GRID = a.grid
    report = run_lme(a) if a.track == "lme" else run_d(a)
    tag = f"-{a.type}" if a.type else ""
    tag += "" if a.grid == "entrants" else f"-{a.grid}"
    tag += f"-{a.limit}" if a.limit else ""
    (a.out / f"phase1-{a.track}{tag}.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({k: v for k, v in report.items() if not k.startswith("sweep")}))


if __name__ == "__main__":
    main()
