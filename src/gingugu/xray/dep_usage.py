"""X8a: packages used without an import - a build tool, a plugin, a config, a type pack.

``dep_tool`` calls ``find`` for every declared package the code imports nowhere. A
package the repo shows used another way is no finding; the evidence is returned as
``{"how", "path", "line"}``, checked in this order:

- ``config``: a pyproject ``[tool.<name>]`` table (PEP 503 name match), a tracked
  ``<name>.config.<ext>`` or ``.<name>rc*`` file (line 1), or a tracked
  ``*.config.<js|cjs|mjs|ts|cts|mts>`` file that quotes the package name;
- ``plugin``: a Python ``pytest-*`` package while ``pytest`` is declared;
- ``cli``: a ``package.json`` script runs it, by name or by its bin (``BINS``);
- ``types``: ``@types/x`` (``@types/a__b`` is ``@a/b``) while ``x`` is declared or
  imported;
- ``css``: a tracked stylesheet ``@import``s, ``@plugin``s or ``@use``s it.

Files come from one ``git ls-files`` and are read only when a candidate row exists,
each capped at ``dep_facts.MAX_FILE_BYTES``. Names and line numbers only.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import docs_map, scan
from .brief import _safe
from .dep_facts import MAX_FILE_BYTES, _key
from .dep_scan import Declared, normalize

MAX_FILES = 300  # config and style files read per kind
_CONFIG_JS = re.compile(r"^[^/]+\.config\.(?:js|cjs|mjs|ts|cts|mts)$")
_STYLE = (".css", ".scss", ".sass", ".less")
_SPLIT = re.compile(r"[\s;&|()<>]+")
_TOOL_TABLE = re.compile(r"""^\s*\[\s*tool\s*\.\s*("[^"]+"|'[^']+'|[A-Za-z0-9_-]+)""")
_AT_RULE = r"""@(?:import|plugin|use)\s+(?:url\(\s*)?["']~?{name}(?:/[^"']*)?["']"""

# package -> the executable it installs, where the two differ
BINS = {
    "typescript": "tsc",
    "@angular/cli": "ng",
    "@babel/cli": "babel",
    "@biomejs/biome": "biome",
    "@playwright/test": "playwright",
    "@redocly/cli": "redocly",
    "@storybook/cli": "storybook",
    "@tailwindcss/cli": "tailwindcss",
    "@vue/cli-service": "vue-cli-service",
    "npm-run-all": "run-s",
    "npm-run-all2": "run-s",
    "webpack-cli": "webpack",
}
Usage = dict[tuple[str, str], dict]


def tracked(repo: Path) -> list[str]:
    """Every file ``git ls-files`` lists (tracked and not ignored), names only."""
    proc = scan.git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if proc.returncode != 0:
        return []
    return docs_map._names(proc)[:20000]


def _read(repo: Path, rel: str) -> str:
    full = docs_map._inside(repo, rel)
    if full is None:
        return ""
    try:
        fd = os.open(full, docs_map._OPEN_FLAGS)
        with os.fdopen(fd, "rb") as handle:
            return handle.read(MAX_FILE_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return ""


def _tool_tables(manifests: dict[str, bytes]) -> dict[str, tuple[str, int]]:
    out: dict[str, tuple[str, int]] = {}
    for path in sorted(manifests):
        if path.rsplit("/", 1)[-1] != "pyproject.toml":
            continue
        lines = manifests[path][:MAX_FILE_BYTES].decode("utf-8", errors="replace").splitlines()
        for n, line in enumerate(lines, 1):
            m = _TOOL_TABLE.match(line)
            if m:
                out.setdefault(normalize(m.group(1).strip("\"'")), (path, n))
    return out


def _scripts(manifests: dict[str, bytes]) -> dict[str, tuple[str, int]]:
    """token -> (package.json path, line) for every token of every script."""
    out: dict[str, tuple[str, int]] = {}
    for path in sorted(manifests):
        if path.rsplit("/", 1)[-1] != "package.json":
            continue
        text = manifests[path][:MAX_FILE_BYTES].decode("utf-8", errors="replace")
        try:
            data = json.loads(text)
        except ValueError:
            continue
        scripts = data.get("scripts") if isinstance(data, dict) else None
        if not isinstance(scripts, dict):
            continue
        lines = text.splitlines()
        start = next((i for i, ln in enumerate(lines) if '"scripts"' in ln), 0)
        for key, value in scripts.items():
            if not isinstance(value, str):
                continue
            pat = re.compile(rf'"{re.escape(key)}"\s*:')
            at = next((i + 1 for i in range(start, len(lines)) if pat.search(lines[i])), start + 1)
            for token in _SPLIT.split(value):
                out.setdefault(token.rsplit("/", 1)[-1] if token else "", (path, at))
    return out


def _first_line(text: str, pattern: re.Pattern) -> int | None:
    for n, line in enumerate(text.splitlines(), 1):
        if pattern.search(line):
            return n
    return None


class _Files:
    """The config and style files of a checkout, read lazily and once."""

    def __init__(self, repo: Path, names: list[str]) -> None:
        self.repo = repo
        self.base: dict[str, str] = {}
        for n in names:
            self.base.setdefault(n.rsplit("/", 1)[-1], n)
        self.configs = [n for n in names if _CONFIG_JS.match(n.rsplit("/", 1)[-1])][:MAX_FILES]
        self.styles = [n for n in names if n.lower().endswith(_STYLE)][:MAX_FILES]
        self._text: dict[str, str] = {}

    def text(self, rel: str) -> str:
        if rel not in self._text:
            self._text[rel] = _read(self.repo, rel)
        return self._text[rel]

    def named(self, name: str) -> str | None:
        """A tracked ``<name>.config.<ext>`` or ``.<name>rc*`` file."""
        for base, rel in self.base.items():
            if base.startswith((f"{name}.config.", f".{name}rc")):
                return rel
        return None

    def quoting(self, files: list[str], pattern: re.Pattern) -> tuple[str, int] | None:
        for rel in files:
            at = _first_line(self.text(rel), pattern)
            if at:
                return rel, at
        return None


def _hit(how: str, path: str, line: int) -> dict:
    return {"how": how, "path": _safe(path), "line": line}


def _config(name: str, eco: str, tables, files: _Files) -> dict | None:
    if eco == "python" and normalize(name) in tables:
        return _hit("config", *tables[normalize(name)])
    if "/" not in name:
        named = files.named(name)
        if named:
            return _hit("config", named, 1)
    quoted = re.compile(rf"""["'`]{re.escape(name)}["'`]""")
    found = files.quoting(files.configs, quoted)
    return _hit("config", *found) if found else None


def _types(name: str, decl: Declared, known: set[tuple[str, str]]) -> dict | None:
    if not name.startswith("@types/") or decl.eco != "npm":
        return None
    target = name[len("@types/") :]
    if "__" in target:
        scope, _, rest = target.partition("__")
        target = f"@{scope}/{rest}"
    return _hit("types", decl.path, decl.line) if ("npm", target) in known else None


def find(
    repo: Path,
    manifests: dict[str, bytes],
    decls: list[Declared],
    rows: list[dict],
    names: list[str] | None = None,
) -> Usage:
    """``{row key: {"how", "path", "line"}}`` for each declared row nothing imports
    that the repo shows used another way. ``names`` is the tracked file list."""
    by_key: dict[tuple[str, str], list[Declared]] = {}
    for d in decls:
        by_key.setdefault(_key(d.eco, d.name), []).append(d)
    idle = [
        r
        for r in rows
        if r["declared_in"]
        and r["importers"] == 0
        and not all(d.build for d in by_key.get(r["_key"], []))
    ]
    if not idle:
        return {}
    files = _Files(repo, tracked(repo) if names is None else names)
    tables, tokens = _tool_tables(manifests), _scripts(manifests)
    known = {r["_key"] for r in rows}
    out: Usage = {}
    for r in idle:
        mine = by_key.get(r["_key"], [])
        if not mine:
            continue
        name, eco, own = mine[0].name, mine[0].eco, mine[0]
        hit = _config(name, eco, tables, files)
        if not hit and eco == "python" and normalize(name).startswith("pytest-"):
            if ("python", "pytest") in by_key:
                hit = _hit("plugin", own.path, own.line)
        if not hit and eco == "npm":
            for token in (name, BINS.get(name)):
                if token and token in tokens:
                    hit = _hit("cli", *tokens[token])
                    break
        if not hit:
            hit = _types(name, own, known)
        if not hit and eco == "npm":
            pat = re.compile(_AT_RULE.format(name=re.escape(name)))
            found = files.quoting(files.styles, pat)
            hit = _hit("css", *found) if found else None
        if hit:
            out[r["_key"]] = hit
    return out
