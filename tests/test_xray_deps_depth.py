"""X8b: depth - how far a locked package sits from the packages the project declares.

``dep_locks.depth`` is the shortest hop count through the lock graph from any of
the given roots to a package: 0 for a root itself, None when the package is not
reachable (or not locked, or Go, whose ``go.sum`` carries no graph). In
``code_xray deps`` every row carries ``depth``: 0 for a declared, locked package;
the shortest hops from its ``via`` packages for an undeclared one the lock
provides; None without a lock graph. The text names the depth only past 1, so a
package one hop down reads as it did before.
"""

from __future__ import annotations

import json

from gingugu_xray import dep_locks, dep_tool

from tests.test_xray_deps_lock_tool import FILES
from tests.test_xray_deps_locks import GO_SUM, PACKAGE_LOCK, UV_LOCK
from tests.test_xray_deps_tool import FILES as X8A_FILES
from tests.test_xray_edit_hook import _repo


def _uv():
    return dep_locks.locked({"uv.lock": UV_LOCK.encode()})


def test_depth_counts_the_shortest_hops_from_a_root():
    locks = _uv()
    roots = {"requests", "typer"}
    assert dep_locks.depth(locks, "python", roots, "typer") == 0
    assert dep_locks.depth(locks, "python", roots, "certifi") == 1
    assert dep_locks.depth(locks, "python", roots, "rich") == 1
    assert dep_locks.depth(locks, "python", roots, "markdown-it-py") == 2
    assert dep_locks.depth(locks, "python", roots, "mdurl") == 3


def test_depth_takes_the_nearest_root():
    locks = _uv()
    assert dep_locks.depth(locks, "python", {"typer"}, "mdurl") == 3
    assert dep_locks.depth(locks, "python", {"typer", "rich"}, "mdurl") == 2


def test_depth_compares_python_names_normalised():
    locks = _uv()
    assert dep_locks.depth(locks, "python", {"Typer"}, "Markdown_It.Py") == 2


def test_depth_is_none_when_unreachable_or_unlocked():
    locks = _uv()
    assert dep_locks.depth(locks, "python", {"requests"}, "rich") is None
    assert dep_locks.depth(locks, "python", {"typer"}, "not-locked") is None
    assert dep_locks.depth(locks, "python", set(), "rich") is None


def test_depth_in_npm():
    locks = dep_locks.locked({"ui/package-lock.json": json.dumps(PACKAGE_LOCK).encode()})
    assert dep_locks.depth(locks, "npm", {"react"}, "react") == 0
    assert dep_locks.depth(locks, "npm", {"react"}, "scheduler") == 1


def test_go_has_no_depth():
    locks = dep_locks.locked({"go.sum": GO_SUM.encode()})
    assert (
        dep_locks.depth(locks, "go", {"github.com/gin-gonic/gin"}, "github.com/gin-gonic/gin")
        is None
    )


def test_depth_terminates_on_a_cycle():
    cyc = (
        '[[package]]\nname = "a"\nversion = "1"\nsource = { registry = "x" }\n'
        'dependencies = [{ name = "b" }]\n\n'
        '[[package]]\nname = "b"\nversion = "2"\nsource = { registry = "x" }\n'
        'dependencies = [{ name = "a" }]\n'
    )
    locks = dep_locks.locked({"uv.lock": cyc.encode()})
    assert dep_locks.depth(locks, "python", {"a"}, "b") == 1
    assert dep_locks.depth(locks, "python", {"a"}, "c") is None


def _rows(path, env_files):
    out = dep_tool.answer(str(_repo(path, env_files)))
    return out, {(r["ecosystem"], r["name"]): r for r in out["packages"]}


def test_rows_carry_depth(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    _, rows = _rows(tmp_path, FILES)
    assert rows[("python", "requests")].get("depth") == 0
    assert rows[("python", "rich")].get("depth") == 1
    assert rows[("npm", "react")].get("depth") == 0
    assert rows[("npm", "scheduler")].get("depth") == 1
    gin = rows[("go", "github.com/gin-gonic/gin")]
    assert "depth" in gin and gin["depth"] is None


def test_a_deep_undeclared_import_names_its_depth(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    files = {**FILES, "app/md.py": "import mdurl\n"}
    out, rows = _rows(tmp_path, files)
    md = rows[("python", "mdurl")]
    assert md["flag"] == "not declared"
    assert md.get("via") == ["typer"]
    assert md.get("depth") == 3
    assert "- mdurl@" in out["text"]
    assert "locked via typer at depth 3" in out["text"]
    # one hop down reads as before: no depth in the text
    assert "- rich@13.7.1: not declared (locked via typer, imported by 1 file)" in out["text"]


def test_without_a_lockfile_depth_is_none(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    _, rows = _rows(tmp_path, X8A_FILES)
    for r in rows.values():
        assert "depth" in r and r["depth"] is None
