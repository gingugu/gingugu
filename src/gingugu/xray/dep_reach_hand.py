"""X8c: what already sits inside the files that import a package.

Sinks (the call graph's, plus the X7c table uses as ``db:`` sinks), env-var reads
and table uses whose line is in one of the given files. Names, paths and lines
only; each switch (``MEMORY_XRAY_ENV``, ``MEMORY_XRAY_TABLES``) empties its part.
"""

from __future__ import annotations

from pathlib import Path

from . import env_map, surface, table_map
from .brief import _safe
from .symbols import Symbols, label


def _refs(refs: dict, files: set[str], key: str) -> list[dict]:
    rows = [(p, ln, n) for n, locs in refs.items() for p, ln in locs if p in files]
    return [{key: n, "path": _safe(p), "line": ln} for p, ln, n in sorted(rows)]


def in_hand(repo: Path, state: Path, sym: Symbols, files: set[str]) -> dict:
    """{"sinks", "env", "tables"} inside ``files``, each sorted by path then line."""
    uses = table_map.read(repo, state).uses if table_map.enabled() else {}
    extra = surface.db_sinks(sym, uses) if uses else []
    sinks = []
    for path, caller, name, line in [*sym.sinks, *extra]:
        kind = surface.category(name)
        if path in files and kind is not None:
            sinks.append((path, line, name, kind, caller))
    reads = env_map.read(repo, state).reads if env_map.enabled() else {}
    return {
        "sinks": [
            {
                "sink": n,
                "category": k,
                "path": _safe(p),
                "symbol": label(q),
                "line": ln,
            }
            for p, ln, n, k, q in sorted(set(sinks))
        ],
        "env": _refs(reads, files, "name"),
        "tables": _refs(uses, files, "table"),
    }
