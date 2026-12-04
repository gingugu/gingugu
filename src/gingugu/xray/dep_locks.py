"""X8b: lockfile depth for the dependency scan - what each package resolved to and pulls in.

Pure and checkout-free, like ``dep_scan``. ``locked`` reads lockfile bytes keyed by
repo-relative path (``uv.lock``, ``package-lock.json``, ``pnpm-lock.yaml``,
``go.sum``, at any depth) and returns one ``Locked`` per resolved package, the
project's own root and workspace entries left out. ``versions`` and ``closure``
answer per package name, Python names compared PEP 503-normalised. ``go.sum``
holds versions but no graph, so a Go package's ``deps`` is always empty. A
malformed lockfile locks nothing and never raises.

STUB (X8b tests-first): the contract is pinned by tests/test_xray_deps_locks.py
and tests/test_xray_deps_lock_tool.py; the implementation is owed.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import NamedTuple


class Locked(NamedTuple):
    eco: str  # "python" | "npm" | "go"
    name: str  # as the lockfile spells it
    version: str  # resolved version, peer suffixes like "(react@18.2.0)" stripped
    path: str  # repo-relative lockfile path
    deps: tuple[str, ...] = ()  # names this package depends on, lockfile spelling


LOCKFILES = ("uv.lock", "package-lock.json", "pnpm-lock.yaml", "go.sum")


def locked(files: dict[str, bytes]) -> list[Locked]:
    """Every resolved package the lockfiles hold, in file then lockfile order."""
    raise NotImplementedError("X8b: dep_locks.locked")


def versions(locks: list[Locked], eco: str, name: str) -> list[str]:
    """The distinct versions ``name`` resolved to in ``eco``, sorted; [] when unlocked."""
    raise NotImplementedError("X8b: dep_locks.versions")


def closure(locks: list[Locked], eco: str, name: str) -> set[str]:
    """Every package reachable from ``name`` through ``deps``, itself excluded.

    Cycle-safe. Python names come back PEP 503-normalised; npm and Go names as
    spelled. An unlocked name, or any Go name, has an empty closure.
    """
    raise NotImplementedError("X8b: dep_locks.closure")


def depth(locks: list[Locked], eco: str, roots: Iterable[str], name: str) -> int | None:
    """Shortest hop count through ``deps`` from any of ``roots`` to ``name``.

    0 when ``name`` is itself a root; None when no root reaches it, when it is
    unlocked, or for Go (``go.sum`` has no graph). Breadth-first and cycle-safe;
    Python names compared PEP 503-normalised.
    """
    raise NotImplementedError("X8b: dep_locks.depth")
