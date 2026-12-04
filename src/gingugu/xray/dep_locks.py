"""X8b: lockfile depth for the dependency scan - what each package resolved to and pulls in.

Pure and checkout-free, like ``dep_scan``. ``locked`` reads lockfile bytes keyed by
repo-relative path (``uv.lock``, ``package-lock.json``, ``pnpm-lock.yaml``,
``go.sum``, at any depth) and returns one ``Locked`` per resolved package, the
project's own root and workspace entries left out. ``versions`` and ``closure``
answer per package name, Python names compared PEP 503-normalised. ``go.sum``
holds versions but no graph, so a Go package's ``deps`` is always empty. A
malformed lockfile locks nothing and never raises.

The contract is pinned by tests/test_xray_deps_locks.py, test_xray_deps_lock_tool.py
and test_xray_deps_depth.py. pnpm-lock.yaml is read by a small line reader, no YAML dependency.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections import deque
from collections.abc import Iterable
from typing import NamedTuple


class Locked(NamedTuple):
    eco: str  # "python" | "npm" | "go"
    name: str  # as the lockfile spells it
    version: str  # resolved version, peer suffixes like "(react@18.2.0)" stripped
    path: str  # repo-relative lockfile path
    deps: tuple[str, ...] = ()  # names this package depends on, lockfile spelling


LOCKFILES = ("uv.lock", "package-lock.json", "pnpm-lock.yaml", "go.sum")


def _norm(eco: str, name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower() if eco == "python" else name


def _uv(text: str, path: str) -> list[Locked]:
    out: list[Locked] = []
    for pkg in tomllib.loads(text).get("package", []):
        src = pkg.get("source")
        if not isinstance(pkg.get("name"), str) or (
            isinstance(src, dict) and ("editable" in src or "virtual" in src)
        ):
            continue
        groups = [pkg.get("dependencies", [])]
        opt = pkg.get("optional-dependencies")
        groups += list(opt.values()) if isinstance(opt, dict) else []
        deps = [d["name"] for g in groups for d in g if isinstance(d, dict) and "name" in d]
        out.append(Locked("python", pkg["name"], str(pkg.get("version", "")), path, tuple(deps)))
    return out


def _npm(text: str, path: str) -> list[Locked]:
    out: list[Locked] = []
    packages = json.loads(text).get("packages")
    if not isinstance(packages, dict):
        return out
    for key, val in packages.items():
        if not key or "node_modules/" not in key or not isinstance(val, dict) or val.get("link"):
            continue
        deps: list[str] = []
        for section in ("dependencies", "optionalDependencies"):
            if isinstance(val.get(section), dict):
                deps += list(val[section])
        version = val.get("version")
        name = key.rsplit("node_modules/", 1)[1]
        out.append(
            Locked("npm", name, version if isinstance(version, str) else "", path, tuple(deps))
        )
    return out


_ENTRY = re.compile(r"""^  (?:'([^']+)'|"([^"]+)"|([^\s'":-][^\s:]*)):(?:\s.*)?$""")
_DEP = re.compile(r"""^      (?:'([^']+)'|"([^"]+)"|([^\s'":][^\s:]*)):\s""")


def _pnpm_key(raw: str) -> tuple[str, str] | None:
    key = raw.removeprefix("/").split("(", 1)[0]
    name, sep, version = key.rpartition("@")
    return (name, version) if sep and name and version else None


def _pnpm(text: str, path: str) -> list[Locked]:
    nodes: dict[tuple[str, str], list[str]] = {}
    section, node, in_deps = "", None, False
    for line in text.splitlines():
        if line and not line[0].isspace():
            section, node, in_deps = line.split(":", 1)[0], None, False
            continue
        if section not in ("packages", "snapshots"):
            continue
        m = _ENTRY.match(line)
        if m:
            node = _pnpm_key(m.group(1) or m.group(2) or m.group(3))
            in_deps = False
            if node:
                nodes.setdefault(node, [])
        elif node and line.startswith("    ") and not line.startswith("     "):
            in_deps = line.strip() in ("dependencies:", "optionalDependencies:")
        elif node and in_deps:
            d = _DEP.match(line)
            if d:
                nodes[node].append(d.group(1) or d.group(2) or d.group(3))
    return [Locked("npm", n, v, path, tuple(dict.fromkeys(d))) for (n, v), d in nodes.items()]


def _go(text: str, path: str) -> list[Locked]:
    seen: dict[tuple[str, str], None] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2].startswith("h1:") and not parts[1].endswith("/go.mod"):
            seen[(parts[0], parts[1])] = None
    return [Locked("go", n, v, path) for n, v in seen]


_READERS = {
    "uv.lock": _uv,
    "package-lock.json": _npm,
    "pnpm-lock.yaml": _pnpm,
    "go.sum": _go,
}


def locked(files: dict[str, bytes]) -> list[Locked]:
    """Every resolved package the lockfiles hold, in file then lockfile order."""
    out: list[Locked] = []
    for path, data in files.items():
        reader = _READERS.get(path.rsplit("/", 1)[-1])
        if reader is None:
            continue
        try:
            out += reader(data.decode("utf-8", errors="replace"), path)
        except Exception:  # noqa: BLE001 - a hostile lockfile locks nothing, never raises
            pass
    return out


class Index:
    """The lock graph, built once: versions, closure and depth per (ecosystem, name)."""

    def __init__(self, locks: list[Locked]) -> None:
        self._versions: dict[tuple[str, str], set[str]] = {}
        self._edges: dict[tuple[str, str], dict[str, None]] = {}
        for lk in locks:
            key = (lk.eco, _norm(lk.eco, lk.name))
            self._versions.setdefault(key, set()).add(lk.version)
            self._edges.setdefault(key, {}).update(dict.fromkeys(_norm(lk.eco, d) for d in lk.deps))

    def versions(self, eco: str, name: str) -> list[str]:
        return sorted(self._versions.get((eco, _norm(eco, name)), ()))

    def _walk(self, eco: str, roots: Iterable[str]) -> dict[str, int]:
        seen = {r: 0 for r in dict.fromkeys(_norm(eco, r) for r in roots)}
        queue = deque(seen)
        while queue:
            cur = queue.popleft()
            for nxt in self._edges.get((eco, cur), ()):
                if nxt not in seen:
                    seen[nxt] = seen[cur] + 1
                    queue.append(nxt)
        return seen

    def closure(self, eco: str, name: str) -> set[str]:
        if eco == "go" or (eco, _norm(eco, name)) not in self._versions:
            return set()
        start = _norm(eco, name)
        return {n for n in self._walk(eco, [start]) if n != start}

    def depth(self, eco: str, roots: Iterable[str], name: str) -> int | None:
        want = _norm(eco, name)
        if eco == "go" or (eco, want) not in self._versions:
            return None
        return self._walk(eco, roots).get(want)


def versions(locks: list[Locked], eco: str, name: str) -> list[str]:
    """The distinct versions ``name`` resolved to in ``eco``, sorted; [] when unlocked."""
    return Index(locks).versions(eco, name)


def closure(locks: list[Locked], eco: str, name: str) -> set[str]:
    """Every package reachable from ``name`` through ``deps``, itself excluded.

    Cycle-safe. Python names come back PEP 503-normalised; npm and Go names as
    spelled. An unlocked name, or any Go name, has an empty closure.
    """
    return Index(locks).closure(eco, name)


def depth(locks: list[Locked], eco: str, roots: Iterable[str], name: str) -> int | None:
    """Shortest hop count through ``deps`` from any of ``roots`` to ``name``.

    0 when ``name`` is itself a root; None when no root reaches it, when it is
    unlocked, or for Go (``go.sum`` has no graph). Breadth-first and cycle-safe;
    Python names compared PEP 503-normalised.
    """
    return Index(locks).depth(eco, roots, name)
