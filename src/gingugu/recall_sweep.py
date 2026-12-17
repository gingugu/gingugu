"""Read-only sweep that feeds the involuntary-recall gate.

Kept apart from ``recall_gate`` so the gate stays pure arithmetic over plain
dataclasses and can be tested without a database, a model, or a brain to point
at. Everything that touches the world lives here.

The connection is opened ``mode=ro`` deliberately. This code runs on the user's
keystroke, before their prompt is processed, on every single turn - it must be
incapable of migrating a schema, taking a write lock, or leaving a journal
behind next to a server that owns the file.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .recall_gate import Candidate, GateConfig, lexical_terms
from .vector_scan import cosine_many

# Long enough to summarise, short enough that three of them are cheap.
SUMMARY_CHARS = 200

# BM25 depth. The lexical half is a REQUIREMENT filter, not a ranker - it only
# has to answer "did this memory share subject matter with the prompt at all",
# so a generous pool costs nothing and avoids penalising a true hit that ranks
# low lexically because the prompt was wordy.
LEXICAL_POOL = 60

_SWEEP_SQL = """
SELECT m.id, m.title, m.content, m.type, n.name, e.embedding
  FROM memory_embeddings e
  JOIN memories m    ON m.id = e.memory_id
  JOIN namespaces n  ON n.id = m.namespace_id
 WHERE n.name IN ({placeholders})
   AND m.confidence != 'deprecated'
   AND m.pinned = 0
   AND m.id NOT IN (
        SELECT target_id FROM relations WHERE relation_type = 'supersedes'
   )
"""

_LEXICAL_SQL = """
SELECT m.id
  FROM memories_fts f
  JOIN memories m   ON m.rowid = f.rowid
  JOIN namespaces n ON n.id = m.namespace_id
 WHERE memories_fts MATCH ?
   AND n.name IN ({placeholders})
   AND m.confidence != 'deprecated'
 ORDER BY bm25(memories_fts)
 LIMIT ?
"""


def sqlite_uri(db_path: Path, mode: str) -> str:
    """A ``file:`` URI for ``db_path`` that SQLite cannot misread.

    Interpolating the raw path would let a ``?`` or ``#`` in it end the
    filename early, dropping ``mode`` so SQLite falls back to read-write-create
    and makes a stray empty database. ``as_uri`` percent-encodes both.
    """
    return f"{Path(db_path).resolve().as_uri()}?mode={mode}"


def connect_readonly(db_path: Path) -> sqlite3.Connection:
    """Open the brain read-only. Raises if the file is not there."""
    return sqlite3.connect(sqlite_uri(db_path, "ro"), uri=True)


def sweep(
    conn: sqlite3.Connection,
    query_vec: list[float],
    namespaces: list[str],
    *,
    config: GateConfig | None = None,
) -> list[Candidate]:
    """Score every eligible memory against ``query_vec``.

    Three exclusions are pushed into SQL rather than applied afterwards, each
    for its own reason:

    - ``deprecated`` is knowledge the user retired.
    - ``pinned = 0`` because pins already load unconditionally at session
      start. Injecting one spends context twice on a memory that is provably
      present, and crowds out the cap with something already read.
    - superseded memories, because a replaced memory injected as current
      states something the store itself has recorded as no longer true. The
      graph knows this, so the sweep should never have to guess.
    """
    cfg = config or GateConfig()
    if not namespaces:
        return []
    marks = ",".join("?" * len(namespaces))
    rows = conn.execute(_SWEEP_SQL.format(placeholders=marks), namespaces).fetchall()

    rows = [r for r in rows if r[3] in cfg.types]
    # One vectorized pass (vector_scan), same float64 arithmetic as the loop it
    # replaced. A vector of another width came from another model, so it is in
    # another space: it scores 0.0, "no evidence", and stays out of the matrix.
    width = 4 * len(query_vec)
    same = [i for i, r in enumerate(rows) if len(r[5] or b"") == width]
    scores = [0.0] * len(rows)
    for i, s in zip(same, cosine_many(query_vec, [rows[i][5] for i in same]), strict=True):
        scores[i] = s
    out: list[Candidate] = []
    for (mem_id, title, content, mtype, namespace, _), score in zip(rows, scores, strict=True):
        summary = " ".join((content or "").split())[:SUMMARY_CHARS]
        out.append(
            Candidate(
                id=mem_id,
                title=title,
                summary=summary,
                namespace=namespace,
                type=mtype,
                similarity=score,
            )
        )
    return out


def lexical_matches(
    conn: sqlite3.Connection,
    prompt: str,
    namespaces: list[str],
    *,
    pool: int = LEXICAL_POOL,
) -> set[str]:
    """Ids a BM25 query over the prompt's terms also matched.

    Returns an empty set when the prompt yields no usable terms or FTS rejects
    the query. That is a real answer, not an error: with no lexical evidence
    the gate should decline rather than fall back to similarity alone, which is
    exactly the permissive behaviour the lexical half exists to remove.
    """
    terms = lexical_terms(prompt)
    if not terms or not namespaces:
        return set()
    match = " OR ".join(f'"{t}"' for t in terms)
    marks = ",".join("?" * len(namespaces))
    try:
        rows = conn.execute(
            _LEXICAL_SQL.format(placeholders=marks),
            (match, *namespaces, pool),
        ).fetchall()
    except sqlite3.OperationalError:
        # A prompt can contain anything; FTS5 syntax errors are expected input,
        # not bugs. Declining beats crashing on the user's keystroke.
        return set()
    return {r[0] for r in rows}
