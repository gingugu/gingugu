"""``unused`` for TypeScript: a public method in a closed, private app is dead.

A public method nothing calls reads "maybe external": a library or another package may
call it. That cannot hold when (1) the nearest ``package.json`` says ``"private": true``
(no other package imports the code) and (2) every ``extends`` / ``implements`` name of its
class is a class or interface defined in the repo (no library base calls back). The class
heritage is re-parsed with the linker's own walk, only for files holding such a method,
because the linker's ``bases`` / ``impls`` are not kept in the symbol cache.
"""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath

from . import dep_usage
from .lang import ts_symbols_walk
from .lang.ts_parse import parse_tree

_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
Lines = dict[str, list[str]]


def is_private_app(repo: Path, rel: str, cache: dict[str, bool]) -> bool:
    """Whether the nearest ``package.json`` above ``rel`` has ``"private": true``."""
    folder = PurePosixPath(rel).parent
    chain = []
    while True:
        key = str(folder)
        if key in cache:
            found = cache[key]
            break
        chain.append(key)
        pkg = (folder / "package.json").as_posix() if key != "." else "package.json"
        text = dep_usage._read(repo, pkg)
        if text:
            try:
                data = json.loads(text)
            except ValueError:
                data = None
            found = isinstance(data, dict) and data.get("private") is True
            break
        if key == ".":
            found = False
            break
        folder = folder.parent
    for key in chain:
        cache[key] = found
    return found


def _heritage(repo: Path, path: str, cache: dict) -> dict | None:
    """Class qual -> the short names it extends or implements, parsed once per file;
    None when the file does not parse."""
    if path not in cache:
        text = dep_usage._read(repo, path)
        try:
            raw = ts_symbols_walk.walk(parse_tree(path, text.encode("utf-8")))
        except Exception:  # an unparseable file proves nothing: never call it closed
            cache[path] = None
            return None
        out: dict[str, set[str]] = {}
        for qual, _form, x, y in [*raw["bases"], *raw["impls"]]:
            out.setdefault(qual, set()).add(y or x)
        cache[path] = out
    return cache[path]


def repo_types(sym) -> set[str]:
    """Short names of every class and interface defined in the repo."""
    return {
        q.rsplit(".", 1)[-1]
        for defs in sym.defs.values()
        for q, d in defs.items()
        if d[0] == "class"
    }


def closed_app_method(repo: Path, row: dict, ours: set[str], pkgs: dict, heritage: dict) -> bool:
    """A TS method of a class whose bases all live in the repo, in a private package."""
    cls = row["symbol"].rpartition(".")[0]
    if not cls or not is_private_app(repo, row["path"], pkgs):
        return False
    found = _heritage(repo, row["path"], heritage)
    if found is None:
        return False
    return all(n in ours for n in found.get(cls, set()))


def _decorated_lines(repo: Path, path: str, cache: dict) -> frozenset[int]:
    """Start lines (as the symbol walk records them) of the methods in ``path`` that carry
    a decorator, re-parsed once per file; empty when the file does not parse. The grammar
    puts a class member's decorator either inside the method node or as its sibling."""
    if path not in cache:
        out: set[int] = set()
        try:
            tree = parse_tree(path, dep_usage._read(repo, path).encode("utf-8"))
            stack = [tree.root_node]
            while stack:
                node = stack.pop()
                pending = False
                for kid in node.children:
                    if kid.type == "decorator":
                        pending = True
                    elif kid.type == "method_definition":
                        if pending or any(k.type == "decorator" for k in kid.children):
                            out.add(kid.start_point[0] + 1)
                        pending = False
                    stack.append(kid)
        except Exception:  # an unparseable file proves nothing: no method counts as decorated
            out = set()
        cache[path] = frozenset(out)
    return cache[path]


def as_hook(repo: Path, row: dict, cache: dict, keep: tuple):
    """Label inputs for ``row`` (a copy to label from; the reported row is unchanged),
    rewritten when it is a decorated TS method: no test
    edge counts, and it is public and not closed, so with no caller it reads "maybe
    external" (the label step's answer for a method a library may call)."""
    if row["kind"] == "method" and row["path"].endswith(_EXT):
        if row["line"] in _decorated_lines(repo, row["path"], cache):
            return {**row, "test_callers": 0}, keep[0], 0, True, False
    return (row, *keep)
