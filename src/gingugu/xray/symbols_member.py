"""The Python symbol walk's records about classes, fields and member calls.

Split out of ``symbols_walk`` (which owns the shape check and the walk itself):

- bases: ``[class_qual, form, x, y]`` - one per base of a class that names a class
  (form "n" ``x``, form "a" ``x.y``), the way a type record names one.
- field types: a ``[class_qual, field, form, x, y]`` type record for ``self.f = T(...)``
  and ``self.f: T = ...`` in a method (a class-body ``f: T`` is already one).
- member calls: ``[scope, "f", x, "f.m", line]`` for ``x.f.m()`` on a bare name, and
  ``[scope, "t", class_qual, "f.m", line]`` for ``self.f.m()``/``cls.f.m()`` in a method.
- consts: ``[name, value]`` - a module-level ``NAME = "route-safe literal"`` (see
  ``surface_const_py``).

Like the rest of the walk this reads one file's bytes alone.
"""

from __future__ import annotations

import ast
from collections.abc import Callable

from . import surface_route as sr

MAX_CONSTS = 256
Ref = tuple[str, str, str]


def type_ref(expr: ast.expr | None) -> Ref | None:
    """``(form, x, y)`` for an annotation naming a class, else None."""
    if isinstance(expr, ast.Name):
        return "n", expr.id, ""
    if isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
        return "a", expr.value.id, expr.attr
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        if expr.value.isidentifier():
            return "n", expr.value, ""
    if isinstance(expr, ast.Subscript):  # Annotated[T, ...] and Optional[T] are T; G[T] is G
        outer = (
            expr.value.id if isinstance(expr.value, ast.Name) else getattr(expr.value, "attr", "")
        )
        inner = expr.slice
        first = inner.elts[0] if isinstance(inner, ast.Tuple) and inner.elts else inner
        return type_ref(first) if outer in ("Annotated", "Optional") else type_ref(expr.value)
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.BitOr):  # T | None
        none = [
            s for s in (expr.left, expr.right) if isinstance(s, ast.Constant) and s.value is None
        ]
        other = expr.right if expr.left in none else expr.left
        return type_ref(other) if len(none) == 1 else None
    return None


def ctor(value: ast.expr | None) -> ast.expr | None:
    return value.func if isinstance(value, ast.Call) else None


def bases(node: ast.ClassDef, qual: str) -> list[list]:
    found = []
    for b in node.bases:
        ref = type_ref(b) if isinstance(b, (ast.Name, ast.Attribute)) else None
        if ref is not None:
            found.append([qual, *ref])
    return found


def _self_attr(target: ast.expr, cls: str | None) -> str | None:
    if cls is None or not isinstance(target, ast.Attribute):
        return None
    v = target.value
    return target.attr if isinstance(v, ast.Name) and v.id in ("self", "cls") else None


def field_types(node: ast.AST, cls: str | None) -> list[list]:
    """Type records for ``self.f = T(...)`` / ``self.f: T = ...`` inside a method."""
    found = []
    if isinstance(node, ast.Assign):
        pairs = [(t, type_ref(ctor(node.value))) for t in node.targets]
    elif isinstance(node, ast.AnnAssign):
        pairs = [(node.target, type_ref(node.annotation))]
    else:
        return found
    for target, ref in pairs:
        attr = _self_attr(target, cls)
        if attr is not None and ref is not None and cls is not None:
            found.append([cls, attr, *ref])
    return found


_PROPERTY = ("property", "cached_property")


def _is_property(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for d in node.decorator_list:
        name = d.id if isinstance(d, ast.Name) else getattr(d, "attr", "")
        if name in _PROPERTY:
            return True
    return False


def _returns(node: ast.AST) -> list[ast.Return]:
    """The ``return`` statements of a function body, not those of a nested def or class."""
    found, todo = [], list(ast.iter_child_nodes(node))
    while todo:
        n = todo.pop()
        if isinstance(n, ast.Return):
            found.append(n)
        elif not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(n))
    return found


def property_type(node: ast.FunctionDef | ast.AsyncFunctionDef, cls: str) -> list[list]:
    """The type record for a ``property``/``cached_property`` method ``f`` of class ``cls``:
    its return annotation, else its single returned constructor (``G[T](...)`` included).
    A returned bare name or call of a plain function types nothing beyond what a type does."""
    if not _is_property(node):
        return []
    ref = type_ref(node.returns)
    if ref is None:
        rets = _returns(node)
        ref = type_ref(ctor(rets[0].value)) if len(rets) == 1 else None
    return [[cls, node.name, *ref]] if ref is not None else []


def member_call(fn: ast.Attribute, scope: str, cls: str | None, line: int) -> list | None:
    """The call record for ``x.f.m()``; None when ``fn`` is not that shape."""
    inner = fn.value
    if not (isinstance(inner, ast.Attribute) and isinstance(inner.value, ast.Name)):
        return None
    base, tail = inner.value.id, f"{inner.attr}.{fn.attr}"
    if cls is not None and base in ("self", "cls"):
        return [scope, "t", cls, tail, line]
    return [scope, "f", base, tail, line]


def fstring(node: ast.expr, lookup: Callable[[str], str | None]) -> str | None:
    """The text of an f-string whose every ``{}`` is a plain name ``lookup`` knows
    (no conversion, no format spec); None for anything else."""
    if not isinstance(node, ast.JoinedStr):
        return None
    out: list[str] = []
    for part in node.values:
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            out.append(part.value)
        elif (
            isinstance(part, ast.FormattedValue)
            and isinstance(part.value, ast.Name)
            and part.conversion == -1
            and part.format_spec is None
        ):
            text = lookup(part.value.id)
            if text is None:
                return None
            out.append(text)
        else:
            return None
    return "".join(out)


def module_consts(tree: ast.Module) -> list[list]:
    """Module-level ``NAME = "literal"`` the route rules would accept, last one wins."""
    found: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            value = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names, value = [node.target.id], node.value
        else:
            continue
        text = value.value if isinstance(value, ast.Constant) else None
        if isinstance(value, ast.JoinedStr):
            text = fstring(value, found.get)
        if isinstance(text, str):
            for n in names:
                if sr.clean(text):
                    found[n] = text
                else:
                    found.pop(n, None)  # rebound to something unusable
        else:
            for n in names:
                found.pop(n, None)
    return [[n, v] for n, v in list(found.items())[:MAX_CONSTS]]


def _ident(v: object) -> bool:
    return isinstance(v, str) and len(v) <= 512 and v.isidentifier()


def is_bases(rec: object) -> bool:
    from .symbols_walk import is_qual

    return (
        isinstance(rec, list)
        and len(rec) == 4
        and isinstance(rec[0], str)
        and is_qual(rec[0])
        and rec[1] in ("n", "a")
        and _ident(rec[2])
        and ((rec[1] == "n" and rec[3] == "") or (rec[1] == "a" and _ident(rec[3])))
    )


def is_const(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 2
        and _ident(rec[0])
        and isinstance(rec[1], str)
        and sr.clean(rec[1]) == rec[1]
    )


def is_member_call(rec: list) -> bool:
    """The extra rule for forms "f" and "t": ``y`` is exactly ``field.method``, and
    ``x`` a bare name ("f") or a class qual ("t")."""
    from .symbols_walk import is_qual

    parts = rec[3].split(".")
    if len(parts) != 2 or not all(_ident(p) for p in parts):
        return False
    return _ident(rec[2]) if rec[1] == "f" else is_qual(rec[2])
