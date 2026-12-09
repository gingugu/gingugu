"""X8a: the import specs one source file names, per language.

Python through ``ast`` (a file that does not parse names nothing), JS/TS and Go by
pattern: this finds packages, not edges, so a regex is enough. Relative imports
are dropped here; stdlib and builtins are dropped by ``dep_scan.import_package``.
"""

from __future__ import annotations

import ast
import re

JS_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
EXTENSIONS = (".py", ".go", *JS_EXTS)

# Linear on crafted input (X8d security review): no two ``\s*`` either side of an
# optional token, a specifier is at most 512 characters, and a Go import block
# stops at the next parenthesis, so no start rescans the rest of the file.
_JS = re.compile(
    r"""(?:\bfrom\s*|\bimport\s*(?:\(\s*)?|\brequire\s*\(\s*)(['"])([^'"\n]{1,512})\1""",
)
_GO_BLOCK = re.compile(r"\bimport\s*\(([^()]*)\)", re.S)
_GO_ONE = re.compile(r'\bimport\s+(?:[\w.]+\s+)?"([^"\n]{1,512})"')
_GO_LINE = re.compile(r'^[ \t]*(?:[\w.]+[ \t]+)?"([^"\n]{1,512})"', re.M)


def lang_of(rel: str) -> str | None:
    if rel.endswith(".py"):
        return "python"
    if rel.endswith(".go"):
        return "go"
    return "typescript" if rel.endswith(JS_EXTS) else None


def _python(text: str) -> list[str]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(node.lineno, a.name) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append((node.lineno, node.module))
    return [name for _, name in sorted(found)]


def _go(text: str) -> list[str]:
    out = _GO_ONE.findall(text)
    for block in _GO_BLOCK.findall(text):
        out += _GO_LINE.findall(block)
    return out


def specs(rel: str, data: bytes) -> list[str]:
    """Every import spec ``rel`` names, in order, duplicates kept."""
    lang = lang_of(rel)
    if lang is None:
        return []
    text = data.decode("utf-8", errors="replace")
    if lang == "python":
        return _python(text)
    if lang == "go":
        return _go(text)
    return [m.group(2) for m in _JS.finditer(text)]
