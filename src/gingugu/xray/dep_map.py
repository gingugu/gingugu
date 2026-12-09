"""X8d: the import map - which third-party packages each source file names.

Reading every file's imports was most of a ``deps`` call, so each file's raw
import packages are cached per file by the fact cache the env and table maps use
(plumbing: ``file_facts``). Only language-level facts are cached: what is local
(a module beside the file, the repo's own Go module) depends on the whole file
list and the manifests, so ``imports`` decides it after loading, never in the cache.

A package is stored with its mention order in the file, not a line number (the
spec scanner gives names only). Client side only; the cache is a hint, read as
untrusted input, and a malformed entry is dropped and re-scanned.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from . import dep_imports, dep_manifests, dep_scan, docs_map, file_facts, scan

MAX_FILE_BYTES = (
    1_000_000  # a source past this is skipped; the shared reader scans its first 256 KB
)
MAX_NAMES = 5000  # per file, packages
MAX_NAME = 300
SCAN_VERSION = 2  # 2: names checked on scan, the self marker no longer the path
SELF = "file"  # the 'self' key's one fact: the file's own entry, whatever its name


class ImportMap(NamedTuple):
    files: tuple[str, ...]  # every source the map read, in order
    raw: file_facts.Refs  # package -> [(file, mention order)], local or not
    complete: bool = True  # False: the budget ran out before every file was read


def enabled() -> bool:
    return os.environ.get("MEMORY_XRAY_DEPS", "on").lower() not in ("0", "off", "false")


def _valid(name: object) -> bool:
    return (
        isinstance(name, str)
        and 0 < len(name) <= MAX_NAME
        and name.isprintable()
        and not any(c.isspace() for c in name)
    )


def _kind(rel: str) -> str | None:
    return "code" if rel.endswith(dep_imports.EXTENSIONS) else None


def _scan(rel: str, text: str) -> tuple:
    lang = dep_imports.lang_of(rel) or ""
    seen: dict[str, None] = {}
    for spec in dep_imports.specs(rel, text.encode("utf-8", errors="replace")):
        pkg = dep_scan.import_package(lang, spec)
        if pkg is not None and _valid(pkg):  # a fresh scan holds the cached scan's rule
            seen[pkg] = None
    return ([(p, i) for i, p in enumerate(seen, 1)], [(SELF, 1)])


def _spec() -> file_facts.Spec:
    return file_facts.Spec(
        ("imports", "self"), "xray-deps", _kind, _scan, _valid, MAX_FILE_BYTES, MAX_NAMES,
        SCAN_VERSION,
    )  # fmt: skip


def read(root: Path, state_dir: Path, *, budget_s: float | None = None) -> ImportMap:
    """The import map for the checkout at ``root``, from the cache where it holds."""
    (raw, own), complete, _ = file_facts.read(root, state_dir, _spec(), budget_s=budget_s)
    files = sorted({rel for locs in own.values() for rel, _ in locs})
    return ImportMap(tuple(files), raw, complete)


def py_names(files) -> dict[str, set[str]]:
    """directory -> the module names that live in it (files and packages)."""
    names: dict[str, set[str]] = {}
    for rel in files:
        if not rel.endswith(".py"):
            continue
        parts = PurePosixPath(rel).parts
        for i, part in enumerate(parts):
            parent = "/".join(parts[:i])
            stem = part[:-3] if i == len(parts) - 1 else part
            if stem != "__init__":
                names.setdefault(parent, set()).add(stem)
    return names


def local_names(rel: str, names: dict[str, set[str]]) -> set[str]:
    """What ``rel`` can import without a package: the repo root, ``src/`` and every
    folder from its own up (a script beside its helper, a source root below the root)."""
    out = set(names.get("", ())) | set(names.get("src", ()))
    parts = PurePosixPath(rel).parts[:-1]
    for i in range(1, len(parts) + 1):
        out |= names.get("/".join(parts[:i]), set())
    return out


def go_modules(manifests: dict[str, bytes]) -> list[str]:
    out = []
    for rel, data in manifests.items():
        if rel.rsplit("/", 1)[-1] == "go.mod":
            mod = dep_manifests.module_path(data.decode("utf-8", errors="replace"))
            if mod:
                out.append(mod)
    return out


def third_party(
    m: ImportMap, manifests: dict[str, bytes], only: str | None = None
) -> dict[str, list[tuple]]:
    """file -> [(lang, package)], third-party only, each once, in order of mention."""
    py, mods = py_names(m.files), go_modules(manifests)
    per_file: dict[str, list[tuple[int, str]]] = {}
    for pkg, locs in m.raw.items():
        for rel, order in locs:
            if only is None or rel == only:
                per_file.setdefault(rel, []).append((order, pkg))
    out: dict[str, list[tuple]] = {}
    for rel in sorted(per_file):
        lang = dep_imports.lang_of(rel) or ""
        local_py = local_names(rel, py) if lang == "python" else set()
        found = []
        for _, pkg in sorted(per_file[rel]):
            if lang == "python" and pkg in local_py:
                continue
            if lang == "go" and any(pkg == x or pkg.startswith(x + "/") for x in mods):
                continue  # the repo's own module
            found.append((lang, pkg))
        if found:
            out[rel] = found
    return out


def listing(root: Path) -> tuple[str, ...]:
    """The checkout's source files by ``git ls-files`` alone, nothing read: enough
    to tell a local module from a package."""
    proc = scan.git(
        root, "ls-files", "-z", "--cached", "--others", "--exclude-standard",
        timeout=file_facts.GIT_TIMEOUT_S,
    )  # fmt: skip
    if proc.returncode != 0:
        raise scan.XrayError("git ls-files failed")
    return tuple(n for n in docs_map._names(proc) if _kind(n))[: file_facts.MAX_FILES]


def of_file(root: Path, rel: str) -> ImportMap:
    """The map of one file: the listing, and only ``rel`` read (a hook's first read
    of a file must not scan the repo)."""
    full = docs_map._inside(root, rel)
    raw: file_facts.Refs = {}
    if full is not None and _kind(rel) and full.stat().st_size <= MAX_FILE_BYTES:
        for pkg, order in _scan(rel, docs_map._read_text(full))[0]:
            raw.setdefault(pkg, []).append((rel, order))
    return ImportMap(listing(root), raw)
