"""X-ray reaches the rest of gingugu through one module, ``xray/host.py``.

X-ray is a gingugu add-on headed for its own repository. That move is a rename
only while every other X-ray module imports nothing from outside the package, so
this test fails on the first import that would have to be untangled later.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import gingugu
from gingugu.xray import host

XRAY = Path(gingugu.__file__).parent / "xray"
DOOR = XRAY / "host.py"


def _leaks(path: Path) -> list[str]:
    """Imports in ``path`` that name something outside the X-ray package."""
    depth = len(path.relative_to(XRAY).parts)  # dots that still land inside xray/
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level > depth:
                found.append(f"{path.name}:{node.lineno} from {'.' * node.level}{module}")
            elif node.level == 0 and _outside(module):
                found.append(f"{path.name}:{node.lineno} from {module}")
        elif isinstance(node, ast.Import):
            found += [
                f"{path.name}:{node.lineno} import {a.name}" for a in node.names if _outside(a.name)
            ]
    return found


def _outside(module: str) -> bool:
    if module != "gingugu" and not module.startswith("gingugu."):
        return False
    return module != "gingugu.xray" and not module.startswith("gingugu.xray.")


def test_only_the_host_module_imports_from_outside_xray():
    leaks = [leak for p in sorted(XRAY.rglob("*.py")) if p != DOOR for leak in _leaks(p)]
    assert leaks == []


def test_the_host_supplies_gingugu_state_beside_the_memory_db(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "memories.db"))
    assert host.state_dir() == tmp_path / "hook-sessions"


def test_the_host_names_the_running_gingugu():
    assert host.version() == gingugu.__version__


def test_without_a_host_xray_keeps_its_own_state_and_asks_no_brain(tmp_path, monkeypatch):
    monkeypatch.setattr(host, "_load", lambda: None)
    monkeypatch.setenv("GINGUGU_XRAY_STATE", str(tmp_path))
    assert host.state_dir() == tmp_path / "xray-state"  # never the folder it was given
    assert host.namespace(tmp_path) == tmp_path.name
    assert host.scar_hits(tmp_path, "x", "core.py") == []
    assert host.can_read("any") is True
    host.require_write("any", "this namespace's X-ray")  # nobody to refuse it


def test_a_relative_state_path_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(host, "_load", lambda: None)
    monkeypatch.setenv("GINGUGU_XRAY_STATE", "state")
    monkeypatch.chdir(tmp_path)
    got = host.state_dir()
    assert got.is_absolute() and tmp_path not in got.parents and got.name == "xray-state"


def test_no_gingugu_installed_is_no_host(monkeypatch):
    def absent():
        raise ModuleNotFoundError("No module named 'gingugu'", name="gingugu")

    monkeypatch.setattr(host, "_import", absent)
    assert host._load() is None


@pytest.mark.parametrize(
    "exc",
    [
        ImportError("cannot import name 'xray_host' from 'gingugu'"),
        ModuleNotFoundError("No module named 'gingugu.xray_host'", name="gingugu.xray_host"),
    ],
)
def test_a_gingugu_that_cannot_supply_its_host_fails_closed(monkeypatch, exc):
    """A broken install must not read as "nobody to refuse": the fence stays shut."""

    def broken():
        raise exc

    monkeypatch.setattr(host, "_import", broken)
    with pytest.raises(ImportError):
        host.can_read("any")
    with pytest.raises(ImportError):
        host.require_write("any", "this namespace's X-ray")


@pytest.mark.parametrize(
    "name", ["state_dir", "version", "namespace", "scar_hits", "can_read", "require_write"]
)
def test_the_gingugu_side_answers_every_question_the_door_asks(name):
    from gingugu import xray_host

    assert callable(getattr(xray_host, name))


@pytest.mark.parametrize("session_id", ["", "abc-123", "../../etc/passwd", "x" * 200, "a b"])
def test_xray_names_a_session_exactly_as_gingugu_does(session_id):
    from gingugu.subagent_hook import safe_session
    from gingugu.xray import util

    assert util.safe_session(session_id) == safe_session(session_id)
