"""X7d: Python entries that are not a decorator or a registrar call.

- A route table: a function whose ``return`` is a dict literal with route-shaped
  string keys only (``"/hook/recall": handler``) - one ``http`` entry per key, label
  ``route_table``, handler the value (a name; for ``factory(...)`` the factory).
  A dict with any other key is just data, and gives nothing.
- ``http.server``: in a class with a base named ``*HTTPRequestHandler``, each
  ``do_<VERB>`` method is an ``http`` entry. Its routes are the route-shaped
  literals the method compares with ``==``/``!=`` or hands to ``.startswith``.
- A registrar handed the name a ``for`` loop binds (``for path, h in T.items():
  app.add_route(path, h)``) registers a table's rows, not a route: ``loop_skips``.
"""

from __future__ import annotations

import ast
import re

from . import surface_catalog as cat
from . import surface_class_py as klass
from . import surface_route as sr
from . import surface_route_py as route

MODULE = "<module>"
MAX_TABLE = 64  # route-table rows per return
MAX_NODES = 20_000  # nodes read per function body
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)
_VERB = re.compile(r"do_([A-Z]+)\Z")


def route_shaped(node: ast.expr | None) -> str | None:
    """A string literal that starts with ``/`` and survives ``surface_route.clean``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if node.value.startswith("/") and sr.clean(node.value) == node.value:
            return node.value
    return None


def _own_nodes(fn: ast.AST):
    """Nodes of ``fn``'s body, never those of a nested def, class or lambda."""
    todo = list(reversed(getattr(fn, "body", [])))
    seen = 0
    while todo and seen < MAX_NODES:
        node = todo.pop()
        seen += 1
        yield node
        if not isinstance(node, (*_DEFS, ast.ClassDef, ast.Lambda)):
            todo.extend(reversed(list(ast.iter_child_nodes(node))))


def _row(scope: str, key: ast.Constant, value: ast.expr) -> list:
    """One ``route_table`` entry. A call's handler is the function it calls; a
    value that is no name is an inline span of its own lines."""
    if isinstance(value, ast.Call):
        target = ("n", value.func.id, "") if isinstance(value.func, ast.Name) else None
    else:
        target = klass.handler(value, None)
    line = key.lineno
    if target is not None:
        form, x, y = target
        return [scope, "route_table", form, x, y, line, 0, 0, "", key.value, ""]
    end = value.end_lineno or value.lineno
    return [scope, "route_table", "i", "", "", line, value.lineno, end, "", key.value, ""]


def route_table(node: ast.AST, qual: str) -> list[list]:
    """The ``route_table`` entries of function ``qual`` (``node``), if it has any."""
    out: list[list] = []
    for n in _own_nodes(node):
        if not (isinstance(n, ast.Return) and isinstance(n.value, ast.Dict)):
            continue
        keys = n.value.keys
        if not keys or not all(route_shaped(k) for k in keys):
            continue
        for k, v in list(zip(keys, n.value.values, strict=True))[:MAX_TABLE]:
            if isinstance(k, ast.Constant):
                out.append(_row(qual, k, v))
    return out


def _is_handler_base(base: ast.expr) -> bool:
    name = base.id if isinstance(base, ast.Name) else getattr(base, "attr", "")
    return isinstance(name, str) and name.endswith("HTTPRequestHandler")


def _method_routes(fn: ast.AST) -> list[str]:
    found: list[str] = []
    for n in _own_nodes(fn):
        if isinstance(n, ast.Compare) and any(isinstance(o, (ast.Eq, ast.NotEq)) for o in n.ops):
            found += [r for r in map(route_shaped, [n.left, *n.comparators]) if r]
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            lit = route_shaped(n.args[0]) if n.args and n.func.attr == "startswith" else None
            if lit:
                found.append(lit + ("{rest}" if lit.endswith("/") else "/{rest}"))
    return [r for r in dict.fromkeys(found) if sr.clean(r)][: route.MAX_PATHS]


def http_server(node: ast.ClassDef, scope: str, qual: str) -> list[list]:
    """An entry per route of each ``do_<VERB>`` of a ``*HTTPRequestHandler`` class."""
    if not any(_is_handler_base(b) for b in node.bases):
        return []
    out = []
    for fn in node.body:
        m = _VERB.match(fn.name) if isinstance(fn, _DEFS) else None
        if m is None:
            continue
        for r in _method_routes(fn) or [""]:
            out.append([scope, fn.name, "d", f"{qual}.{fn.name}", "", fn.lineno, 0, 0, m[1], r, ""])
    return out


def loop_skips(tree: ast.Module, dotted) -> set[int]:
    """Ids of http registrar calls whose path is a name the innermost enclosing
    ``for`` loop binds."""
    skip: set[int] = set()
    todo: list[tuple[ast.AST, frozenset[str]]] = [(tree, frozenset())]
    while todo:
        node, bound = todo.pop()
        if isinstance(node, ast.Call) and bound and (label := dotted(node.func)):
            first = route._first(node, *route._PATH_KW)
            if isinstance(first, ast.Name) and first.id in bound:
                if cat.py_registrar(label) and cat.entry_kind("python", label) == "http":
                    skip.add(id(node))
        for name, child in ast.iter_fields(node):
            kids = child if isinstance(child, list) else [child]
            inner = bound
            if isinstance(node, (ast.For, ast.AsyncFor)) and name in ("body", "orelse"):
                inner = frozenset(n.id for n in ast.walk(node.target) if isinstance(n, ast.Name))
            todo.extend((k, inner) for k in kids if isinstance(k, ast.AST))
    return skip


def _is_main_test(test: ast.expr) -> bool:
    """``__name__ == "__main__"``, either way round."""
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1):
        return False
    sides = (test.left, test.comparators[0])
    if not isinstance(test.ops[0], ast.Eq):
        return False
    names = [s for s in sides if isinstance(s, ast.Name) and s.id == "__name__"]
    consts = [s for s in sides if isinstance(s, ast.Constant) and s.value == "__main__"]
    return len(names) == 1 and len(consts) == 1


def main_entries(tree: ast.Module) -> list[list]:
    """``if __name__ == "__main__":`` - a script's entry point."""
    found = []
    for node in tree.body:
        if isinstance(node, ast.If) and _is_main_test(node.test):
            end = node.end_lineno or node.lineno
            found.append(
                [MODULE, "__main__", "i", "", "", node.lineno, node.lineno, end, "", "", ""]
            )
    return found
