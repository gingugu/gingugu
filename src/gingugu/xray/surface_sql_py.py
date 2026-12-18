"""X7d: is a string handed to a query method built from a part not known safe?

Split from ``surface_walk_py``. A built string is an f-string, a ``+`` chain, a ``%`` or
``.format`` on a string literal OR on a module constant (``_SQL.format(...)``: an
UPPER_CASE name, or a name every module-level assignment of which is a string). A
part is safe when it is a literal, an int, ``len(...)``, an UPPER_CASE or
module-level string constant, anything holding a ``"?"`` literal (a placeholder list),
a conditional whose branches are safe, or a local whose every assignment in the scope
is safe (followed two levels deep).
"""

from __future__ import annotations

import ast

_DEPTH = 2  # how many names deep a local's assignments are followed
Assigns = dict[str, list[ast.expr | None]]


def is_str(expr: ast.expr) -> bool:
    return isinstance(expr, ast.Constant) and isinstance(expr.value, str)


def _str_like(expr: ast.expr, strs: frozenset[str]) -> bool:
    """A literal, or a name that is a string constant: UPPER_CASE, or all module-level
    assignments of it strings (``m.NAME`` counts when ``NAME`` is UPPER_CASE)."""
    if isinstance(expr, ast.Name):
        return expr.id.isupper() or expr.id in strs
    if isinstance(expr, ast.Attribute):
        return isinstance(expr.value, ast.Name) and expr.attr.isupper()
    return is_str(expr)


def built_parts(expr: ast.expr, strs: frozenset[str] = frozenset()) -> list[ast.expr] | None:
    """The interpolated parts of a string built at runtime; None: not built."""
    if isinstance(expr, ast.JoinedStr):
        parts = [v.value for v in expr.values if isinstance(v, ast.FormattedValue)]
        return parts or None
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        leaves: list[ast.expr] = []
        todo: list[ast.expr] = [expr]
        while todo:
            n = todo.pop()
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
                todo.extend((n.right, n.left))
            else:
                leaves.append(n)
        return leaves
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Mod):
        if isinstance(expr.left, ast.Constant) and not is_str(expr.left):
            return None
        right = expr.right
        if isinstance(right, ast.Tuple):
            return [expr.left, *right.elts]
        if isinstance(right, ast.Dict):
            return [expr.left, *(v for v in right.values if v is not None)]
        return [expr.left, right]
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute):
        if expr.func.attr == "format" and _str_like(expr.func.value, strs):
            args = [a.value if isinstance(a, ast.Starred) else a for a in expr.args]
            return [*args, *(k.value for k in expr.keywords)]
    return None


def _has_placeholder(expr: ast.expr) -> bool:
    return any(is_str(n) and "?" in n.value for n in ast.walk(expr))  # type: ignore[attr-defined]


def _safe(expr: ast.expr, assigns: Assigns, strs: frozenset[str], depth: int) -> bool:
    parts = built_parts(expr, strs)
    if parts is not None:
        return all(_safe(p, assigns, strs, depth) for p in parts)
    if isinstance(expr, ast.Constant):
        return True
    if isinstance(expr, ast.Name) and (expr.id.isupper() or expr.id in strs):
        return True
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id == "len":
        return True
    if isinstance(expr, ast.Attribute) and expr.attr.isupper():
        return True
    if _has_placeholder(expr):
        return True
    if isinstance(expr, ast.IfExp):
        return _safe(expr.body, assigns, strs, depth) and _safe(expr.orelse, assigns, strs, depth)
    if isinstance(expr, ast.Name) and depth < _DEPTH:
        values = assigns.get(expr.id)
        return bool(values) and all(
            v is not None and _safe(v, assigns, strs, depth + 1) for v in values
        )
    return False


def unsafe_built(expr: ast.expr, assigns: Assigns, strs: frozenset[str]) -> bool:
    parts = built_parts(expr, strs)
    return parts is not None and not all(_safe(p, assigns, strs, 0) for p in parts)
