"""Self-test U1-U3: ``code_xray action="unused"`` - definitions nothing calls.

The 2026-12-17 dead-code scan had to build this outside X-ray (bench/xray): walk
the symbol graph for definitions with no non-test caller, then grep every name,
because the call graph is a lower bound - a function passed as a value, put in a
dispatch dict or called by a library has no call edge. ``unused`` does both.

``xray.unused_tool.answer(path, files=None, limit=50, offset=0)`` reads the
symbol graph (as ``callers`` does) and, for every definition outside test files,
skipping dunders, decorated definitions (a decorator registers them: counted in
``totals.decorated``) and entry-point handlers:

- a non-test caller -> not listed;
- otherwise count the name's word-bounded text occurrences in tracked code files
  (the extensions X-ray parses), split test / non-test by ``lang.is_test``, minus
  the definition's own occurrence. Then:
    * code refs > 0 -> referenced by name (a value use, dispatch, a string):
      not listed, counted in ``totals.referenced_by_name``;
    * no code refs, test refs or test callers -> label "tests only";
    * nothing at all -> "dead", except a public method (kind "method", no leading
      ``_``), which a protocol or a library may call -> "maybe external".

Rows: ``path``, ``symbol``, ``kind``, ``line``, ``label``, ``test_callers``,
``text_refs`` (``{"code": n, "tests": n}``). Ordered dead, tests only, maybe
external, then path and line; paged by limit (max 200) / offset; ``files``
restricts to definitions in those files. ``totals`` counts every label plus
``referenced_by_name`` and ``decorated``; ``text`` and ``caveat`` as every action.
Wired into the stdio handler, the proxy (answered locally) and ``gingugu xray unused``.
"""

from __future__ import annotations

import pytest
from gingugu_xray import unused_tool

from tests.test_xray_edit_hook import _repo

FILES = {
    "app/__init__.py": "",
    "app/main.py": (
        "from app.svc import Svc, used\n\n"
        "def main():\n    used()\n    Svc().run()\n\n"
        "if __name__ == '__main__':\n    main()\n"
    ),
    "app/svc.py": (
        "def register(f):\n    return f\n\n"
        "def used():\n    return helper_by_name\n\n"
        "def helper_by_name():\n    pass\n\n"
        "def _dead():\n    pass\n\n"
        "def only_tested():\n    pass\n\n"
        "class Svc:\n"
        "    def __init__(self):\n        pass\n"
        "    def run(self):\n        self._go()\n"
        "    def _go(self):\n        pass\n"
        "    def _orphan(self):\n        pass\n"
        "    def subscribe(self, fn):\n        pass\n\n"
        "@register\ndef hooked():\n    pass\n"
    ),
    "tests/test_svc.py": ("from app.svc import only_tested\n\ndef test_x():\n    only_tested()\n"),
}


@pytest.fixture
def out(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    return unused_tool.answer(str(_repo(tmp_path, FILES)), None, 200)


def _labels(out) -> dict[str, str]:
    return {f"{r['path']}::{r['symbol']}": r["label"] for r in out["unused"]}


def test_labels(out):
    assert _labels(out) == {
        "app/svc.py::_dead": "dead",
        "app/svc.py::Svc._orphan": "dead",
        "app/svc.py::only_tested": "tests only",
        "app/svc.py::Svc.subscribe": "maybe external",
    }


def test_rows_carry_their_evidence_and_order(out):
    rows = out["unused"]
    assert [r["label"] for r in rows] == ["dead", "dead", "tests only", "maybe external"]
    tested = next(r for r in rows if r["symbol"] == "only_tested")
    assert tested["test_callers"] == 1 and tested["text_refs"] == {"code": 0, "tests": 2}
    assert tested["kind"] == "function" and tested["line"] >= 1


def test_totals_count_what_is_not_listed(out):
    t = out["totals"]
    assert (t["dead"], t["tests only"], t["maybe external"]) == (2, 1, 1)
    assert t["decorated"] == 1  # hooked
    assert t["referenced_by_name"] >= 1  # helper_by_name, register
    assert "unused" in out["text"].lower() and out["caveat"]


def test_files_and_paging(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    repo = str(_repo(tmp_path, FILES))
    assert unused_tool.answer(repo, "app/main.py", 200)["unused"] == []
    page = unused_tool.answer(repo, None, 1, 1)["unused"]
    assert [r["symbol"] for r in page] == ["Svc._orphan"]


def test_the_action_is_wired_everywhere():
    from gingugu_xray import cli as xray_cli

    from gingugu import proxy_xray
    from gingugu.handlers import xray as handler

    assert "unused" in handler._ACTIONS and "importers" in handler._ACTIONS
    assert "unused" in unused_tool.ACTIONS
    assert any(t is unused_tool for t in proxy_xray._FILE_TOOLS)
    assert "importers" in proxy_xray._LOCAL
    assert xray_cli.main(["unused", "--help"]) == 0


def test_a_subclass_of_a_library_class_is_maybe_external(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    files = {
        "hook.py": (
            "from hatchling.builders.hooks.plugin.interface import BuildHookInterface\n"
            "class PluginHook(BuildHookInterface):\n"
            "    def _helper(self):\n        pass\n"
            "class Local:\n    pass\n"
            "class Mine(Local):\n    def _private(self):\n        pass\n"
        ),
    }
    out = unused_tool.answer(str(_repo(tmp_path, files)), None, 200)
    labels = {r["symbol"]: r["label"] for r in out["unused"]}
    assert labels["PluginHook"] == "maybe external"
    assert labels["PluginHook._helper"] == "dead"  # a private helper is ours, base or not
    assert labels["Mine._private"] == "dead"  # its base is ours: no library calls it
