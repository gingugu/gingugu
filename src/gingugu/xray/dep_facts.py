"""X8d: what ``dep_tool`` and the dependency hooks share - the switch, the source test,
the lock spelling of a package, and the manifests and lockfiles of a checkout.

Kept apart from ``dep_tool`` so a hook can use it without importing the tool (whose
imports reach back into the read hook).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from . import dep_locks, dep_scan
from .env_hook import _is_test
from .scan import is_manifest, read_sources

MAX_FILE_BYTES = 1_000_000
MAX_LOCK_BYTES = 16_000_000  # X8b: a lockfile has its own cap; package-lock.json runs to MBs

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


def _lock_name(eco: str, name: str, idx: dep_locks.Index) -> str:
    """The lockfile's spelling of a row: a Go import path climbs to its module, a
    Python import name to its distribution."""
    if eco == "python":
        norm = dep_scan.normalize(name)
        return dep_scan.ALIASES.get(norm, norm) if not idx.versions(eco, norm) else norm
    while eco == "go" and "/" in name and not idx.versions(eco, name):
        name = name.rsplit("/", 1)[0]
    return name


CLIP = 64  # characters of a version or constraint a hook shows


def clip(text: str) -> str:
    """A version or constraint as a hook shows it: quoted, at most ``CLIP`` characters."""
    from .hook_common import _show

    return _show(text if len(text) <= CLIP else text[: CLIP - 3] + "...")


def read_for_hook(repo: Path, lock_cap: int) -> tuple[dict, dict] | None:
    """``_read`` for a hook: None when a lockfile is past ``lock_cap``, so a hook stays
    quiet rather than parse megabytes per call or claim 'in no lockfile' wrongly."""
    _, found, _ = read_sources(repo, MAX_FILE_BYTES, (), dep_scan.MANIFESTS)
    _, locks, skipped = read_sources(repo, lock_cap, (), dep_locks.LOCKFILES, lock_cap)
    if any(is_manifest(p, dep_locks.LOCKFILES) for p, _ in skipped):
        return None
    manifests = {p: b for p, b in found.items() if is_manifest(p, dep_scan.MANIFESTS)}
    return manifests, {p: b for p, b in locks.items() if is_manifest(p, dep_locks.LOCKFILES)}


def _read(repo: Path) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """Manifests and lockfiles of the checkout's own file list (git-tracked, not
    ignored); a lockfile has its own, larger size cap. Sources come from ``dep_map``."""
    _, found, _ = read_sources(repo, MAX_FILE_BYTES, (), dep_scan.MANIFESTS)
    _, locks, _ = read_sources(repo, MAX_LOCK_BYTES, (), dep_locks.LOCKFILES, MAX_LOCK_BYTES)
    manifests = {p: b for p, b in found.items() if is_manifest(p, dep_scan.MANIFESTS)}
    return manifests, {p: b for p, b in locks.items() if is_manifest(p, dep_locks.LOCKFILES)}
