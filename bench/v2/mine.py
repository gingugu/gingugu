"""Mine bench v2 questions out of the real query log.

Real queries beat invented ones: they carry the phrasing, typos and context an
actual agent or human used. Track A is agent-issued searches; track B is human
prompts captured by the hook. Hook rows before ``HOOK_CLEAN_SINCE`` stored
unstripped harness text, so they are excluded by default. Sampling is a sha256
sort over a seed, so a given seed always yields the same set on the same log.
"""

from __future__ import annotations

import hashlib
import sqlite3

from .schema import Question

HOOK_CLEAN_SINCE = "2026-11-03"
MIN_QUERY_CHARS = 8
_AGENT_TOOLS = ("recall", "search", "context")


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def _fetch(conn: sqlite3.Connection, track: str, since: str | None) -> list[sqlite3.Row]:
    if track == "A":
        marks = ",".join("?" for _ in _AGENT_TOOLS)
        sql = f"SELECT * FROM query_log WHERE tool IN ({marks})"
        params: list[str] = list(_AGENT_TOOLS)
        floor = since
    elif track == "B":
        sql = "SELECT * FROM query_log WHERE tool = 'hook'"
        params = []
        floor = since or HOOK_CLEAN_SINCE
    else:
        raise ValueError(f"cannot mine track {track!r}; only A and B")
    if floor:
        sql += " AND created_at >= ?"
        params.append(floor)
    return conn.execute(sql + " ORDER BY created_at, id", params).fetchall()


def mine(
    conn: sqlite3.Connection, *, track: str, n: int, seed: str, since: str | None = None
) -> list[Question]:
    """Return up to ``n`` deterministic, deduplicated questions for a track."""
    seen: set[str] = set()
    questions: list[Question] = []
    for row in _fetch(conn, track, since):
        text = (row["query"] or "").strip()
        if len(text) < MIN_QUERY_CHARS or "<task-notification>" in text:
            continue
        # A subagent's hand-back reaches the prompt hook as if the human typed it
        # (~17% of Nov-Dec hook rows). It is harness traffic, not a question.
        if text.startswith("<agent-message"):
            continue
        key = _normalize(text)
        if key in seen:
            continue
        seen.add(key)
        namespaces = tuple(s.strip() for s in (row["namespaces"] or "").split(",") if s.strip())
        questions.append(
            Question(
                id=f"{track}-{row['id'][:12]}",
                track=track,
                query=text,
                namespaces=namespaces,
                asked_at=row["created_at"],
                source=f"query_log:{row['id']}",
            )
        )
    questions.sort(key=lambda q: hashlib.sha256(f"{seed}:{q.id}".encode()).hexdigest())
    return questions[:n]
