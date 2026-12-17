"""X8a: manifest parsers for the dependency scan.

Each parser takes decoded manifest text and returns ``Entry`` tuples; a malformed
manifest yields nothing and never raises. ``dep_scan.declared`` wraps them.
"""

from __future__ import annotations

import json
import re
import tomllib
from typing import NamedTuple


class Entry(NamedTuple):
    name: str
    spec: str
    line: int  # 1-based
    dev: bool = False
    indirect: bool = False
    build: bool = False  # [build-system].requires: needed to build, never one-sided


_REQ = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(.*)$")
_DEV_WORDS = frozenset(
    "dev development test tests testing lint ci doc docs".split()
)  # a whole word after "requirements", never a substring


def parse_requirement(text: str) -> tuple[str, str] | None:
    """(name, version constraint) of one PEP 508 requirement string, or None."""
    m = _REQ.match(text.split(";", 1)[0].strip())
    if not m:
        return None
    return m.group(1), m.group(2).strip().strip("()").strip()


def _find(lines: list[str], needle: str, start: int) -> int:
    """1-based line of the first line at or after ``start`` holding ``needle``."""
    for i in range(max(start, 0), len(lines)):
        if needle in lines[i]:
            return i + 1
    return max(start, 0) + 1


def _header(lines: list[str], table: str) -> int:
    pat = re.compile(r"^\s*\[\s*" + re.escape(table) + r"\s*\]")
    return next((i for i, ln in enumerate(lines) if pat.match(ln)), 0)


class _Cursor:
    """Finds items in file order: each search starts where the last hit was, so a
    list of N items costs one pass, not N (a hostile manifest holds thousands).
    A miss leaves the cursor where it was; after ``_MISSES`` misses in a row the
    rest are not searched, so a list of unfindable names cannot rescan either."""

    _MISSES = 8

    def __init__(self, lines: list[str], start: int) -> None:
        self.lines, self.at, self.misses = lines, max(start, 0), 0

    def find(self, *needles: str, after: str = "") -> int | None:
        if self.misses >= self._MISSES:
            return None
        for i in range(self.at, len(self.lines)):
            line = self.lines[i]
            for needle in needles:
                k = line.find(needle)
                if k >= 0 and line[k + len(needle) :].lstrip().startswith(after):
                    self.at, self.misses = i, 0  # stay: items may share a line
                    return i + 1
        self.misses += 1
        return None


def _toml_list(
    lines: list[str], items: object, start: int, dev: bool, build: bool = False
) -> list[Entry]:
    out: list[Entry] = []
    if not isinstance(items, list):
        return out
    cursor = _Cursor(lines, start)
    for item in items:
        parsed = parse_requirement(item) if isinstance(item, str) else None
        if parsed is None:
            continue
        at = cursor.find(f'"{item}"', f"'{item}'") or start + 1
        out.append(Entry(parsed[0], parsed[1], at, dev, build=build))
    return out


def pyproject(text: str) -> list[Entry]:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return []
    lines = text.splitlines()
    out: list[Entry] = []
    project = data.get("project")
    if isinstance(project, dict):
        out += _toml_list(lines, project.get("dependencies"), _header(lines, "project"), False)
        extras = project.get("optional-dependencies")
        if isinstance(extras, dict):
            start = _header(lines, "project.optional-dependencies")
            for items in extras.values():
                out += _toml_list(lines, items, start, False)
    system = data.get("build-system")
    if isinstance(system, dict):
        out += _toml_list(
            lines, system.get("requires"), _header(lines, "build-system"), False, True
        )
    groups = data.get("dependency-groups")
    if isinstance(groups, dict):
        start = _header(lines, "dependency-groups")
        for items in groups.values():
            out += _toml_list(lines, items, start, True)
    return out


def requirements(text: str, filename: str) -> list[Entry]:
    rest = filename.removesuffix(".txt").lower().removeprefix("requirements")
    dev = any(w in _DEV_WORDS for w in re.split(r"[-_.]", rest))
    out: list[Entry] = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = re.split(r"\s#", raw, maxsplit=1)[0].strip()
        if not line or line.startswith(("#", "-", ".", "/")) or "://" in line:
            continue
        parsed = parse_requirement(line)
        if parsed:
            out.append(Entry(parsed[0], parsed[1], n, dev))
    return out


_NPM = (
    ("dependencies", False),
    ("devDependencies", True),
    ("peerDependencies", False),
    ("optionalDependencies", False),
)


def package_json(text: str) -> list[Entry]:
    try:
        data = json.loads(text)
    except ValueError:
        return []
    if not isinstance(data, dict):
        return []
    lines = text.splitlines()
    out: list[Entry] = []
    for section, dev in _NPM:
        deps = data.get(section)
        if not isinstance(deps, dict):
            continue
        start = _find(lines, f'"{section}"', 0) - 1
        cursor = _Cursor(lines, start)
        for name, ver in deps.items():
            at = cursor.find(f'"{name}"', after=":") or start + 1
            out.append(Entry(name, ver if isinstance(ver, str) else "", at, dev))
    return out


_GO_REQ = re.compile(r"^(\S+)\s+(\S+)(\s*//\s*indirect)?")


def go_mod(text: str) -> list[Entry]:
    out: list[Entry] = []
    block = False
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if block:
            if line.startswith(")"):
                block = False
                continue
            body = line
        elif re.match(r"^require\s*\(", line):
            block = True
            continue
        elif re.match(r"^require\s", line):
            body = line[len("require") :].strip()
        else:
            continue
        m = _GO_REQ.match(body)
        if m and not body.startswith("//"):
            out.append(Entry(m.group(1), m.group(2), n, False, bool(m.group(3))))
    return out


def module_path(text: str) -> str | None:
    """The ``module`` line of a go.mod, or None."""
    m = re.search(r"^module\s+(\S+)", text, re.M)
    return m.group(1).strip('"') if m else None
