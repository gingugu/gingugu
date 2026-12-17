"""X7a: env reads and sets a regex cannot see, from one ``ast`` pass over a Python file.

Pure text in, ``(reads, sets)`` out, each ``(NAME, 1-based line)``; names and lines
only. Two indirections are followed, both inside the one file:

- a module-level ``NAME = "LITERAL"`` used as the key of ``environ.get(NAME)``,
  ``getenv(NAME)``, ``environ[NAME]`` (and the set forms), at the line of the key;
- a same-file wrapper: any ``def`` (methods too) whose body uses one of its own
  parameters as such a key. A bare ``wrapper("LITERAL")`` or ``self.wrapper(...)`` /
  ``cls.wrapper(...)`` call, the argument positional or by keyword, is then a read
  (or set) of LITERAL. A wrapper that passes its own parameter to another wrapper is
  a wrapper too. A call on any other object (``d.get("X")``) is never counted.

Source that does not parse adds nothing.
"""

from __future__ import annotations

import ast
import re
from typing import NamedTuple

Pairs = list[tuple[str, int]]

_NAME = re.compile(r"[A-Z][A-Z0-9_]{1,63}")  # same shape as env_scan.NAME
_READ_METHODS = frozenset({"get"})
_SET_METHODS = frozenset({"setdefault"})
_SELF = ("self", "cls")
MAX_WRAPPER_DEPTH = 8  # wrapper-of-wrapper hops followed
MAX_SAME_NAME = 8  # defs kept per function name


class _Def(NamedTuple):
    params: list[str]
    method: bool
    keys: dict[str, set[str]]  # parameter name -> {"reads", "sets"}


def _is_environ(node: ast.AST) -> bool:
    return (isinstance(node, ast.Name) and node.id == "environ") or (
        isinstance(node, ast.Attribute) and node.attr == "environ"
    )


def _is_name(node: ast.AST, ident: str) -> bool:
    return isinstance(node, ast.Name) and node.id == ident


def _access(node: ast.AST) -> tuple[str, ast.AST] | None:
    """(kind, key node) when ``node`` is an env read or set, else None."""
    if isinstance(node, ast.Subscript) and _is_environ(node.value):
        if isinstance(node.ctx, ast.Load):
            return "reads", node.slice
        if isinstance(node.ctx, ast.Store):
            return "sets", node.slice
        return None
    if not isinstance(node, ast.Call) or not node.args:
        return None
    f = node.func
    if isinstance(f, ast.Name):
        if f.id == "getenv":
            return "reads", node.args[0]
        return ("sets", node.args[0]) if f.id == "putenv" else None
    if not isinstance(f, ast.Attribute):
        return None
    if _is_environ(f.value):
        if f.attr in _READ_METHODS:
            return "reads", node.args[0]
        return ("sets", node.args[0]) if f.attr in _SET_METHODS else None
    if _is_name(f.value, "os") and f.attr in ("getenv", "putenv"):
        return ("reads" if f.attr == "getenv" else "sets"), node.args[0]
    if _is_name(f.value, "monkeypatch") and f.attr == "setenv":
        return "sets", node.args[0]
    return None


def _constants(tree: ast.Module) -> dict[str, str]:
    out: dict[str, str] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            target, value = stmt.targets[0], stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            target, value = stmt.target, stmt.value
        else:
            continue
        if (
            isinstance(target, ast.Name)
            and isinstance(value, ast.Constant)
            and isinstance(value.value, str)
            and _NAME.fullmatch(value.value)
        ):
            out[target.id] = value.value
    return out


def _defs(tree: ast.Module) -> dict[str, list[_Def]]:
    out: dict[str, list[_Def]] = {}

    def visit(node: ast.AST, in_class: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                a = child.args
                params = [p.arg for p in a.posonlyargs + a.args + a.kwonlyargs]
                method = in_class and bool(params) and params[0] in _SELF
                same = out.setdefault(child.name, [])
                # Deduped and capped: every call to a name visits each of its defs, so
                # thousands of same-named defs would multiply against the calls.
                if len(same) < MAX_SAME_NAME and all(d.params != params for d in same):
                    same.append(_Def(params, method, {}))
            visit(child, isinstance(child, ast.ClassDef))

    visit(tree, False)
    return out


def _call_key(call: ast.Call, d: _Def, via_attr: bool, param: str) -> ast.AST | None:
    """The argument of ``call`` bound to ``param`` of the wrapper ``d``."""
    for kw in call.keywords:
        if kw.arg == param:
            return kw.value
    if param not in d.params:
        return None
    index = d.params.index(param) - (1 if via_attr and d.method else 0)
    return call.args[index] if 0 <= index < len(call.args) else None


def _wrapper_call(call: ast.Call, defs: dict[str, list[_Def]]):
    """(defs, via_attr) when ``call`` is a bare or self./cls. call of a known def."""
    f = call.func
    if isinstance(f, ast.Name):
        return defs.get(f.id), False
    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in _SELF:
        return defs.get(f.attr), True
    return None, False


def _find_wrappers(tree: ast.Module, defs: dict[str, list[_Def]]) -> None:
    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for _ in range(MAX_WRAPPER_DEPTH):  # a crafted chain cannot make this quadratic
        changed = False
        for fn in funcs:
            mine = _own(defs, fn)
            for node in ast.walk(fn):
                found = _access(node)
                if found and isinstance(found[1], ast.Name) and found[1].id in mine.params:
                    changed |= _note(mine, found[1].id, found[0])
                if not isinstance(node, ast.Call):
                    continue
                targets, via = _wrapper_call(node, defs)
                for d in targets or ():
                    for param, kinds in list(d.keys.items()):
                        key = _call_key(node, d, via, param)
                        if isinstance(key, ast.Name) and key.id in mine.params:
                            for kind in kinds:
                                changed |= _note(mine, key.id, kind)
        if not changed:
            return


def _params(fn: ast.AST) -> list[str]:
    a = fn.args  # type: ignore[attr-defined]
    return [p.arg for p in a.posonlyargs + a.args + a.kwonlyargs]


def _own(defs: dict[str, list[_Def]], fn: ast.AST) -> _Def:
    params = _params(fn)
    for d in defs[fn.name]:  # type: ignore[attr-defined]
        if d.params == params:
            return d
    return defs[fn.name][0]  # type: ignore[attr-defined]


def _note(d: _Def, param: str, kind: str) -> bool:
    kinds = d.keys.setdefault(param, set())
    if kind in kinds:
        return False
    kinds.add(kind)
    return True


def _literal(node: ast.AST | None, consts: dict[str, str]) -> str | None:
    if isinstance(node, ast.Name):
        return consts.get(node.id)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value if _NAME.fullmatch(node.value) else None
    return None


def _walk(tree: ast.Module, consts: dict[str, str], defs: dict[str, list[_Def]]) -> dict:
    out: dict[str, Pairs] = {"reads": [], "sets": []}
    for node in ast.walk(tree):
        found = _access(node)
        if found:
            name = _literal(found[1], consts) if isinstance(found[1], ast.Name) else None
            if name:
                out[found[0]].append((name, found[1].lineno))
        if not isinstance(node, ast.Call):
            continue
        targets, via = _wrapper_call(node, defs)
        for d in targets or ():
            for param, kinds in d.keys.items():
                arg = _call_key(node, d, via, param)
                name = _literal(arg, consts)
                if name:
                    for kind in kinds:
                        out[kind].append((name, arg.lineno))  # type: ignore[union-attr]
    return out


def scan(text: str) -> tuple[Pairs, Pairs]:
    """The extra ``(reads, sets)`` an AST pass finds in Python ``text``."""
    try:
        tree = ast.parse(text)
        consts = _constants(tree)
        defs = _defs(tree)
        _find_wrappers(tree, defs)
        found = _walk(tree, consts, defs)
    except (SyntaxError, ValueError, RecursionError):
        return [], []
    return found["reads"], found["sets"]
