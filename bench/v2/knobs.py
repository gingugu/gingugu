"""A traced, parameterised replica of production ``search()`` for diagnosis.

Production ``search`` answers "what are the top k?". Diagnosis needs "where did
the target sit at every stage, and what would a different knob have done?", so
this splits one search into a PREPARE step (the expensive part: the FTS pool,
the query vector, every cosine) and a cheap RANK step that takes ``Knobs``.
One prepared query can then be ranked under many configurations.

The replica is only worth anything if, at the default knobs, it returns exactly
what production returns - ``bench.v2.attribution`` checks that on every question
before it reports a single number. Bench-only: nothing in ``src/`` changes.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from gingugu import decay, phrase_rank
from gingugu import embeddings as emb
from gingugu import search as search_mod
from gingugu import semantic_pool as sp
from gingugu.chunking import cohort_vectors
from gingugu.models import Memory
from gingugu.search import BM25_WEIGHTS as DEFAULT_BM25_WEIGHTS
from gingugu.search import build_match_query
from gingugu.search_common import COLUMNS, build_filters
from gingugu.supersession import collapse_superseded


@dataclass(frozen=True)
class Knobs:
    """Production values are the defaults (src/gingugu/search.py, semantic_pool.py)."""

    rrf_k: int = search_mod._RRF_K
    w_sem: float = search_mod._SEMANTIC_WEIGHT  # weight on the semantic RRF term; BM25's is 1
    cohort: int = sp.SEMANTIC_COHORT
    entrant_cap: int = sp.ENTRANT_CAP
    floor: float = sp._SEMANTIC_ENTRY_MIN
    # How an ENTRANT (a memory outside the keyword pool) is scored. Production
    # uses its head vector; phase 1 measures pieces beyond the cohort:
    # "max_piece" = best of head and every piece, "lex_piece" = the lexically
    # chosen piece (keyword matches past the pool only; others keep the head).
    entrant_vec: str = "head"
    # Re-rank the top ``phrase_depth`` FTS rows by how many of the query's
    # adjacent word pairs they hold verbatim (0 = off; production: phrase_rank).
    phrase_depth: int = phrase_rank.PHRASE_DEPTH
    # Only a row holding at least this share of the query's pairs is promoted
    # (and at least 2 pairs); below it the row keeps its BM25 place.
    # (0.0 = promote on any pair; production promotes only every-pair holders).
    phrase_min: float = 1.0


DEFAULT = Knobs()


@dataclass
class Prepared:
    """Everything about one query that does not depend on the knobs."""

    bm25: list[str]  # FTS pool ids, best first, up to the prepare depth
    head_sims: dict[str, float]  # cosine on the head vector, every filtered row
    piece_sims: dict[str, float]  # cosine on the lexically chosen piece, top of pool
    filters: list[str]
    filter_params: list[object]
    rows: dict[str, sqlite3.Row] = field(default_factory=dict)
    max_piece_sims: dict[str, float] = field(default_factory=dict)  # best piece, every row
    lex_deep_sims: dict[str, float] = field(default_factory=dict)  # lexical piece, deep FTS
    phrase_hits: dict[str, int] = field(default_factory=dict)  # query bigrams held, deep FTS
    phrase_total: int = 0  # how many pairs the query has


@dataclass
class Trace:
    final: list[str]
    bm25_rank: dict[str, int]
    sem_rank: dict[str, int]
    fused_rank: dict[str, int]  # by fused relevance alone, before the composite
    composite_rank: dict[str, int]  # after the composite, before supersession


def prepare(
    conn: sqlite3.Connection,
    *,
    query: str,
    namespace_id: str | list[str] | None,
    embedder,
    depth: int,
    piece_depth: int | None = None,
    limit: int = 10,
    created_before: str | None = None,
    bm25_weights: tuple[float, ...] | None = None,
    match: str | None = None,
) -> Prepared | None:
    """``depth`` FTS rows (to locate a deep target); pieces for the top ``piece_depth``.

    ``bm25_weights`` (title, content, about) re-weights FTS5's bm25 columns; None is
    production's ``search.BM25_WEIGHTS``. ``match`` overrides the FTS MATCH
    string only; the query vector, piece terms and phrase pairs keep ``query``.

    Pieces only ever score cohort members, so ``piece_depth`` must cover the
    largest cohort any knob will ask for; it defaults to ``depth``.
    """
    match = match or build_match_query(query)
    if match is None:
        return None
    filters, params = build_filters(namespace_id=namespace_id, created_before=created_before)
    where = " AND ".join(["memories_fts MATCH ?", *filters])
    weights = DEFAULT_BM25_WEIGHTS if bm25_weights is None else bm25_weights
    bm25 = "bm25(memories_fts" + "".join(f", {float(x)}" for x in weights) + ")"
    rows = conn.execute(
        f"SELECT {COLUMNS}, {bm25} AS bm25_score FROM memories_fts "
        f"JOIN memories m ON m.rowid = memories_fts.rowid WHERE {where} "
        "ORDER BY bm25_score LIMIT ?",
        [match, *params, max(depth, limit, phrase_rank.PHRASE_DEPTH)],
    ).fetchall()
    prep = Prepared([r["id"] for r in rows], {}, {}, filters, params, {r["id"]: r for r in rows})
    grams = phrase_rank.query_bigrams(query)
    prep.phrase_total = len(grams)
    if grams:
        prep.phrase_hits = {
            r["id"]: phrase_rank.phrase_hits(grams, f"{r['title'] or ''} {r['content'] or ''}")
            for r in rows
        }
    if embedder is None or not getattr(embedder, "enabled", False):
        return prep
    qvec = embedder.encode(query)
    if qvec is None:
        return prep
    ewhere = " AND ".join(["e.dim = ?", *filters])
    for r in conn.execute(
        "SELECT m.id, e.embedding FROM memory_embeddings e JOIN memories m ON m.id = e.memory_id "
        f"WHERE {ewhere}",
        [embedder.dim, *params],
    ):
        prep.head_sims[r["id"]] = emb.cosine(qvec, emb.unpack(r["embedding"]))
    # Production chooses pieces on the cohort AFTER phrase promotion, so a holder
    # promoted from below ``piece_depth`` must have its piece too.
    full = prep.phrase_total >= phrase_rank.MIN_PAIRS
    promotable = {m for m, h in prep.phrase_hits.items() if full and h == prep.phrase_total}
    pieced = set(prep.bm25[: piece_depth or depth]) | promotable
    for mid, vec in cohort_vectors(conn, embedder, query, sorted(pieced)).items():
        prep.piece_sims[mid] = emb.cosine(qvec, vec)
    return prep


def _semantic_ranks(prep: Prepared, k: Knobs, pool: list[str]) -> dict[str, int]:
    """``semantic_pool`` with its knobs exposed; same rules, same tie order."""
    if not prep.head_sims:
        return {}
    cohort = set(pool[: k.cohort])
    in_pool = set(pool)
    cands, entrants = [], []
    for mid, head in prep.head_sims.items():
        sim = prep.piece_sims.get(mid, head) if mid in cohort else _entrant_sim(prep, k, mid, head)
        if mid in cohort:
            cands.append((mid, sim))
        elif mid in in_pool:
            continue
        elif sim >= k.floor:
            entrants.append((mid, sim))
    entrants.sort(key=lambda x: x[1], reverse=True)
    sims = cands + entrants[: k.entrant_cap]
    sims.sort(key=lambda x: x[1], reverse=True)
    return {mid: i + 1 for i, (mid, _) in enumerate(sims)}


def _entrant_sim(prep: Prepared, k: Knobs, mid: str, head: float) -> float:
    if k.entrant_vec == "max_piece":
        return max(head, prep.max_piece_sims.get(mid, head))
    if k.entrant_vec == "lex_piece":
        return prep.lex_deep_sims.get(mid, prep.piece_sims.get(mid, head))
    return head


def _fuse(bm25: dict[str, int], sem: dict[str, int], k: Knobs) -> dict[str, float]:
    def rrf(rank: int) -> float:
        return 1.0 / (k.rrf_k + rank)

    max_score = (1.0 + k.w_sem) * rrf(1) if sem else rrf(1)
    out = {}
    for mid in set(bm25) | set(sem):
        s = rrf(bm25[mid]) if mid in bm25 else 0.0
        if mid in sem:
            s += k.w_sem * rrf(sem[mid])
        out[mid] = min(1.0, s / max_score)
    return out


def rank(
    conn: sqlite3.Connection,
    prep: Prepared,
    knobs: Knobs,
    *,
    weights: dict[str, float],
    decay_lambda: float,
    limit: int = 10,
) -> Trace:
    # The FTS pool is max(cohort, limit) deep in production; a bigger cohort
    # knob therefore also deepens the BM25 pool, exactly as it would in src.
    order = prep.bm25
    if knobs.phrase_depth:
        need = 1
        if knobs.phrase_min:
            need = max(phrase_rank.MIN_PAIRS, knobs.phrase_min * prep.phrase_total)

        def hits(mid: str) -> int:
            h = prep.phrase_hits.get(mid, 0)
            return h if h >= need else 0

        head = sorted(enumerate(order[: knobs.phrase_depth]), key=lambda x: (-hits(x[1]), x[0]))
        order = [mid for _, mid in head] + order[knobs.phrase_depth :]
    pool = order[: max(knobs.cohort, limit)]
    bm25 = {mid: i + 1 for i, mid in enumerate(pool)}
    sem = _semantic_ranks(prep, knobs, pool)
    fused = _fuse(bm25, sem, knobs)
    missing = [m for m in fused if m not in prep.rows]
    if missing:
        marks = ", ".join("?" for _ in missing)
        for r in conn.execute(f"SELECT {COLUMNS} FROM memories m WHERE m.id IN ({marks})", missing):
            prep.rows[r["id"]] = r
    mems = []
    for mid, rel in fused.items():
        row = prep.rows[mid]
        mem = Memory(**{c: row[c] for c in row.keys() if c != "bm25_score"})
        mem.score = sum(
            decay.score_parts(
                relevance=rel,
                last_confirmed=mem.last_confirmed,
                updated_at=mem.updated_at,
                created_at=mem.created_at,
                access_count=mem.access_count,
                confidence=mem.confidence.value,
                weights=weights,
                decay_lambda=decay_lambda,
            ).values()
        )
        mems.append(mem)
    mems.sort(key=lambda m: (-(m.score or 0.0), m.id))
    composite = {m.id: i + 1 for i, m in enumerate(mems)}
    by_rel = sorted(fused, key=lambda mid: (-fused[mid], mid))
    final = collapse_superseded(conn, mems, prep.filters, prep.filter_params)[:limit]
    return Trace(
        final=[m.id for m in final],
        bm25_rank=bm25,
        sem_rank=sem,
        fused_rank={mid: i + 1 for i, mid in enumerate(by_rel)},
        composite_rank=composite,
    )
