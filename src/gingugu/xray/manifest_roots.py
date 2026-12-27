"""Import roots declared by nested ``pyproject.toml`` files, at any depth.

``resolve.infer_roots`` only sees roots 1-2 levels deep, so a package declared by
a deeper manifest (langflow's ``src/backend/base/langflow/``) resolved to nothing.
A directory holding a ``pyproject.toml`` is a root when it directly holds a
regular package, so is its ``src/``, and so is any directory its build config
names (hatch ``packages``, setuptools ``packages.find.where`` / ``package-dir``,
poetry ``packages[].from``). Pure path and TOML parsing: nothing is executed.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterable

_MANIFEST = "pyproject.toml"


def _norm(base: str, rel: object) -> str | None:
    """``base`` + a config-relative directory as a repo-relative ``dir/``, or None."""
    if not isinstance(rel, str):
        return None
    parts = [p for p in rel.replace("\\", "/").split("/") if p not in ("", ".")]
    if ".." in parts or rel.startswith(("/", "~")) or ":" in rel:
        return None
    return base + "".join(p + "/" for p in parts)


def _named_dirs(data: dict, base: str) -> Iterable[str]:
    """Directories the build config of one pyproject names, relative to ``base``."""
    tool = data.get("tool")
    tool = tool if isinstance(tool, dict) else {}
    hatch = tool.get("hatch", {}).get("build", {}) if isinstance(tool.get("hatch"), dict) else {}
    targets = hatch.get("targets", {}) if isinstance(hatch, dict) else {}
    for section in (hatch, *(targets.values() if isinstance(targets, dict) else [])):
        pkgs = section.get("packages") if isinstance(section, dict) else None
        for entry in pkgs if isinstance(pkgs, list) else []:
            if isinstance(entry, str) and "/" in entry.strip("/"):
                yield _norm(base, entry.strip("/").rpartition("/")[0]) or ""
    st = tool.get("setuptools")
    if isinstance(st, dict):
        find = st.get("packages")
        find = find.get("find") if isinstance(find, dict) else None
        where = find.get("where") if isinstance(find, dict) else None
        for w in where if isinstance(where, list) else []:
            yield _norm(base, w) or ""
        pdir = st.get("package-dir")
        if isinstance(pdir, dict):
            yield _norm(base, pdir.get("")) or ""
    poetry = tool.get("poetry")
    for entry in poetry.get("packages", []) if isinstance(poetry, dict) else []:
        if isinstance(entry, dict) and isinstance(entry.get("from"), str):
            yield _norm(base, entry["from"]) or ""


def manifest_roots(
    manifests: dict[str, bytes], paths: list[str], known: Iterable[str] = ()
) -> tuple[list[str], list[tuple[str, str]]]:
    """Roots declared by ``pyproject.toml`` files, plus ``(path, reason)`` for any
    nested manifest that would not parse. ``known`` (roots already in use) are
    left out. Sorted shallow first, so the result is deterministic."""
    pkg_dirs = {p.rpartition("/")[0] + "/" for p in paths if p.rpartition("/")[2] == "__init__.py"}
    holders = {d.rpartition("/")[0].rpartition("/")[0] for d in pkg_dirs}
    holders = {h + "/" if h else "" for h in holders}  # dirs directly holding a package
    skip = {"", "src/", *known}
    found: set[str] = set()
    skipped: list[tuple[str, str]] = []
    for mpath in sorted(manifests):
        if mpath.rpartition("/")[2] != _MANIFEST:
            continue
        base = mpath[: -len(_MANIFEST)]
        parts = base.split("/")[:-1]
        if any("/".join(parts[:i]) + "/" in pkg_dirs for i in range(1, len(parts) + 1)):
            continue  # inside a package: its own imports are relative
        try:
            data = tomllib.loads(manifests[mpath].decode("utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError):
            if base:  # the root manifest is reported by the adapter already
                skipped.append((mpath, "malformed"))
            continue
        for cand in (base, base + "src/", *_named_dirs(data, base)):
            if cand in holders and cand not in skip:
                found.add(cand)
    return sorted(found, key=lambda r: (r.count("/"), r)), skipped
