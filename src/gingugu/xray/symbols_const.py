"""String constants across files, for route placeholders (``surface_const_py``).

A placeholder ``${py:NAME}`` in a file's route is the constant its own import of
``NAME`` binds: follow the from-import to the module it names and read that
module's top-level string constant (``consts`` in the walk record). A name the
module itself only re-imports is followed on, a few hops.
"""

from __future__ import annotations

from collections.abc import Callable

from .resolve import ModuleIndex, _from_base

MAX_HOPS = 3


class Consts:
    def __init__(self, raws: dict[str, dict], binds: dict[str, dict], idx: ModuleIndex) -> None:
        self._vals = {rel: dict(raw.get("consts", ())) for rel, raw in raws.items()}
        self._binds, self._idx = binds, idx

    def lookup(self, rel: str, name: str, hops: int = 0) -> str | None:
        found = self._vals.get(rel, {}).get(name)
        if found is not None or hops >= MAX_HOPS:
            return found
        bind = self._binds.get(rel, {}).get(name)
        if bind is None or bind[0] != "f":
            return None
        view = self._idx.view(rel)
        base = _from_base(bind[2], bind[3], rel, view)
        home = view.names.get(base) if base is not None else None
        return self.lookup(home, bind[4], hops + 1) if home and home != rel else None

    def of(self, rel: str) -> Callable[[str], str | None]:
        return lambda name: self.lookup(rel, name)
