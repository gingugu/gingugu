"""Import resolution: turn ``import`` statements into edges between repo files.

Resolution is purely path-based. Module names are derived from where a file
sits (``pkg/__init__.py`` is ``pkg``), from the repo root, ``src/`` or an
inferred source root such as ``api/``, never by importing anything, so the
analysed repo's code is only ever parsed. Directories without ``__init__.py``
still form packages (PEP 420), which is why names come from paths and not from
looking for initializers.

An edge's *certainty* records how sure we are that the import really targets
that file. ``from pkg import name`` may bind a submodule or merely a name
defined in ``pkg/__init__.py``; we cannot tell without executing, so the
submodule edge is a candidate (``certain=False``) and the package edge is not.
"""

from __future__ import annotations

import ast
import bisect
from collections import ChainMap
from dataclasses import dataclass, field

from .resolve_walk import walk

# Most binding first: an import that runs at module load beats one that might.
KIND_RANK = {"module": 0, "conditional": 1, "lazy": 2, "type_checking": 3}
_SOURCE_ROOTS = ("src/", "")
MAX_OVERLAYS = 4096  # script-directory views kept


def infer_roots(paths: list[str]) -> list[str]:
    """Directories a service runs from: 1-2 levels deep, outside any package, and
    directly holding a regular package. ``api/`` with ``api/core/__init__.py`` is
    one; ``src/`` is already explicit. Pure path logic, deterministic."""
    pkg_dirs = {p.rpartition("/")[0] + "/" for p in paths if p.rpartition("/")[2] == "__init__.py"}
    found = set()
    for d in pkg_dirs:
        root = d.rpartition("/")[0].rpartition("/")[0]  # the dir holding the package
        root = root + "/" if root else ""
        depth = root.count("/")
        if not 1 <= depth <= 2 or root == "src/":
            continue
        parts = root.split("/")[:-1]
        if any("/".join(parts[:i]) + "/" in pkg_dirs for i in range(1, depth + 1)):
            continue  # inside a package: its own imports are relative
        found.add(root)
    return sorted(found, key=lambda r: (r.count("/"), r))


class ModuleIndex:
    """Dotted module name -> repo-relative path, over the source roots.

    Roots are ``src/``, the repo root, then inferred roots (see ``infer_roots``)
    and the manifest-declared ``extra_roots``, in that order, so the global index is
    unchanged when none is inferred. A file under an inferred root imports against
    that root first: ``view`` returns the index with its root ahead of the rest,
    which is how ``from core import x`` in ``api/`` means ``api/core`` and not a
    sibling service's ``core``.
    """

    def __init__(
        self,
        paths: list[str],
        roots: tuple[str, ...] | None = None,
        extra_roots: tuple[str, ...] = (),
        _maps: dict[str, dict[str, str]] | None = None,
    ) -> None:
        self._paths = paths
        inferred = infer_roots(paths) if roots is None else []
        known = {*_SOURCE_ROOTS, *inferred}
        self._inferred = (*inferred, *(r for r in extra_roots if r not in known))
        if roots is not None:
            self._inferred = ()
        self.roots = (*_SOURCE_ROOTS, *self._inferred) if roots is None else roots
        # One name pass per (root, path), shared by this index and all its views.
        self._maps: dict[str, dict[str, str]] = {} if _maps is None else _maps
        self._views: dict[tuple[str, ...], ModuleIndex] = {}
        self._overlays: dict[tuple[tuple[str, ...], str], _Overlay] = {}
        self._sorted: list[str] | None = None
        self._dirs_with_init: set[str] | None = None
        self.names: dict[str, str] = {}
        self._primary: dict[str, str] = {}
        for root in self.roots:  # src/ first: it wins a name collision
            for path, name in self._root_map(root).items():
                self.names.setdefault(name, path)
                self._primary.setdefault(path, name)
        # Directories holding modules are packages even with no __init__.py
        # (PEP 420). They have no file, so they are known names but never edges.
        self.packages = {
            ".".join(n.split(".")[:i]) for n in self.names for i in range(1, n.count(".") + 1)
        }
        self.tops = {n.split(".")[0] for n in self.names}

    def view(self, src_path: str) -> ModuleIndex | _Overlay:
        """The index as seen from ``src_path``: its script directory first (a
        directory with no ``__init__.py``, outside the repo root and ``src/``,
        is on ``sys.path`` for the script it holds), then its deepest inferred
        root, then the rest."""
        under = [r for r in self._inferred if src_path.startswith(r)]
        root = max(under, key=lambda r: r.count("/")) if under else ""
        here = self._script_dir(src_path)
        if not under and not here:
            return self
        order = [root, *[r for r in self.roots if r != root]] if root else list(self.roots)
        key = tuple(order)  # one view per inferred root (a handful), as before
        base: ModuleIndex = self
        if key != self.roots:
            if key not in self._views:
                self._views[key] = ModuleIndex(self._paths, key, _maps=self._maps)
            base = self._views[key]
        if not here or here == root:
            return base  # an inferred root is already first in its own view
        # A script directory is an overlay of its own subtree on that view: a full
        # re-index per directory would cost directories x files (security review F1).
        okey = (key, here)
        if okey not in self._overlays:
            if len(self._overlays) >= MAX_OVERLAYS:
                self._overlays.clear()  # bounded: rebuilding one is cheap
            self._overlays[okey] = _Overlay(base, here, self._subtree(here))
        return self._overlays[okey]

    def _subtree(self, here: str) -> list[str]:
        if self._sorted is None:
            self._sorted = sorted(self._paths)
        start = bisect.bisect_left(self._sorted, here)
        out = []
        for p in self._sorted[start:]:
            if not p.startswith(here):
                break
            out.append(p)
        return out

    def _script_dir(self, src_path: str) -> str:
        d = src_path.rpartition("/")[0]
        if not d or d + "/" == "src/":
            return ""
        d += "/"
        if self._dirs_with_init is None:
            self._dirs_with_init = {
                p.rpartition("/")[0] + "/" for p in self._paths if p.endswith("/__init__.py")
            }
        return "" if d in self._dirs_with_init else d

    def _root_map(self, root: str) -> dict[str, str]:
        """path -> dotted name for every path under ``root``, computed once."""
        if root not in self._maps:
            out = {}
            for path in self._paths:
                name = self._name(path, root)
                if name is not None:
                    out[path] = name
            self._maps[root] = out
        return self._maps[root]

    @staticmethod
    def _name(path: str, root: str) -> str | None:
        if not path.startswith(root):
            return None
        parts = path[len(root) : -3].split("/")
        if parts[-1] == "__init__":
            parts.pop()
        return ".".join(parts) if parts else None

    def package_of(self, path: str) -> str:
        name = self._primary.get(path, "")
        if path.rpartition("/")[2] == "__init__.py":
            return name
        return name.rpartition(".")[0]

    def prefixes(self, name: str) -> list[tuple[str, bool]]:
        """Existing files for ``name`` and its parents, flagged True for ``name`` itself."""
        parts = name.split(".")
        out = []
        for i in range(len(parts)):
            path = self.names.get(".".join(parts[: i + 1]))
            if path is not None:
                out.append((path, i == len(parts) - 1))
        return out


class _Union:
    """Membership in either of two sets, without building their union."""

    def __init__(self, first, second) -> None:
        self.first, self.second = first, second

    def __contains__(self, item: object) -> bool:
        return item in self.first or item in self.second


class _Overlay:
    """A script directory's view: its own subtree, rooted at the directory, ahead
    of the shared index - what ``ModuleIndex(paths, (here, *roots))`` answered,
    at the cost of the subtree instead of every path."""

    def __init__(self, base: ModuleIndex, here: str, subtree: list[str]) -> None:
        self.base = base
        self.own = ModuleIndex(subtree, (here,))
        self._own_paths = set(subtree)
        self.names = ChainMap(self.own.names, base.names)
        self.packages = _Union(self.own.packages, base.packages)
        self.tops = _Union(self.own.tops, base.tops)

    def view(self, src_path: str) -> _Overlay:
        return self

    def package_of(self, path: str) -> str:
        return (self.own if path in self._own_paths else self.base).package_of(path)

    def prefixes(self, name: str) -> list[tuple[str, bool]]:
        return ModuleIndex.prefixes(self, name)  # type: ignore[arg-type]


@dataclass
class FileResult:
    edges: dict[str, tuple[str, bool, bool]] = field(
        default_factory=dict
    )  # dst -> (kind, certain, implicit)
    unresolved: int = 0
    dynamic: int = 0
    external: int = 0

    def add(self, dst: str, kind: str, certain: bool, implicit: bool = False) -> None:
        # Keep one real occurrence, never fields mixed from two: certain beats
        # candidate, then explicit beats implicit, then the most binding kind.
        old = self.edges.get(dst)
        new = (kind, certain, implicit)
        if old is None or self._key(new) < self._key(old):
            self.edges[dst] = new

    @staticmethod
    def _key(e: tuple[str, bool, bool]) -> tuple[bool, bool, int]:
        return (not e[1], e[2], KIND_RANK[e[0]])


def _absolute(name: str, idx: ModuleIndex, kind: str, res: FileResult) -> None:
    if name.split(".")[0] not in idx.tops:
        res.external += 1
        return
    for dst, explicit in idx.prefixes(name):
        res.add(dst, kind, True, not explicit)
    if name not in idx.names and name not in idx.packages:
        res.unresolved += 1


def _from_base(level: int, module: str, src: str, idx: ModuleIndex) -> str | None:
    """Dotted base module of a ``from`` import, or None when it climbs past the root."""
    if level == 0:
        return module
    pkg = idx.package_of(src)
    parts = pkg.split(".") if pkg else []
    up = level - 1
    if up >= len(parts):  # no package at all, or climbing past the top one
        return None
    parts = parts[: len(parts) - up] + (module.split(".") if module else [])
    return ".".join(parts)


def _resolve_from(rec: list, src: str, idx: ModuleIndex, res: FileResult) -> None:
    kind, level, module, names = rec[1], rec[2], rec[3], rec[4]
    base = _from_base(level, module, src, idx)
    if base is None:
        res.unresolved += 1
        return
    if level == 0 and base.split(".")[0] not in idx.tops:
        res.external += 1
        return
    cands = [f"{base}.{a}" if base else a for a in names]
    # M is only the vehicle when every name is a submodule (each has its own
    # candidate edge); a name living in M, or `*`, makes the edge to M explicit.
    all_submodules = all(c in idx.names for c in cands)
    if base:
        for dst, is_base in idx.prefixes(base):
            res.add(dst, kind, True, not is_base or all_submodules)
        if base not in idx.names and base not in idx.packages:
            res.unresolved += 1
    for cand in cands:
        if cand in idx.names:
            res.add(idx.names[cand], kind, False)


def resolve_records(recs: list[list], dynamic: int, src: str, idx: ModuleIndex) -> FileResult:
    """Apply a file's import records (``resolve_walk.walk``) to the module index."""
    idx = idx.view(src)
    res = FileResult()
    res.dynamic = dynamic
    for rec in recs:
        if rec[0] == "i":
            _absolute(rec[2], idx, rec[1], res)
        else:
            _resolve_from(rec, src, idx, res)
    res.edges.pop(src, None)
    return res


def file_edges(tree: ast.Module, src: str, idx: ModuleIndex) -> FileResult:
    """Walk one parsed file, tracking how each import is reached."""
    return resolve_records(*walk(tree), src, idx)
