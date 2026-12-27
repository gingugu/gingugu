"""The involuntary-recall pipeline, shared by the local hook and the brain.

``gingugu hook prompt`` runs it in-process against the local store; a remote
brain runs it for a client's hook (``serve_hooks``). Sharing one function is the
point: the same prompt must pick the same memories wherever the brain lives.

It picks through production ``search()``, so every retrieval change reaches the
hook. The cosine sweep and gate it replaced (``recall_sweep`` + ``select``) stay
for the bench; ``bench/v2/hook_sweep.py`` holds the head-to-head.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .recall_gate import Candidate, GateConfig

# search() reads its candidate pool this deep; the hook takes the first hit
# it may inject, so the depth only has to outlast a run of ineligible ones.
SEARCH_DEPTH = 10
# The decay the score bar was calibrated under. Fixed, not configured, on
# purpose: the bar is a number on one formula, and MEMORY_WEIGHTS or
# MEMORY_DECAY_LAMBDA would move every score under it.
DECAY_LAMBDA = 0.01


def _namespace_ids(conn: sqlite3.Connection, names: list[str]) -> dict[str, str]:
    marks = ",".join("?" * len(names))
    rows = conn.execute(f"SELECT id, name FROM namespaces WHERE name IN ({marks})", names)
    return {r["id"]: r["name"] for r in rows}


def _top(conn, provider, cleaned: str, namespaces: list[str], cfg, suppressed) -> list[Candidate]:
    from . import search as search_mod
    from .config import _DEFAULT_WEIGHTS
    from .recall_sweep import SUMMARY_CHARS

    names = _namespace_ids(conn, namespaces)
    if not names:
        return []
    ids = list(names)
    found = search_mod.search(
        conn,
        query=cleaned,
        namespace_id=ids[0] if len(ids) == 1 else ids,
        limit=SEARCH_DEPTH,
        weights=dict(_DEFAULT_WEIGHTS),
        decay_lambda=DECAY_LAMBDA,
        embedder=provider,
    )
    for mem in found:
        mtype = getattr(mem.type, "value", mem.type)
        if mem.pinned or mtype not in cfg.types or mem.id in suppressed:
            continue  # pins load at session start; the rest is not injectable
        # Only the top eligible hit is judged: that is the measured policy,
        # and a lower rank cannot outscore it.
        if (mem.score or 0.0) < cfg.score_bar:
            return []
        summary = " ".join((mem.content or "").split())[:SUMMARY_CHARS]
        return [Candidate(mem.id, mem.title, summary, names[mem.namespace_id], mtype, mem.score)]
    return []


def pick(
    db_path: Path,
    provider,
    cleaned: str,
    namespaces: list[str],
    cfg: GateConfig,
    suppressed: set[str],
    session_id: str,
) -> list[Candidate]:
    """search() the prompt, keep its top injectable hit if it clears the bar, log.

    ``cleaned`` is the affect-stripped prompt. Returns ``[]`` when the encoder
    is off. The log row is written whether or not anything was picked: a
    prompt that matched nothing is exactly what tuning needs.
    """
    from .prompt_hook import log_prompt
    from .recall_sweep import connect_readonly

    if not getattr(provider, "enabled", True) or not namespaces:
        return []
    conn = connect_readonly(db_path)
    conn.row_factory = sqlite3.Row
    try:
        picked = _top(conn, provider, cleaned, namespaces, cfg, suppressed)
    finally:
        conn.close()
    log_prompt(db_path, session_id, cleaned, [c.id for c in picked], namespaces)
    return picked
