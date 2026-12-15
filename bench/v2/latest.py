"""Track C: "what is the current state of X" questions from supersession chains.

A chain is a head memory plus everything it (transitively) supersedes. The head
is the right answer and every ancestor is on topic but stale, so the labels are
structural and need no judge. The question is written by an LLM from the OLDEST
ancestor only: showing it the head would leak the answer into the query.
"""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .schema import Question

QUESTION_PROMPT_VERSION = "v1"
CONTENT_CHARS = 700

QUESTION_PROMPT = (
    "Here is an old note from an AI coding agent's memory. Write the one question the "
    "agent would ask its memory to find the CURRENT, up-to-date state of this same topic. "
    "Do not copy distinctive phrases or IDs verbatim; paraphrase like a person who "
    "half-remembers it. Reply with only the question.\n\n"
    "Title: {title}\n{content}\n"
)


@dataclass(frozen=True)
class Chain:
    head_id: str
    ancestor_ids: tuple[str, ...]  # newest -> oldest by created_at
    namespace: str


def find_chains(conn: sqlite3.Connection) -> list[Chain]:
    """Every live head with its transitive, same-namespace, strictly older ancestors."""
    edges = conn.execute(
        "SELECT source_id, target_id FROM relations WHERE relation_type = 'supersedes'"
    ).fetchall()
    targets = {e["target_id"] for e in edges}
    out: dict[str, list[str]] = {}
    for e in edges:
        out.setdefault(e["source_id"], []).append(e["target_id"])
    info = {
        r["id"]: r
        for r in conn.execute(
            "SELECT m.id, m.created_at, m.confidence, n.name AS ns "
            "FROM memories m JOIN namespaces n ON n.id = m.namespace_id"
        )
    }
    chains: list[Chain] = []
    for head in sorted(set(out) - targets):
        h = info.get(head)
        if h is None or h["confidence"] == "deprecated":
            continue
        seen = {head}
        stack = [head]
        while stack:
            for tgt in out.get(stack.pop(), []):
                if tgt not in seen and tgt in info and info[tgt]["ns"] == h["ns"]:
                    seen.add(tgt)
                    stack.append(tgt)
        seen.discard(head)
        if not seen or any(info[a]["created_at"] > h["created_at"] for a in seen):
            continue
        ordered = sorted(seen, key=lambda a: (info[a]["created_at"], a), reverse=True)
        chains.append(Chain(head, tuple(ordered), h["ns"]))
    return chains


def build_question_prompt(conn: sqlite3.Connection, chain: Chain) -> str:
    """Prompt built from the oldest ancestor only; the head never appears in it."""
    row = conn.execute(
        "SELECT title, content FROM memories WHERE id = ?", (chain.ancestor_ids[-1],)
    ).fetchone()
    return QUESTION_PROMPT.format(title=row["title"], content=row["content"][:CONTENT_CHARS])


def parse_question(text: str) -> str:
    """First non-empty line, minus a 'Question:' label and quotes; ValueError if unusable."""
    line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    if line.lower().startswith("question:"):
        line = line[len("question:") :].strip()
    line = line.strip("\"'“”").strip()
    if not 8 <= len(line) <= 300:
        raise ValueError(f"question length {len(line)} out of range")
    return line


def _ask(call: Callable[[str], str], prompt: str) -> str | None:
    for _ in range(2):
        try:
            return parse_question(call(prompt))
        except ValueError:
            continue
    return None


def make_questions(
    conn: sqlite3.Connection,
    chains: Sequence[Chain],
    *,
    n: int,
    seed: str,
    call: Callable[[str], str],
) -> list[tuple[Question, dict[str, int]]]:
    """Sample chains deterministically and ask the model for a question per chain."""
    picked = sorted(
        chains, key=lambda c: hashlib.sha256(f"{seed}:{c.head_id}".encode()).hexdigest()
    )[:n]
    out: list[tuple[Question, dict[str, int]]] = []
    for chain in picked:
        query = _ask(call, build_question_prompt(conn, chain))
        if query is None:
            continue
        question = Question(
            id=f"C-{chain.head_id[:12]}",
            track="C",
            query=query,
            namespaces=(chain.namespace,),
            asked_at=None,
            source=f"chain:{chain.head_id}",
        )
        grades = {chain.head_id: 2, **{a: 0 for a in chain.ancestor_ids}}
        out.append((question, grades))
    return out


def latest_at_1(head_id: str, retrieved: Sequence[str]) -> float:
    return 1.0 if retrieved and retrieved[0] == head_id else 0.0


def stale_above_head(
    head_id: str, ancestor_ids: Sequence[str], retrieved: Sequence[str], k: int = 10
) -> bool:
    """True when a superseded ancestor outranks the head (or the head is missing) in top-k."""
    stale = set(ancestor_ids)
    for mid in retrieved[:k]:
        if mid == head_id:
            return False
        if mid in stale:
            return True
    return False
