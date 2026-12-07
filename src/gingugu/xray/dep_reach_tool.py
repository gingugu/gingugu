"""X8c: ``code_xray deps`` with ``symbol`` - assembles the compromise-reach answer.

The wiring between ``dep_tool`` (rows, lock index) and the pure parts
(``dep_reach``, ``dep_reach_hand``, ``dep_reach_render``).
"""

from __future__ import annotations

from pathlib import Path

from . import dep_reach, dep_reach_hand, hook_common
from .brief import _safe
from .dep_locks import Index
from .dep_reach_render import render


def symbols_of(repo: Path, session_id: str | None):
    from ..config import load_config

    state = load_config().db_path.parent / "hook-sessions"
    return state, hook_common.symbols(repo, state, session_id)


def answer(
    repo: Path, symbol: str, rows: list[dict], idx: Index, is_source, session_id: str | None
) -> dict:
    """What ``symbol`` (a package, optionally ``python:``/``npm:``/``go:`` prefixed) reaches."""
    eco, name = dep_reach.parse(symbol)
    eco, name, found = dep_reach.resolve(eco, name, rows, idx)
    carriers = dep_reach.carriers(eco, name, rows, idx) if found else []
    files = sorted({f for r, _ in carriers for f in r["_files"]})
    source = [f for f in files if is_source(f)]
    tests = [f for f in files if not is_source(f)]
    empty = {"sinks": [], "env": [], "tables": []}
    exposed, hand = [], empty
    if source:
        state, sym = symbols_of(repo, session_id)
        exposed = dep_reach.exposed(sym, set(source))
        hand = dep_reach_hand.in_hand(repo, state, sym, set(source))
    cap = dep_reach.MAX_LIST
    data = {
        "package": {"ecosystem": eco, "name": _safe(name)},
        "found": found,
        "carriers": [
            {"name": r["name"], "depth": d, "declared_in": r["declared_in"]}
            for r, d in carriers[:cap]
        ],
        "importers": [_safe(f) for f in source[:cap]],
        "test_importers": [_safe(f) for f in tests[:cap]],
        "exposed": exposed[:cap],
        "in_hand": {k: v[:cap] for k, v in hand.items()},
        "totals": {
            "carriers": len(carriers),
            "importers": len(source),
            "test_importers": len(tests),
            "exposed": len(exposed),
            "sinks": len(hand["sinks"]),
            "env": len(hand["env"]),
            "tables": len(hand["tables"]),
        },
    }
    return {
        "ok": True,
        **data,
        "text": render(data, repo.name),
        "caveat": dep_reach.CAVEAT,
    }
