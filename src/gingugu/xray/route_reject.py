"""X7b: a reject handler serves nothing.

A catch-all route whose handler body (docstring aside) is one statement that refuses
with HTTP 404 - ``raise HTTPException(404)``, ``raise HTTPException(status_code=404)``,
``raise NotFound()``, ``abort(404)`` - exists to turn unknown paths away. It answers no
call, so it joins none. Read structurally from the handler's AST, never by name.
"""

from __future__ import annotations

import ast
from pathlib import Path

MAX_BYTES = 2_000_000
_NOT_FOUND = frozenset({"NotFound", "Http404", "HTTPNotFound"})


def _name(node: ast.expr) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _is_404(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Constant)
        and node.value == 404
        or _name(node)
        in (
            "HTTP_404_NOT_FOUND",
            "NOT_FOUND",
        )
    )


def _refuses(call: ast.expr) -> bool:
    """A call that raises or aborts with a 404: the status as first positional
    argument or as ``status_code``/``code``/``status``."""
    if not isinstance(call, ast.Call):
        return False
    name = _name(call.func)
    if name in _NOT_FOUND:
        return True
    if name not in ("HTTPException", "abort", "ProblemException"):
        return False
    if call.args and _is_404(call.args[0]):
        return True
    return any(
        k.arg in ("status_code", "code", "status") and _is_404(k.value) for k in call.keywords
    )


def only_rejects(fn: ast.AST) -> bool:
    """Whether a function's body, docstring aside, is one refusal with a 404."""
    body = list(getattr(fn, "body", []))
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]  # the docstring
    if len(body) != 1:
        return False
    st = body[0]
    if isinstance(st, ast.Raise):
        return st.exc is not None and _refuses(st.exc)
    return isinstance(st, ast.Expr) and _refuses(st.value)


def _find(tree: ast.AST, qual: str) -> ast.AST | None:
    node = tree
    for part in qual.split("."):
        node = next(
            (
                n
                for n in getattr(node, "body", [])
                if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
                and n.name == part
            ),
            None,
        )
        if node is None:
            return None
    return node


def handler_rejects(root: Path, rel: str, qual: str, cache: dict) -> bool:
    """Whether the Python handler ``qual`` in ``rel`` only refuses with a 404.
    ``cache`` holds each parsed file for one pass."""
    if not rel.endswith(".py") or not qual:
        return False
    if rel not in cache:
        try:
            path = root / rel
            # a symlink may point out of the checkout: never followed (as unused_refs)
            ok = not path.is_symlink() and path.is_file() and path.stat().st_size <= MAX_BYTES
            cache[rel] = ast.parse(path.read_text(errors="replace")) if ok else None
        except (OSError, SyntaxError, ValueError, RecursionError):
            cache[rel] = None
    tree = cache[rel]
    fn = _find(tree, qual) if tree is not None else None
    return fn is not None and not isinstance(fn, ast.ClassDef) and only_rejects(fn)
