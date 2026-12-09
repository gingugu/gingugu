"""X8d in the hooks: a file's packages on its first read, and a new risky import after an edit.

A first read of a code file names the third-party packages it imports with where each
is declared and what the lockfile resolved, undeclared ones first (in a test file only
those). An edit that adds an import declared nowhere, one riding on another package's
dependency, or a dev dependency imported from source says so, once per package per
session; an edit of a manifest is ``dep_manifest_hook``. Names and lines only.

Like every hook it must never break a session: any failure returns nothing.
"""

from __future__ import annotations

import textwrap
from pathlib import Path
from typing import NamedTuple

from . import dep_facts, dep_imports, dep_locks, dep_manifest_hook, dep_map, dep_scan, hook_common
from .env_hook import _new_text
from .hook_common import _claim, _show
from .scan import is_manifest

SHOWN = 4  # packages in a read-hook line
VIA = 3  # packages named as the carrier of an undeclared one
MAX_EDIT = 3
BUDGET_S = 1.0  # a hook's import scan; the cache keeps what it reached
HOOK_LOCK_BYTES = 4_000_000  # past this a lockfile is not parsed in a hook: the hook is quiet
enabled = dep_map.enabled


class Context(NamedTuple):
    manifests: dict[str, bytes]
    decls: list[dep_scan.Declared]
    idx: dep_locks.Index


def context(root: Path) -> Context | None:
    """Manifests, declarations and the lock index; None when a lockfile is too big
    to parse in a hook."""
    read = dep_facts.read_for_hook(root, HOOK_LOCK_BYTES)
    if read is None:
        return None
    manifests, lockfiles = read
    return Context(
        manifests, dep_scan.declared(manifests), dep_locks.Index(dep_locks.locked(lockfiles))
    )


clip = dep_facts.clip


def _group(ctx: Context, lang: str, pkg: str) -> tuple[list[dep_scan.Declared], str]:
    """(the declarations of this package, its name in the lockfile's spelling)."""
    eco = dep_scan.eco_of(lang)
    hit = dep_scan.match(lang, pkg, ctx.decls)
    if hit is None:
        return [], dep_facts._lock_name(eco, pkg, ctx.idx)
    key = dep_facts._key(eco, hit.name)
    decls = [d for d in ctx.decls if dep_facts._key(d.eco, d.name) == key]
    return decls, dep_facts._lock_name(eco, hit.name, ctx.idx)


def _via(ctx: Context, eco: str, look: str) -> list[str]:
    """The declared packages whose lock closure holds ``look``."""
    seen: dict[str, None] = {}
    for d in ctx.decls:
        if d.eco == eco and look in ctx.idx.closure(
            eco, dep_facts._lock_name(eco, d.name, ctx.idx)
        ):
            seen[d.name] = None
    return sorted(seen)


def _item(ctx: Context, lang: str, pkg: str, rel: str) -> tuple[int, str] | None:
    """(rank, text) of one imported package; rank 0 not declared, 1 dev in source, 2 the rest."""
    eco = dep_scan.eco_of(lang)
    decls, look = _group(ctx, lang, pkg)
    versions = "/".join(v for v in ctx.idx.versions(eco, look) if dep_map._valid(v))
    if not decls:
        if not versions:
            return 0, f"{_show(pkg)} (not declared)"
        via = _via(ctx, eco, look)
        carried = f"; locked via {', '.join(_show(v) for v in via[:VIA])}" if via else ""
        return 0, f"{_show(pkg)} {clip(versions)} (not declared{carried})"
    if not dep_facts.is_source(rel):
        return None  # a test or build config: only what is declared nowhere is news
    if all(d.dev for d in decls):
        return 1, f"{_show(decls[0].name)} (dev dependency, imported by source)"
    first = decls[0]
    name = _show(first.name) + (f" {clip(versions)}" if versions else "")
    return 2, f"{name} ({_show(first.path)}:{first.line})"


def file_line(root: Path, rel: str, state_dir: Path) -> str | None:
    """``Packages: ...`` for the third-party packages ``rel`` imports, else None."""
    try:
        if not enabled() or dep_imports.lang_of(rel) is None:
            return None
        one = dep_map.of_file(root, rel)
        if not one.raw:
            return None  # no import a package could be: nothing to look up
        ctx = context(root)
        if ctx is None:
            return None
        imports = dep_map.third_party(one, ctx.manifests, only=rel)
        items = [i for lang, pkg in imports.get(rel, []) if (i := _item(ctx, lang, pkg, rel))]
        if not items:
            return None
        items.sort(key=lambda i: i[0])  # stable: import order within a rank
        shown = [t for _, t in items[:SHOWN]]
        more = (
            f" (+{len(items) - SHOWN} more; code_xray deps has them all)"
            if len(items) > SHOWN
            else ""
        )
        return f"Packages: {', '.join(shown)}{more}."
    except Exception:  # noqa: BLE001 - a hook never raises
        return None


def _snippet_packages(text: str, rel: str) -> list[str]:
    if len(text) > dep_map.MAX_FILE_BYTES:
        return []
    if rel.endswith(".py"):
        text = textwrap.dedent(text)  # an edit's fragment is often indented
    return [p for p, _ in dep_map._scan(rel, text)[0]]


def _say(ctx: Context, lang: str, pkg: str, rel: str) -> tuple[str, str] | None:
    """(claim key, line) for one newly imported package, or None when it is fine."""
    eco = dep_scan.eco_of(lang)
    if not any(dep_scan._parse(p, b)[0] == eco for p, b in ctx.manifests.items()):
        return None  # its manifest lives elsewhere
    decls, look = _group(ctx, lang, pkg)
    name = _show(pkg)
    if decls:
        if all(d.dev for d in decls) and dep_facts.is_source(rel):
            return f"dev:{pkg}", (
                f"- Packages: imports {name} from source, a dev dependency "
                "(missing from a production install)."
            )
        return None
    if not ctx.idx.versions(eco, look):
        return f"missing:{pkg}", (
            f"- Packages: imports {name}, declared in no manifest and in no lockfile here "
            "(add it, or a typo?)."
        )
    via = _via(ctx, eco, look)
    if not via:
        return None
    carrier = ", ".join(_show(v) for v in via[:VIA])
    return f"rides:{pkg}", (
        f"- Packages: imports {name}, not declared: it rides on {carrier} "
        f"(declare it, or it breaks when {carrier} drops it)."
    )


def _code_lines(payload: dict, root: Path, rel: str, state_dir: Path, session_id: str) -> list[str]:
    new, old = _new_text(payload)
    known = {p for t in old for p in _snippet_packages(t, rel)}
    fresh = [
        p
        for p in dict.fromkeys(q for t in new for q in _snippet_packages(t, rel))
        if p not in known
    ]
    if not fresh:
        return []
    raw = {p: [(rel, i)] for i, p in enumerate(fresh, 1)}
    imap = dep_map.ImportMap(dep_map.listing(root), raw)
    ctx = context(root)
    if ctx is None:
        return []
    found = dep_map.third_party(imap, ctx.manifests, only=rel).get(rel, [])
    out: list[str] = []
    for lang, pkg in found:
        said = _say(ctx, lang, pkg, rel)
        if said is None:
            continue
        claim = hook_common.claim_path(state_dir, "xray-deps-edit", session_id, root, said[0])
        if _claim(claim):
            out.append(said[1])
            if len(out) == MAX_EDIT:
                break
    return out


def edit_lines(payload: dict, root: Path, rel: str, state_dir: Path, session_id: str) -> list[str]:
    """Lines for what this edit does to the repo's packages."""
    try:
        if not enabled():
            return []
        if is_manifest(rel, dep_scan.MANIFESTS):
            return dep_manifest_hook.lines(
                payload, root, rel, state_dir, session_id, BUDGET_S, HOOK_LOCK_BYTES
            )
        if dep_imports.lang_of(rel) is None:
            return []
        return _code_lines(payload, root, rel, state_dir, session_id)
    except Exception:  # noqa: BLE001 - a hook never raises
        return []
