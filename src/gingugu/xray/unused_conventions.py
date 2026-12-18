"""``unused``: definitions a framework or a loader reaches with no mention of the name.

Every rule here is keyed on a structural fact (file kind and location, a comment
directive, a base class, an import edge), never on a bare word in arbitrary text.
Callers hand in ``lines(path)`` (the cached, capped reader of ``unused_tool``).
"""

from __future__ import annotations

import ast
import posixpath
import re
from collections.abc import Callable
from pathlib import PurePosixPath

from .lang import is_test
from .links import generated

Lines = Callable[[str], list[str]]
_NEXT_FILES = frozenset({"page", "layout", "loading", "error", "not-found", "template", "default"})
_JS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
_NOT_A_LOAD = frozenset({"isinstance", "issubclass", "cast", "TypeVar", "NewType", "super"})
_REV = re.compile(r"^(down_)?revision\s*[:=]", re.M)
_TEST_DIR = ("tests", "test")


def _short(qual: str) -> str:
    return qual.rsplit(".", 1)[-1]


def is_generated(path: str, text: list[str]) -> bool:
    """A file a machine wrote (links/generated.py): it names nothing a person wired."""
    return generated.by_name(path) or generated.by_head("".join(text[:60]))


def _src(text: list[str], line: int) -> str:
    return text[line - 1].lstrip() if 0 < line <= len(text) else ""


_LOADER = re.compile(r"requireDirectory\s*(?:<[^()]*>)?\s*\(\s*__dirname")


def loader_dirs(sym, lines: Lines) -> set[str]:
    """Directories whose ``index`` file walks them with ``requireDirectory(__dirname)``
    (the index holds no definition, so it is probed beside the files that do)."""
    dirs = {posixpath.dirname(p) for p in sym.defs if p.endswith(_JS)}
    out = set()
    for d in dirs:
        for ext in _JS:
            if _LOADER.search("".join(lines(posixpath.join(d, "index" + ext)))):
                out.add(d)
    return out


def by_convention(
    path: str, qual: str, kind: str, line: int, text: list[str], dirs: set[str]
) -> bool:
    """A definition a framework calls by convention (Next router, ambient .d.ts global,
    Alembic revision, go-swagger directive, directory loader)."""
    src = _src(text, line)
    default = src.startswith("export default")
    p = PurePosixPath(path)
    if default and p.stem in _NEXT_FILES and "app" in p.parts[:-1] and path.endswith(_JS):
        return True
    if default and path.endswith(_JS) and posixpath.dirname(path) in dirs and p.stem != "index":
        return True
    if path.endswith(".d.ts") and "." not in qual and src.startswith(("interface ", "declare ")):
        return True
    if path.endswith(".py") and _short(qual) in ("upgrade", "downgrade") and "." not in qual:
        return len(_REV.findall("".join(text))) >= 2
    if path.endswith(".go") and kind == "class":
        i = line - 2
        while i >= 0 and text[i].lstrip().startswith("//"):
            if text[i].lstrip().startswith("// swagger:"):
                return True
            i -= 1
    return False


def _parse(path: str, lines: Lines) -> ast.AST | None:
    try:
        return ast.parse("".join(lines(path)))
    except (SyntaxError, ValueError, RecursionError):
        return None


def _bases(cls: ast.ClassDef) -> list[str]:
    return [b.id if isinstance(b, ast.Name) else getattr(b, "attr", "") for b in cls.bases]


def _loaded(trees: list[ast.AST]) -> set[str]:
    """Class names handed as an argument to a call (a loader instantiates the
    subclass); ``isinstance`` / ``issubclass`` arguments are checks, not loads."""
    out: set[str] = set()
    for tree in trees:
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            if (fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")) in _NOT_A_LOAD:
                continue
            args = [*node.args, *(k.value for k in node.keywords)]
            out |= {a.id for a in args if isinstance(a, ast.Name)}
    return out


def foreign_bases(sym, lines: Lines) -> set[tuple[str, str]]:
    """Python classes a library may instantiate or read: a base no class in this repo is
    named (hatch's hook, a DRF serializer), a nested class of such a class (``Meta``),
    or a subclass of a base handed to a loader call. Lower bound: by short name."""
    ours = {_short(q) for defs in sym.defs.values() for q, d in defs.items() if d[0] == "class"}
    pyfiles = [p for p in sym.defs if p.endswith(".py")]
    trees = {p: _parse(p, lines) for p in pyfiles}  # a loader call lives in any file
    loaded = _loaded([t for t in trees.values() if t is not None])
    paths = [p for p in pyfiles if any(v[0] == "class" for v in sym.defs[p].values())]
    out: set[tuple[str, str]] = set()
    for path in paths:
        tree = trees[path]
        if tree is None:  # unreadable: none of its classes can be shown ours
            out |= {(path, q) for q, d in sym.defs[path].items() if d[0] == "class"}
            continue
        stack: list[tuple[ast.AST, str, bool]] = [(tree, "", False)]
        while stack:
            node, prefix, lib = stack.pop()
            for child in ast.iter_child_nodes(node):
                if not isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                qual = f"{prefix}.{child.name}" if prefix else child.name
                here = False
                if isinstance(child, ast.ClassDef):
                    names = _bases(child)
                    here = any(n and n != "object" and n not in ours for n in names)
                    if here or lib or any(n in loaded for n in names):
                        out.add((path, qual))
                stack.append((child, qual, here or (lib and isinstance(child, ast.ClassDef))))
    return out


def _is_named_test(path: str) -> bool:
    p = PurePosixPath(path)
    return (
        path.endswith(".py")
        and is_test(path)
        and (p.name.startswith("test_") or p.name.endswith("_test.py"))
        and not any(x in _TEST_DIR or x.startswith("tests_") or x.endswith("_tests")
                    for x in p.parts[:-1])
    )  # fmt: skip


def _imports(importer: str, tree: ast.AST) -> set[str]:
    """Dotted module names (``a.b.c``) a module imports, relative ones made absolute
    against the importer's directory as a path (matched by suffix by the caller)."""
    out: set[str] = set()
    here = posixpath.dirname(importer).replace("/", ".")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = here.split(".") if here else []
                parts = parts[: max(0, len(parts) - (node.level - 1))]
                base = ".".join([*parts, *([base] if base else [])])
            out.add(base)
            out |= {f"{base}.{a.name}" if base else a.name for a in node.names}
    return out


def production_tests(sym, lines: Lines) -> frozenset[str]:
    """``test_*.py`` modules (outside any test directory) that a non-test module imports:
    a product feature, not a test. Decided by the import edge, never by the name."""
    named = {
        p: ".".join(PurePosixPath(p).with_suffix("").parts) for p in sym.defs if _is_named_test(p)
    }
    if not named:
        return frozenset()
    found: set[str] = set()
    for path in sym.defs:
        if not path.endswith(".py") or is_test(path):
            continue
        tree = _parse(path, lines)
        if tree is None:
            continue
        mods = _imports(path, tree)
        for test, dotted in named.items():
            if any(dotted == m or dotted.endswith("." + m) for m in mods):
                found.add(test)
    return frozenset(found)
