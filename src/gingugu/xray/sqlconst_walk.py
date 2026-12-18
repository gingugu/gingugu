"""X7d: SQL kept in a module constant - the walk half (see ``symbols_sqlc`` for the linker).

``tripwire.py`` keeps ``_LOAD_SQL = \"\"\"SELECT ...\"\"\"`` at module level and runs it from
``load_tripwires``. The table map ties a table use to the definition enclosing its LINE,
which for a constant is ``<module>``; so the walk also records:

- ``sqlk``: ``[name, start, end]`` - a module-level ``NAME = <strings, + and names>`` whose
  text reads like SQL (a keyword), with the lines it spans;
- ``sqlu``: ``[scope, form, x, y, line]`` - where a name that may be such a constant is used:
  form "n" ``x`` (a name of this file's ``sqlk``, or an imported UPPER_CASE name) or "a"
  ``x.y`` (``y`` UPPER_CASE on an imported name). One per (scope, name); the first line.

The linker keeps only the ones that resolve to a recorded constant.
"""

from __future__ import annotations

import ast
import re

MAX_CONSTS = 200
MAX_USES = 2_000
_SQL = re.compile(
    r"\b(select|insert|update|delete|create|drop|alter|pragma|where|from|join)\b", re.I
)
_MAX_NODES = 400


def _int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 10_000_000


def _ident(v: object) -> bool:
    return isinstance(v, str) and len(v) <= 512 and v.isidentifier()


def _text(value: ast.expr) -> str | None:
    """The string text of ``value`` when it is only strings, ``+`` and names; else None."""
    parts: list[str] = []
    todo: list[ast.expr] = [value]
    seen = 0
    while todo and seen < _MAX_NODES:
        n = todo.pop()
        seen += 1
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            parts.append(n.value)
        elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            todo.extend((n.right, n.left))
        elif not isinstance(n, (ast.Name, ast.Attribute)):
            return None
    return " ".join(parts)


class SqlConsts:
    def __init__(self, tree: ast.Module) -> None:
        self.records: list[list] = []
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target, value = node.targets[0], node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                target, value = node.target, node.value
            else:
                continue
            text = _text(value) if isinstance(target, ast.Name) else None
            if text and _SQL.search(text) and len(self.records) < MAX_CONSTS:
                self.records.append([target.id, node.lineno, node.end_lineno or node.lineno])
        self.names = {r[0] for r in self.records}
        self.imported: set[str] = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                self.imported.update(a.asname or a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                self.imported.update(a.asname or a.name for a in n.names if a.name != "*")
        self.uses: dict[tuple, list] = {}

    def use(self, node: ast.expr, scope: str) -> None:
        """Note ``node`` (a Name or Attribute in Load context) if it may name a constant."""
        if isinstance(node, ast.Name):
            n = node.id
            if n in self.names or (n in self.imported and n.isupper()):
                key = (scope, "n", n, "")
            else:
                return
        elif isinstance(node.value, ast.Name):
            base = node.value.id
            if base in self.imported and node.attr.isupper():
                key = (scope, "a", base, node.attr)
            else:
                return
        else:
            return
        if key not in self.uses and len(self.uses) < MAX_USES:
            self.uses[key] = [*key, node.lineno]

    @property
    def used(self) -> list[list]:
        return list(self.uses.values())


def is_k(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 3
        and _ident(rec[0])
        and _int(rec[1])
        and _int(rec[2])
        and rec[1] <= rec[2]
    )


def is_u(rec: object) -> bool:
    from .symbols_walk import is_qual  # symbols_walk imports this module

    if not (isinstance(rec, list) and len(rec) == 5):
        return False
    scope, form, x, y, line = rec
    if not (isinstance(scope, str) and is_qual(scope, module_ok=True) and _int(line)):
        return False
    return (form == "n" and _ident(x) and y == "") or (form == "a" and _ident(x) and _ident(y))
