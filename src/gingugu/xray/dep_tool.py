"""``code_xray`` action ``deps`` (X8a), answered locally.

Third-party packages on the graph: which ones the code imports, where each is
declared, and how many (source) files lean on it, load-bearing first. One-sided
rows lead: "not declared", "dev dependency, imported by source", "declared,
imported nowhere". With files, the packages each named file imports. Built where
the checkout is, like ``table_tool``; switch ``MEMORY_XRAY_DEPS``.
"""

from __future__ import annotations

import os
import re
from pathlib import Path, PurePosixPath

from . import dep_imports, dep_locks, dep_manifests, dep_reach, dep_reach_tool, dep_scan, local
from .brief import _safe
from .dep_render import MAX_CHARS, render  # noqa: F401 - re-exported
from .dep_scan import Declared
from .env_hook import _is_test
from .scan import is_manifest, read_sources

ACTIONS = ("deps",)
MAX_LIMIT = 200
MAX_FILE_BYTES = 1_000_000
MAX_TOTAL_BYTES = 64_000_000
MAX_LOCK_BYTES = 16_000_000  # X8b: a lockfile has its own cap; package-lock.json runs to MBs
NOT_DECLARED = "not declared"
DEV_IN_SOURCE = "dev dependency, imported by source"
NOWHERE = "declared, imported nowhere"
_ORDER = {NOT_DECLARED: 0, DEV_IN_SOURCE: 1, NOWHERE: 2}
CAVEAT = (
    "Packages are matched to manifests by name: PEP 503 spelling and a short alias table "
    "for Python, the module path prefix for Go. Any manifest in the repo counts for "
    "its ecosystem, not only the nearest one. A package imported only dynamically, or "
    "used only as a CLI or plugin, shows as 'imported nowhere'. Names and line numbers only."
)


_BUILD_CONFIG = re.compile(
    r"(?:vite|vitest|webpack|jest|eslint|rollup|postcss|tailwind|playwright)"
    r"\.config\.(?:js|cjs|mjs|ts|cts|mts)$"
)


def enabled() -> bool:
    return os.environ.get("MEMORY_XRAY_DEPS", "on").lower() not in ("0", "off", "false")


def is_source(path: str) -> bool:
    """Whether ``path`` makes a package load-bearing - not a test and not a build
    tool's own config (``vite.config.ts``); an app's ``app.config.ts`` is source."""
    return not _is_test(path) and not _BUILD_CONFIG.match(path.rsplit("/", 1)[-1])


def _key(eco: str, name: str) -> tuple[str, str]:
    return (eco, dep_scan.normalize(name) if eco == "python" else name)


def _py_names(sources: dict[str, bytes]) -> dict[str, set[str]]:
    """directory -> the module names that live in it (files and packages)."""
    names: dict[str, set[str]] = {}
    for rel in sources:
        if not rel.endswith(".py"):
            continue
        parts = PurePosixPath(rel).parts
        for i, part in enumerate(parts):
            parent = "/".join(parts[:i])
            stem = part[:-3] if i == len(parts) - 1 else part
            if stem != "__init__":
                names.setdefault(parent, set()).add(stem)
    return names


def _local_names(rel: str, names: dict[str, set[str]]) -> set[str]:
    """What ``rel`` can import without a package: the repo root, ``src/`` and every
    folder from its own up (a script beside its helper, a source root below the root)."""
    out = set(names.get("", ())) | set(names.get("src", ()))
    parts = PurePosixPath(rel).parts[:-1]
    for i in range(1, len(parts) + 1):
        out |= names.get("/".join(parts[:i]), set())
    return out


def _go_modules(manifests: dict[str, bytes]) -> list[str]:
    out = []
    for rel, data in manifests.items():
        if rel.rsplit("/", 1)[-1] == "go.mod":
            mod = dep_manifests.module_path(data.decode("utf-8", errors="replace"))
            if mod:
                out.append(mod)
    return out


def _imports(sources: dict[str, bytes], manifests: dict[str, bytes]) -> dict[str, list[tuple]]:
    """file -> [(lang, package)], third-party only, each once, in order of mention."""
    py, mods = _py_names(sources), _go_modules(manifests)
    out: dict[str, list[tuple]] = {}
    for rel in sorted(sources):
        lang = dep_imports.lang_of(rel) or ""
        local_py = _local_names(rel, py) if lang == "python" else set()
        seen: dict[tuple, None] = {}
        for spec in dep_imports.specs(rel, sources[rel]):
            pkg = dep_scan.import_package(lang, spec)
            if pkg is None or (lang == "python" and pkg in local_py):
                continue
            if lang == "go" and any(pkg == m or pkg.startswith(m + "/") for m in mods):
                continue  # the repo's own module
            seen[(lang, pkg)] = None
        if seen:
            out[rel] = list(seen)
    return out


def _flag(decls: list[Declared], importers: int, source: int) -> str | None:
    if not decls:
        return NOT_DECLARED
    if all(d.dev for d in decls) and source:
        return DEV_IN_SOURCE
    return NOWHERE if importers == 0 else None


def _rows(decls: list[Declared], imports: dict[str, list[tuple]]) -> tuple[list[dict], dict]:
    """(rows, file -> [row key]); a row per package, declared or imported."""
    groups: dict[tuple[str, str], dict] = {}
    for d in decls:
        g = groups.setdefault(_key(d.eco, d.name), {"name": d.name, "eco": d.eco, "decls": []})
        g["decls"].append(d)
    per_file: dict[str, list[tuple[str, str]]] = {}
    for rel, items in imports.items():
        for lang, pkg in items:
            hit = dep_scan.match(lang, pkg, decls)
            eco = dep_scan.eco_of(lang)
            key = _key(eco, hit.name if hit else pkg)
            g = groups.setdefault(key, {"name": pkg, "eco": eco, "decls": []})
            g.setdefault("files", []).append(rel)
            per_file.setdefault(rel, []).append(key)
    rows = []
    for key, g in groups.items():
        files = sorted(set(g.get("files", [])))
        if g["decls"] and all(d.indirect for d in g["decls"]) and not files:
            continue  # a transitive require nobody imports is not a finding
        source = sum(is_source(f) for f in files)
        rows.append(
            {
                "ecosystem": g["eco"],
                "name": _safe(g["name"]),
                "declared_in": [{"path": _safe(d.path), "line": d.line} for d in g["decls"]],
                "dev": bool(g["decls"]) and all(d.dev for d in g["decls"]),
                "importers": len(files),
                "source_importers": source,
                "flag": _flag(g["decls"], len(files), source),
                "_key": key,
                "_files": files,
            }
        )
    rows.sort(
        key=lambda r: (
            r["flag"] is None,
            _ORDER.get(r["flag"], 3),
            -r["source_importers"],
            -r["importers"],
            r["name"],
        )
    )
    return rows, per_file


def _lock_name(eco: str, name: str, idx: dep_locks.Index) -> str:
    """The lockfile's spelling of a row: a Go import path climbs to its module, a
    Python import name to its distribution."""
    if eco == "python":
        norm = dep_scan.normalize(name)
        return dep_scan.ALIASES.get(norm, norm) if not idx.versions(eco, norm) else norm
    while eco == "go" and "/" in name and not idx.versions(eco, name):
        name = name.rsplit("/", 1)[0]
    return name


def _enrich(rows: list[dict], idx: dep_locks.Index) -> None:
    """Versions, what each pulls in, who brings it, how deep: in place, from the lock."""
    roots: dict[str, dict[str, set[str]]] = {}
    for r in rows:
        if r["declared_in"]:
            roots.setdefault(r["ecosystem"], {})[r["name"]] = idx.closure(
                r["ecosystem"], _lock_name(r["ecosystem"], r["name"], idx)
            )
    for r in rows:
        eco = r["ecosystem"]
        look = _lock_name(eco, r["name"], idx)
        r["_lock"] = look
        r["versions"] = idx.versions(eco, look)
        graph = eco != "go" and bool(r["versions"])
        r["transitive"] = len(idx.closure(eco, look)) if graph else None
        via: list[str] = []
        if not r["declared_in"] and r["versions"]:
            via = sorted(n for n, c in roots.get(eco, {}).items() if look in c)
        r["via"] = via
        r["depth"] = (
            0 if (graph and r["declared_in"]) else idx.depth(eco, via, look) if via else None
        )


def _public(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.startswith("_")}


def _read(repo: Path) -> tuple[dict[str, bytes], dict[str, bytes], dict[str, bytes]]:
    """Sources, manifests and lockfiles of the checkout's own file list (git-tracked,
    not ignored); a lockfile has its own, larger size cap."""
    sources, found, _ = read_sources(
        repo, MAX_FILE_BYTES, dep_imports.EXTENSIONS, dep_scan.MANIFESTS, MAX_TOTAL_BYTES
    )
    _, locks, _ = read_sources(repo, MAX_LOCK_BYTES, (), dep_locks.LOCKFILES, MAX_LOCK_BYTES)
    manifests = {p: b for p, b in found.items() if is_manifest(p, dep_scan.MANIFESTS)}
    return (
        sources,
        manifests,
        {p: b for p, b in locks.items() if is_manifest(p, dep_locks.LOCKFILES)},
    )


def answer(
    path: str | None = None,
    files=None,
    limit: int = 50,
    symbol: str | None = None,
    *,
    session_id: str | None = None,
) -> dict:
    """The packages the named files import, or (no files) every package in the repo;
    with ``symbol``, what that package reaches if compromised (X8c)."""
    if not enabled():
        raise ValueError("the dependency map is off (MEMORY_XRAY_DEPS)")
    if symbol is not None and files:
        raise ValueError("pass symbol or files, not both")
    if symbol is not None:
        dep_reach.parse(symbol)  # a bad name is refused before the checkout is read
    repo = local.root(path)
    named = local.file_list(files)
    rel = [p for p in local.seeds(named, repo) if p] if named else None
    sources, manifests, lockfiles = _read(repo)
    rows, per_file = _rows(dep_scan.declared(manifests), _imports(sources, manifests))
    locks = dep_locks.locked(lockfiles)
    idx = dep_locks.Index(locks)
    _enrich(rows, idx)
    if symbol is not None:
        return dep_reach_tool.answer(repo, symbol, rows, idx, is_source, session_id)
    try:
        sym = dep_reach_tool.symbols_of(repo, session_id)[1]
        dep_reach.exposed_entries(rows, sym, is_source)
    except Exception:  # noqa: BLE001 - no call graph: the package list stands, the count is unknown
        for r in rows:
            r["exposed_entries"] = None
    if rel:
        by_key = {r["_key"]: _public(r) for r in rows}
        data = {
            "files": [
                {"path": _safe(p), "packages": [by_key[k] for k in per_file.get(p, [])]}
                for p in rel
            ]
        }
    else:
        data = {
            "packages": [_public(r) for r in rows[: min(max(0, limit), MAX_LIMIT)]],
            "totals": {
                "packages": len(rows),
                "not_declared": sum(r["flag"] == NOT_DECLARED for r in rows),
                "dev_in_source": sum(r["flag"] == DEV_IN_SOURCE for r in rows),
                "imported_nowhere": sum(r["flag"] == NOWHERE for r in rows),
                "locked": len(
                    {
                        (lk.eco, dep_scan.normalize(lk.name) if lk.eco == "python" else lk.name)
                        for lk in locks
                    }
                ),
                "lockfiles": sorted({lk.path for lk in locks}),
            },
        }
    return {"ok": True, **data, "text": render(data, repo.name), "caveat": CAVEAT}
