"""Where a name a file imports really lives, and what an external import is called.

``origin`` follows ``from m import NAME`` through repo modules (a re-export too, at most
``MAX_REEXPORT`` deep) to the module that does not import it; ``dotted`` names an external
import binding (``from sqlmodel import Session`` -> ``sqlmodel.Session``).
"""

from __future__ import annotations

from .resolve import _from_base

MAX_REEXPORT = 4


def origin(linker, rel: str, name: str, depth: int = 0) -> tuple[str, str] | None:
    """``(path, name)`` of the module-level name ``name`` as seen from ``rel``."""
    bind = linker.h.binds.get(rel, {}).get(name)
    if bind is None:
        return (rel, name)
    if bind[0] != "f" or depth >= MAX_REEXPORT:
        return None
    idx = linker.idx.view(rel)
    base = _from_base(bind[2], bind[3], rel, idx)
    home = idx.names.get(base) if base is not None else None
    return origin(linker, home, bind[4], depth + 1) if home is not None else None


def dotted(bind: list, attr: str, whole: bool) -> str | None:
    """The dotted import path of the external class an import binding names: ``attr``
    is the ``x.attr`` part (``whole`` False) or nothing (the binding IS the class)."""
    if bind[0] == "i":
        base = bind[2]
    elif bind[2] == 0:
        base = f"{bind[3]}.{bind[4]}" if bind[3] else bind[4]
    else:
        return None
    return base if whole else f"{base}.{attr}"
