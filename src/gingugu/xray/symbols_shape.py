"""Shape checks for the Python walk's records (see ``symbols_walk`` for the records).

Split out of ``symbols_walk`` to keep it under the file limit; ``symbols_walk``
re-exports every name here, so existing imports keep working.
"""

from __future__ import annotations

from functools import lru_cache

from . import symbols_member as member

MODULE = "<module>"
_KINDS = {"function", "method", "class"}


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _str_at(rec: list, *idx: int) -> bool:
    return all(isinstance(rec[i], str) for i in idx)


def is_qual(name: object, module_ok: bool = False) -> bool:
    """A dotted identifier, as a walk writes a qualified name (or the module
    caller), in any language X-ray parses: Python and Go identifiers, plus the
    ``$`` TS/JS allows. Names are rendered into the agent's context, and a cache
    that could hold a newline could hold an instruction."""
    if type(name) is str:  # a cache repeats a name thousands of times: judge it once
        return _is_qual_str(name, module_ok)
    return _is_qual_raw(name, module_ok)


def _is_qual_raw(name: object, module_ok: bool) -> bool:
    if not isinstance(name, str):
        return False
    if module_ok and name == MODULE:
        return True
    return all(_is_ident(part) for part in name.split("."))


_is_qual_str = lru_cache(maxsize=1 << 18)(_is_qual_raw)


def _is_ident(part: str) -> bool:
    if part.isidentifier():
        return True
    # "$" is a letter in a JS name; "_" stands in so isidentifier judges the rest.
    return "$" in part and part.replace("$", "_").isidentifier()


def _is_def(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 4
        and _str_at(rec, 0, 1)
        and is_qual(rec[0])
        and rec[1] in _KINDS
        and _is_int(rec[2])
        and _is_int(rec[3])
    )


def _is_bind(rec: object) -> bool:
    if not isinstance(rec, list) or not rec or not isinstance(rec[0], str):
        return False
    if rec[0] == "i":
        return len(rec) == 3 and _str_at(rec, 1, 2)
    return rec[0] == "f" and len(rec) == 5 and _str_at(rec, 1, 3, 4) and _is_int(rec[2])


def _is_call(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 5
        and _str_at(rec, 0, 1, 2, 3)
        and is_qual(rec[0], module_ok=True)
        and rec[1] in ("n", "a", "s", "f", "t")
        and _is_int(rec[4])
        and (rec[1] not in ("f", "t") or member.is_member_call(rec))
    )


def _is_type(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 5
        and _str_at(rec, 0, 1, 2, 3, 4)
        and is_qual(rec[0], module_ok=True)
        and rec[2] in ("n", "a", "o")
    )


def _is_var(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 3
        and _str_at(rec, 0, 1, 2)
        and is_qual(rec[0], module_ok=True)
        and is_qual(rec[1])
        and "." not in rec[1]
        and is_qual(rec[2], module_ok=True)
    )
