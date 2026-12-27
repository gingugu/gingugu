"""Shape checks for the symbol graph's cache form (``symbols_model.from_json``).

The cache is untrusted: every name in it is rendered into the agent's context, so each
record must be exactly what ``to_json`` writes - identifier chains, the brain's own path
rule, bounded numbers.
"""

from __future__ import annotations

from functools import lru_cache

from . import surface_catalog as cat
from . import surface_route as sr
from .symbols_walk import is_qual
from .validate import is_valid_path

KINDS = ("function", "method", "class")
MAX_LINE = 10_000_000  # a line number past any real file is a crafted one
MAX_NAME = 512  # likewise a qualified name: rendered, so bounded


def _count(v: object, low: int = 0) -> bool:
    if type(v) is int:  # what JSON yields: the fast path
        return low <= v <= MAX_LINE
    return isinstance(v, int) and not isinstance(v, bool) and low <= v <= MAX_LINE


def _qual(v: object, module_ok: bool = False) -> bool:
    return isinstance(v, str) and len(v) <= MAX_NAME and is_qual(v, module_ok=module_ok)


def _is_def(d: object) -> bool:
    return isinstance(d, list) and len(d) == 3 and d[0] in KINDS and _count(d[1]) and _count(d[2])


@lru_cache(maxsize=1 << 18)
def _site_str(path: str, qual: str, module_ok: bool) -> bool:
    return is_valid_path(path) and _qual(qual, module_ok)


def _site(path: object, qual: object, module_ok: bool = True) -> bool:
    """``path`` and ``qual`` as a node: a cache repeats each pair across its edges, so
    the str pairs are judged once (anything else takes the plain checks)."""
    if type(path) is str and type(qual) is str:
        return _site_str(path, qual, module_ok)
    return is_valid_path(path) and _qual(qual, module_ok)


def _is_edge(e: object) -> bool:
    if not (isinstance(e, list) and len(e) == 5):
        return False
    a, b, c, d, n = e
    if type(a) is type(b) is type(c) is type(d) is str:  # every edge of a real cache
        ok = _site_str(a, b, True) and _site_str(c, d, False)
    else:
        ok = _site(a, b) and _site(c, d, False)
    return ok and _count(n, 1)


def _is_param(p: list) -> bool:
    return is_valid_path(p[0]) and _qual(p[1]) and _qual(p[2]) and "." not in p[2]


def _is_flow(f: object) -> bool:
    return (
        isinstance(f, list)
        and len(f) == 8
        and _is_param(f[:3])
        and is_valid_path(f[3])
        and _qual(f[4], module_ok=True)
        and _count(f[5])
        and is_valid_path(f[6])
        and _qual(f[7])
    )


def _is_pcall(p: object) -> bool:
    return isinstance(p, list) and len(p) == 5 and _is_param(p[:3]) and _is_node(p[3:])


def _is_escape(e: object) -> bool:
    return (
        isinstance(e, list)
        and len(e) == 4
        and is_valid_path(e[0])
        and _qual(e[1])
        and is_valid_path(e[2])
        and _count(e[3])
    )


def _is_sqlc(r: object) -> bool:
    return (
        isinstance(r, list)
        and len(r) == 6
        and is_valid_path(r[0])
        and _count(r[1])
        and _count(r[2])
        and is_valid_path(r[3])
        and _qual(r[4], module_ok=True)
        and _count(r[5])
    )


def _is_capped(c: object) -> bool:
    return (
        isinstance(c, list)
        and len(c) == 4
        and is_valid_path(c[0])
        and _qual(c[1], module_ok=True)
        and isinstance(c[2], str)
        and _qual(c[2])
        and "." not in c[2]
        and _count(c[3], 1)
    )


def _is_sink(s: object) -> bool:
    return (
        isinstance(s, list)
        and len(s) == 4
        and is_valid_path(s[0])
        and _qual(s[1], module_ok=True)
        and cat.category(s[2]) is not None
        and _count(s[3])
    )


def _is_node(n: object) -> bool:
    return isinstance(n, list) and len(n) == 2 and _site(n[0], n[1])


def _is_direct(d: object) -> bool:
    return isinstance(d, list) and len(d) == 2 and cat.category(d[0]) is not None and _count(d[1])


def _is_entry(e: object) -> bool:
    if not (isinstance(e, list) and len(e) == 10 and isinstance(e[2], str)):
        return False
    path, label, kind, line, handler, nodes, direct, inline, method, route = e
    return (
        sr.is_method(method)
        and sr.is_route(route)
        and is_valid_path(path)
        and cat.is_label(label)
        and kind in cat.KINDS
        and _count(line)
        and _qual(handler, module_ok=True)
        and isinstance(inline, bool)
        and isinstance(nodes, list)
        and all(_is_node(n) for n in nodes)
        and isinstance(direct, list)
        and all(_is_direct(d) for d in direct)
    )


def _use_ok(data: dict) -> bool:
    checks = (
        ("refs", _is_edge),
        ("flows", _is_flow),
        ("pcalls", _is_pcall),
        ("escapes", _is_escape),
        ("sqlc", _is_sqlc),
        ("virtual", _is_edge),
        ("capped", _is_capped),
        ("mapped", _is_edge),
    )
    return all(isinstance(data[k], list) and all(map(f, data[k])) for k, f in checks)
