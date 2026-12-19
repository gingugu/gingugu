"""X7b: when a call is only the start of a served route (a base URL, not a call).

Pure helpers for ``route_join``. Three readings, each pinned by a false edge:

- ``is_prefix_of_fixed``: a call that is a strict prefix of a fixed served route
  (``/api/v1/`` beside ``/api/v1/flows``) is a base; it joins no catch-all.
- ``is_base``: for ``unserved``, a call matching a served route's leading names, a
  parameter on either side matching any name and a trailing glob matching the rest.
- ``declared_at``: a call at the exact ``path:line`` of a serve whose route ends with
  the call's route is that serve's own declaration.
"""

from __future__ import annotations

from collections import defaultdict

from .links import model
from .links.join_index import _seg_eq, _segs

MAX_SERVES = 5_000


def _full(s) -> list[str]:
    """A serve's route as segments; a partial one's known head then its tail."""
    return (_segs(s.head) if s.partial else []) + _segs(s.key)


def is_rest(s) -> bool:
    """Whether a serve ends in the rest segment: a catch-all."""
    return _segs(s.key)[-1] == model.REST


def _prefixes(serves) -> set[tuple[str, ...]]:
    """Every run of leading names a served route starts with (a partial route's
    known head only), up to its first parameter."""
    out: set[tuple[str, ...]] = set()
    for s in list(s for s in serves if s is not None)[:MAX_SERVES]:
        names = _segs(s.head) if s.partial else _segs(s.key)
        for i, name in enumerate(names):
            if name in (model.WILD, model.REST):
                break
            out.add(tuple(names[: i + 1]))
    return out


class BaseIndex:
    """Served routes by first name, split into segments once."""

    def __init__(self, serves) -> None:
        self.fixed: dict[str, list[list[str]]] = defaultdict(list)  # complete, no catch-all
        self.lead: dict[str, list[list[str]]] = defaultdict(list)  # leading names of any route
        self.at: dict[tuple[str, int], list[list[str]]] = defaultdict(list)
        self.in_file: dict[str, list[list[str]]] = defaultdict(list)
        for s in list(x for x in serves if x is not None)[:MAX_SERVES]:
            segs = _full(s)
            self.at[(s.path, s.line)].append(segs)
            self.in_file[s.path].append(segs)
            lead = _segs(s.head) if s.partial else _segs(s.key)
            if lead and lead[-1] == model.REST:
                lead = lead[:-1]
            if lead:
                self.lead[lead[0]].append(lead)
            if not s.partial and not is_rest(s):
                self.fixed[segs[0]].append(segs)

    def is_prefix_of_fixed(self, segs: list[str]) -> bool:
        """A strict prefix of a complete fixed route, matched as a join reads it."""
        if not segs:
            return False
        if segs[0] == model.WILD:
            pool = [r for rs in self.fixed.values() for r in rs]
        else:
            pool = self.fixed.get(segs[0], []) + self.fixed.get(model.WILD, [])
        return any(len(r) > len(segs) and _seg_eq(segs, r[: len(segs)]) for r in pool)

    def is_base(self, segs: list[str]) -> bool:
        """Matches the leading names of some served route, an unknown or parameter
        segment matching any name; a trailing glob matches the rest."""
        call = segs[:-1] if segs and segs[-1] == model.REST else list(segs)
        if not call:
            return False
        if call[0] == model.WILD:
            pool = [r for rs in self.lead.values() for r in rs]
        else:
            pool = self.lead.get(call[0], []) + self.lead.get(model.WILD, [])
        return any(
            len(call) <= len(r)
            and all(
                c == model.WILD or p == model.WILD or c == p for c, p in zip(call, r, strict=False)
            )
            for r in pool
        )

    def declared_at(self, path: str, line: int, segs: list[str]) -> bool:
        """A serve at this ``path:line`` whose route ends with the call's names."""
        n = len(segs)
        return bool(n) and any(r[-n:] == segs for r in self.at.get((path, line), []))

    def declared_in(self, path: str, segs: list[str]) -> bool:
        """A serve in this file whose route ends with the call's names: its own mention."""
        n = len(segs)
        return bool(n) and any(r[-n:] == segs for r in self.in_file.get(path, []))

    def no_catch_all(self, host: str, path: str, cands, segs: list[str]) -> bool:
        """Whether a catch-all is no reading of this call: its base is only known at
        runtime, it matches a fixed route in its own file (its own mention), or it is
        just the start of a fixed route (a base URL). ``cands`` are the matching routes."""
        if host in (model.RUNTIME_BASE, model.EXAMPLE_BASE):
            return True
        if any(k.serve.path == path and not is_rest(k.serve) for k in cands):
            return True
        return self.is_prefix_of_fixed(segs)
