"""The shape check for ``go_symbols_walk`` records: the parse cache is untrusted.

Every name is rendered into the agent's context, so every qualified name must
pass ``symbols_walk.is_qual`` - a cache that could hold a newline could hold an
instruction. The record layouts are documented in ``go_symbols_walk``.
"""

from __future__ import annotations

from .. import symbols_refs
from ..surface_records import KEYS
from ..surface_records import valid as surface_valid
from ..symbols_walk import is_qual
from . import factory_records, go_promote, go_symbols_chain, go_symbols_iface

_KINDS = {"function", "method", "class"}
_FORMS = {"t", "c", "k", "?"}
MAX_PATH = 512


def _int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def ident(v: object, empty: bool = False) -> bool:
    """One identifier (no dots); ``empty`` also lets ``""`` through."""
    if v == "":
        return empty
    return is_qual(v) and "." not in v


def _path(v: object) -> bool:
    return isinstance(v, str) and 0 < len(v) <= MAX_PATH and v.isprintable()


def is_bind(r: object) -> bool:
    ok = isinstance(r, list) and len(r) == 2 and _path(r[1])
    return ok and (r[0] in ("", ".") or ident(r[0]))


def is_def(r: object) -> bool:
    return (
        isinstance(r, list)
        and len(r) == 4
        and is_qual(r[0])
        and isinstance(r[1], str)  # before ``in``: a list there is unhashable
        and r[1] in _KINDS
        and _int(r[2])
        and _int(r[3])
    )


def is_call(r: object) -> bool:
    if not (isinstance(r, list) and len(r) == 5) or r[1] not in ("n", "a"):
        return False
    return is_qual(r[0], module_ok=True) and ident(r[2]) and ident(r[3], r[1] == "n") and _int(r[4])


def is_type(r: object) -> bool:
    if not (isinstance(r, list) and len(r) == 5 and isinstance(r[2], str)) or r[2] not in _FORMS:
        return False
    if r[2] == "?":
        return is_qual(r[0], module_ok=True) and ident(r[1]) and r[3] == "" and r[4] == ""
    if r[2] == "k":  # a chain: y is "f.m" - the root function and the methods applied to it
        parts = r[4].split(".") if isinstance(r[4], str) else []
        return len(parts) >= 2 and all(map(ident, parts)) and _typed(r)
    return _typed(r) and ident(r[4])


def _typed(r: list) -> bool:
    return is_qual(r[0], module_ok=True) and ident(r[1]) and ident(r[3], True)


def is_result(r: object) -> bool:
    return (
        isinstance(r, list) and len(r) == 3 and is_qual(r[0]) and ident(r[1], True) and ident(r[2])
    )


def is_field(r: object) -> bool:
    return (
        isinstance(r, list)
        and len(r) == 4
        and ident(r[0])
        and ident(r[1])
        and ident(r[2], True)
        and ident(r[3])
    )


def is_chain(r: object) -> bool:
    if not (isinstance(r, list) and len(r) == 5 and r[1] == "f"):
        return False
    parts = r[3].split(".") if isinstance(r[3], str) else []
    ok = (
        is_qual(r[0], module_ok=True) and ident(r[2]) and len(parts) == 2 and all(map(ident, parts))
    )
    return ok and _int(r[4])


_OPTIONAL = {  # newer than the first cached walks: absent from an older record
    "ifaces": go_symbols_iface.is_iface,
    "arities": go_symbols_iface.is_arity,
    "embeds": go_promote.is_embed,
    "kcalls": go_symbols_chain.is_kcall,
    "ifres": is_field,
    "rets": go_symbols_chain.is_ret,
    "lits": go_symbols_chain.is_lit,
}
_CHECKS = {
    "fields": is_field,
    "chains": is_chain,
    "binds": is_bind,
    "defs": is_def,
    "calls": is_call,
    "types": is_type,
    "results": is_result,
    "refs": symbols_refs.is_ref,
    "params": symbols_refs.is_params,
}


def valid(raw: object) -> bool:
    """Whether ``raw`` is exactly the shape ``walk`` returns (the cache is untrusted)."""
    keys = {*_CHECKS, *KEYS, "factories", "pkg", "other"}
    if not isinstance(raw, dict) or not keys <= set(raw) <= keys | set(_OPTIONAL):
        return False
    if not _int(raw["other"]) or not (raw["pkg"] == "" or ident(raw["pkg"])):
        return False
    if not (surface_valid(raw, "go") and factory_records.valid(raw, "go")):
        return False
    checks = {**_CHECKS, **{k: f for k, f in _OPTIONAL.items() if k in raw}}
    if not all(isinstance(raw[k], list) and all(f(r) for r in raw[k]) for k, f in checks.items()):
        return False
    return symbols_refs.sites_in_range(raw)
