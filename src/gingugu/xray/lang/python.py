"""Python: parsed with ``ast``, resolved by where each module sits (``resolve``).

Entry points are ``__main__.py``, a ``__main__`` guard, and the targets of the
root ``pyproject.toml``'s scripts and entry points. A target naming a function
(``pkg.cli:main``) is also an X7d ``cli`` entry of the symbol graph.
"""

from __future__ import annotations

import ast
import tomllib
from pathlib import PurePosixPath

from .. import surface_route as sr
from .. import symbols, symbols_walk
from ..manifest_roots import manifest_roots
from ..model import Edge, FileInfo, LangResult
from ..resolve import KIND_RANK, ModuleIndex, infer_roots, resolve_records
from ..resolve_walk import is_main_guard, walk
from ..symbols_model import Entry
from .symbols_guard import contained


def _entry_targets(data: dict) -> dict[str, list[str]]:
    """``pkg.mod:func`` target -> the script names that run it, sorted."""
    project = data.get("project", {})
    pairs: list[tuple[object, object]] = []
    if isinstance(project, dict):
        for table in ("scripts", "gui-scripts"):
            group = project.get(table, {})
            pairs += list(group.items()) if isinstance(group, dict) else []
        groups = project.get("entry-points", {})
        for group in groups.values() if isinstance(groups, dict) else []:
            pairs += list(group.items()) if isinstance(group, dict) else []
    out: dict[str, list[str]] = {}
    for name, t in pairs:
        if isinstance(t, str):
            out.setdefault(t.split("[")[0].strip(), []).append(str(name))
    return {t: sorted(set(names)) for t, names in out.items()}


def _script_entries(targets: dict[str, list[str]], idx: ModuleIndex, defs: dict) -> list[Entry]:
    """``pkg.mod:func`` targets whose function the symbol graph knows: a ``cli``
    entry per script name, the name (what a user types) as its route."""
    out = []
    for target in sorted(targets):
        mod, _, func = target.partition(":")
        path = idx.names.get(mod.strip())
        found = defs.get(path, {}).get(func.strip()) if path else None
        if found is not None and found[0] == "function":
            node = (path, func.strip())
            for name in targets[target]:
                route = sr.clean(name)
                out.append(
                    Entry(path, "project.scripts", "cli", found[1], node[1], (node,), route=route)
                )
    return out


def _scripts(manifests: dict[str, bytes], out: LangResult) -> dict[str, list[str]]:
    data = manifests.get("pyproject.toml")
    if data is None:
        return {}
    try:
        return _entry_targets(tomllib.loads(data.decode("utf-8")))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        out.skipped.append(("pyproject.toml", "malformed"))
        return {}


def _hatch_hooks(manifests: dict[str, bytes]) -> set[str]:
    """Files the root pyproject names as a hatch custom build hook (``path``,
    default ``hatch_build.py``), for ``[tool.hatch.build.hooks.custom]`` and
    ``[tool.hatch.build.targets.<target>.hooks.custom]``."""
    data = manifests.get("pyproject.toml")
    try:
        tool = tomllib.loads(data.decode("utf-8")).get("tool") if data else None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return set()
    build = tool.get("hatch", {}).get("build") if isinstance(tool, dict) else None
    if not isinstance(build, dict) or not isinstance(tool.get("hatch"), dict):
        return set()
    tables = [build.get("hooks")]
    targets = build.get("targets")
    tables += (
        [t.get("hooks") for t in targets.values() if isinstance(t, dict)]
        if isinstance(targets, dict)
        else []
    )
    out: set[str] = set()
    for hooks in tables:
        custom = hooks.get("custom") if isinstance(hooks, dict) else None
        if isinstance(custom, dict):
            path = custom.get("path", "hatch_build.py")
            if isinstance(path, str) and path:
                out.add(PurePosixPath(path).as_posix().removeprefix("./"))
    return out


_ROOT_ENTRIES = frozenset({"setup.py", "noxfile.py"})  # a tool runs them, nothing imports them


def is_test(path: str) -> bool:
    p = PurePosixPath(path)
    return (
        any(
            part in ("tests", "test") or part.startswith("tests_") or part.endswith("_tests")
            for part in p.parts[:-1]
        )
        or (p.name.startswith("test_") and p.name.endswith(".py"))
        or p.name.endswith("_test.py")
        or p.name == "conftest.py"
    )


def _is_rec(rec: object) -> bool:
    """One import record as ``resolve_walk.walk`` writes it, after a JSON round trip."""
    # isinstance before ``in``: a list or dict where a str belongs is unhashable.
    if not isinstance(rec, list) or len(rec) < 3 or not isinstance(rec[1], str):
        return False
    if rec[1] not in KIND_RANK:
        return False
    if rec[0] == "i":
        return len(rec) == 3 and isinstance(rec[2], str)
    return (
        rec[0] == "f"
        and len(rec) == 5
        and _is_int(rec[2])
        and isinstance(rec[3], str)
        and isinstance(rec[4], list)
        and all(isinstance(n, str) for n in rec[4])
    )


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


class PythonAdapter:
    name = "python"
    extensions = (".py",)
    manifests = ("pyproject.toml",)

    def parse(self, rel: str, data: bytes) -> dict:
        """What the bytes alone say: import records, dynamic calls, ``__main__`` guard.

        ``rel`` is unused on purpose: the answer is cached by content, so it may
        not depend on where the file sits."""
        try:
            tree = ast.parse(data)
        except (SyntaxError, ValueError, UnicodeDecodeError, RecursionError):
            return {
                "err": True,
                "main": False,
                "dyn": 0,
                "recs": [],
                "sym": symbols_walk.walk(ast.parse("")),
            }
        recs, dynamic = walk(tree)
        return {
            "err": False,
            "main": is_main_guard(tree),
            "dyn": dynamic,
            "recs": recs,
            "sym": symbols_walk.walk(tree),
        }

    @staticmethod
    def valid(raw: object) -> bool:
        """Whether ``raw`` has exactly the shape ``parse`` returns (a cache is untrusted)."""
        return (
            isinstance(raw, dict)
            and set(raw) == {"err", "main", "dyn", "recs", "sym"}
            and isinstance(raw["err"], bool)
            and isinstance(raw["main"], bool)
            and _is_int(raw["dyn"])
            and isinstance(raw["recs"], list)
            and all(_is_rec(r) for r in raw["recs"])
            and symbols_walk.valid(raw["sym"])
        )

    def extract(self, sources: dict[str, bytes], manifests: dict[str, bytes]) -> LangResult:
        return self.link({rel: self.parse(rel, data) for rel, data in sources.items()}, manifests)

    def link(self, raws: dict[str, dict], manifests: dict[str, bytes]) -> LangResult:
        out = LangResult()
        paths = list(raws)
        declared, skipped = manifest_roots(manifests, paths, infer_roots(paths))
        out.skipped.extend(skipped)
        idx = ModuleIndex(paths, extra_roots=tuple(declared))
        targets = _scripts(manifests, out)
        mods = {t.split(":")[0].strip() for t in targets}
        script_files = {idx.names[m] for m in mods if m in idx.names}
        script_files |= _hatch_hooks(manifests) | _ROOT_ENTRIES
        for rel, raw in raws.items():
            is_entry = rel in script_files or PurePosixPath(rel).name == "__main__.py"
            if raw["err"]:
                out.parse_errors.append(rel)
                out.files.append(FileInfo(rel, is_test(rel), is_entry, self.name))
                continue
            res = resolve_records(raw["recs"], raw["dyn"], rel, idx)
            out.unresolved += res.unresolved
            out.dynamic += res.dynamic
            out.external += res.external
            out.edges.extend(Edge(rel, dst, k, c, i) for dst, (k, c, i) in res.edges.items())
            entry = is_entry or raw["main"]
            out.files.append(FileInfo(rel, is_test(rel), entry, self.name))
        syms = {rel: raw["sym"] for rel, raw in raws.items()}
        out.symbols = contained(self.name, symbols.link, syms, idx)
        out.symbols.entries += _script_entries(targets, idx, out.symbols.defs)
        return out


ADAPTER = PythonAdapter()
