"""X7d: route paths that are a named constant, not a literal at the call.

``app.add_route(HEALTH, h)`` with ``HEALTH = "/healthz"`` in the same file is that
literal. A name imported from another module (``from .paths import DERIVE_PATH``,
at module or function level) cannot be read from one file's bytes, so the walk
records the placeholder ``${py:NAME}`` in the route and the linker swaps in the
constant of the module the import binds (``surface_link.Collector.close``). A
``CONST + "lit"`` / ``"lit" + CONST`` path joins both sides; anything else is
not a literal. A placeholder the linker cannot resolve makes the route ``""``:
it never reaches an ``Entry``.

The placeholder is a cache-visible shape, so ``valid_route`` accepts it only in
Python records and only as ``${py:<identifier>}``; a literal that spells one in
the source is not a route (``text`` refuses it).
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable

from . import surface_route as sr
from .symbols_member import fstring, module_consts

_OPEN = "${py:"
_HOLE = re.compile(r"\$\{py:([^\W\d]\w*)\}")
_DEPTH = 8  # how many ``+`` deep a path is followed


class Names:
    """The constants and imported names a file's routes may be made of."""

    def __init__(self, tree: ast.Module) -> None:
        self.records = module_consts(tree)
        self.consts = dict(self.records)
        self.imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                self.imported.update(a.asname or a.name for a in node.names if a.name != "*")
        self.imported -= set(self.consts)

    def text(self, expr: ast.expr | None, depth: int = 0) -> str | None:
        """The route text ``expr`` spells (placeholders included), else None."""
        if depth > _DEPTH:
            return None
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            return None if _OPEN in expr.value else expr.value
        if isinstance(expr, ast.Name):
            if expr.id in self.consts:
                return self.consts[expr.id]
            return f"{_OPEN}{expr.id}}}" if expr.id in self.imported else None
        if isinstance(expr, ast.JoinedStr):
            text = fstring(expr, lambda n: self.text(ast.Name(id=n), depth + 1))
            return None if text is None or _OPEN in text and not _HOLE.search(text) else text
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
            left, right = self.text(expr.left, depth + 1), self.text(expr.right, depth + 1)
            if left is not None and right is not None:
                return left + right
        return None


def valid_route(route: str, lang: str) -> bool:
    """A cached route: ``surface_route.is_route`` plus the placeholder rule."""
    if not sr.is_route(route):
        return False
    if _OPEN not in route:
        return True
    return lang == "python" and route.count(_OPEN) == len(_HOLE.findall(route))


def substitute(route: str, lookup: Callable[[str], str | None]) -> str:
    """``route`` with every placeholder replaced by its constant; ``""`` when one
    cannot be, or the result is no route."""
    if _OPEN not in route:
        return route
    missing = False

    def swap(m: re.Match) -> str:
        nonlocal missing
        found = lookup(m.group(1))
        missing = missing or found is None
        if found and m.start() and m.string[m.start() - 1] == "/":
            found = found.lstrip("/")  # `join` put the slash; the constant brings its own
        return found or ""

    out = _HOLE.sub(swap, route)
    return "" if missing or _OPEN in out else sr.clean(out)
