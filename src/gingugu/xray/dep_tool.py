"""``code_xray`` action ``deps`` (X8a), answered locally.

Third-party packages on the graph: which ones the code imports, where each is
declared, and how many (source) files lean on it, load-bearing first. One-sided
rows lead: "not declared", "dev dependency, imported by source", "declared,
imported nowhere". With files, the packages each named file imports. Built where
the checkout is, like ``table_tool``; switch ``MEMORY_XRAY_DEPS``.
"""

from __future__ import annotations

from ..config import load_config
from . import dep_locks, dep_map, dep_reach, dep_reach_tool, dep_scan, dep_usage, local
from .brief import _safe
from .dep_facts import (  # noqa: F401 - re-exported
    MAX_FILE_BYTES,
    MAX_LOCK_BYTES,
    _key,
    _lock_name,
    _read,
    enabled,
    is_source,
)
from .dep_render import MAX_CHARS, render  # noqa: F401 - re-exported
from .dep_scan import Declared

ACTIONS = ("deps",)
MAX_LIMIT = 200
NOT_DECLARED = "not declared"
DEV_IN_SOURCE = "dev dependency, imported by source"
NOWHERE = "declared, imported nowhere"
_ORDER = {NOT_DECLARED: 0, DEV_IN_SOURCE: 1, NOWHERE: 2}
CAVEAT = (
    "Packages are matched to manifests by name: PEP 503 spelling and a short alias table "
    "for Python, the module path prefix for Go. Any manifest in the repo counts for "
    "its ecosystem, not only the nearest one. A package imported only dynamically, or "
    "used in no way the scan recognises shows as 'imported nowhere'. Use as a CLI (package.json "
    "scripts), a pytest plugin, a config ([tool.x] table, x.config.* file), a @types pack or a "
    "stylesheet import is recognised from those signals and shown as used_as. Names and line "
    "numbers only."
)


def _flag(decls: list[Declared], importers: int, source: int) -> str | None:
    if not decls:
        return NOT_DECLARED
    if all(d.build for d in decls):
        return None  # a build requirement: needed to build, imported or not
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
            if not dep_scan.valid_name(pkg):
                continue  # rendered to the agent: only a package-shaped name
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
    _sort(rows)
    return rows, per_file


def _sort(rows: list[dict]) -> None:
    rows.sort(
        key=lambda r: (
            r["flag"] is None,
            _ORDER.get(r["flag"], 3),
            -r["source_importers"],
            -r["importers"],
            r["name"],
        )
    )


def _mark_used(repo, manifests: dict, decls: list[Declared], rows: list[dict]) -> None:
    """Rows declared but imported nowhere that the repo shows used another way
    (CLI, plugin, config, types, css) lose the flag and gain ``used_as``."""
    try:
        found = dep_usage.find(repo, manifests, decls, rows)
    except Exception:  # noqa: BLE001 - evidence is a bonus: the plain flag stands without it
        return
    for r in rows:
        if r["_key"] in found and r["flag"] == NOWHERE:
            r["flag"], r["used_as"] = None, found[r["_key"]]
    _sort(rows)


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
    manifests, lockfiles = _read(repo)
    imap = dep_map.read(repo, load_config().db_path.parent / "hook-sessions")
    decls = dep_scan.declared(manifests)
    rows, per_file = _rows(decls, dep_map.third_party(imap, manifests))
    _mark_used(repo, manifests, decls, rows)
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
