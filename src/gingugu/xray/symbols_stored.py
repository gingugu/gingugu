"""Python parameters that are called through ``self``, and lambda defaults.

Two records the walk keeps beside ``refs`` (see ``symbols_walk``), linked here:

- ``stores``: ``[class, attr, param]`` for ``self.attr = param`` in ``class.__init__``.
  A call ``self.attr(...)`` in another method M of the class is then a call of that
  parameter, so M becomes one of its ``pcalls`` callers. ``surface_flow`` reads such a
  caller by the union of every site that bound the value (M's own caller never bound it).
- a def named ``<fn>.__default_<param>``: a lambda that is the default of ``param``. It is
  a value bound to the parameter, like an argument passed at a call site, so its calls are
  its own and no scope that merely declares the def runs them. Its flow row has line 0 and
  the owner as site: ``is_default`` tells it from a real call site.
"""

from __future__ import annotations

from .symbols_model import Symbols

PREFIX = "__default_"


def is_default(row: tuple, owner: str) -> bool:
    """A flow row of a parameter's own default value (not a call site)."""
    return row[2] == 0 and row[1] == owner


def is_default_def(qual: str) -> bool:
    """Whether ``qual`` is the synthetic def of a lambda default (``<fn>.__default_<param>``)."""
    return qual.rpartition(".")[2].startswith(PREFIX)


def link(rel: str, raw: dict, params: dict, out: Symbols) -> None:
    for qual, _kind, _line, _end in raw["defs"]:
        owner, _, last = qual.rpartition(".")
        if (
            owner
            and last.startswith(PREFIX)
            and last[len(PREFIX) :] in params.get((rel, owner), ())
        ):
            rows = out.flows.setdefault((rel, owner, last[len(PREFIX) :]), [])
            row = (rel, owner, 0, rel, qual)
            if row not in rows:
                rows.append(row)
    stored: dict[tuple[str, str], list[str]] = {}
    for cls, attr, param in raw.get("stores", ()):
        stored.setdefault((cls, attr), []).append(param)
    if not stored:
        return
    for scope, form, cls, attr, _line in raw["calls"]:
        if form != "s" or (cls, attr) not in stored:
            continue
        init = f"{cls}.__init__"
        if scope == init or scope.startswith(init + "."):
            continue
        for param in stored[(cls, attr)]:
            hit = out.pcalls.setdefault((rel, init, param), [])
            if (rel, scope) not in hit:
                hit.append((rel, scope))


def union_call(caller: str, owner: str) -> bool:
    """Whether ``caller`` calls a parameter of ``owner`` through ``self``: a method (or a
    def in one) of the class whose ``__init__`` is ``owner``, other than ``__init__``."""
    cls, _, name = owner.rpartition(".")
    return (
        name == "__init__"
        and caller.startswith(cls + ".")
        and caller != owner
        and not caller.startswith(owner + ".")
    )
