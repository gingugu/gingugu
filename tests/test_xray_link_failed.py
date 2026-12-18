"""A language whose symbol linking fails must say so in every answer built on it.

Found 2026-12-18 on the held-out corpus: a recursion in the TS linker on dify was
caught by ``symbols_guard.contained``, which logs and returns an empty graph. The
log is invisible through the MCP tool, so ``surface``, ``unused`` and ``callers``
answered from a call graph missing ~9k TS definitions and called themselves
complete. A silent zero is the failure X-ray exists to prevent.

Contract: ``Symbols.failed`` names each language whose linking raised (merged
across languages, carried through the JSON cache). Every symbol-based answer then
carries ``"link_failed": [<lang>, ...]``, is ``complete: False``, and its text
says which language's call graph is missing. A clean run carries no such key.
"""

from __future__ import annotations

import pytest

from gingugu.xray import callers_tool, surface_tool, symbols_model, unused_tool
from gingugu.xray.lang import ts_symbols
from gingugu.xray.lang.symbols_guard import contained
from tests.test_xray_edit_hook import _repo

FILES = {
    "app/__init__.py": "",
    "app/main.py": (
        "import subprocess\n"
        "def run():\n    subprocess.run(['ls'])\n"
        "def _unused():\n    pass\n"
        "if __name__ == '__main__':\n    run()\n"
    ),
    "web/server.ts": (
        "import express from 'express';\n"
        "const app = express();\n"
        "function handler(req: unknown, res: unknown) { return 1; }\n"
        "app.get('/x', handler);\n"
    ),
    "package.json": '{"name": "w", "dependencies": {"express": "4"}}\n',
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setenv("GINGUGU_CACHE_DIR", str(tmp_path / "cache"))


@pytest.fixture
def broken_ts(monkeypatch):
    def boom(*_args, **_kwargs):
        raise RecursionError("maximum recursion depth exceeded")

    monkeypatch.setattr(ts_symbols, "link", boom)


def test_contained_names_the_language_that_failed():
    def boom():
        raise RecursionError("deep")

    assert contained("typescript", boom).failed == ("typescript",)


def test_failed_survives_merge_and_the_json_cache():
    a = symbols_model.Symbols(failed=("typescript",))
    b = symbols_model.Symbols(failed=("go",))
    from gingugu.xray import symbols

    merged = symbols.merge(a, b)
    assert sorted(merged.failed) == ["go", "typescript"]
    again = symbols_model.from_json(symbols_model.to_json(merged))
    assert sorted(again.failed) == ["go", "typescript"]


def test_surface_says_the_ts_call_graph_is_missing(tmp_path, env, broken_ts):
    out = surface_tool.answer(str(_repo(tmp_path, FILES)), None, 50)
    assert out["link_failed"] == ["typescript"]
    assert out["complete"] is False
    assert "typescript" in out["text"] and "failed" in out["text"]


def test_unused_says_the_ts_call_graph_is_missing(tmp_path, env, broken_ts):
    out = unused_tool.answer(str(_repo(tmp_path, FILES)), None, 50)
    assert out["link_failed"] == ["typescript"]
    assert out["complete"] is False
    assert "typescript" in out["text"] and "failed" in out["text"]


def test_callers_says_the_ts_call_graph_is_missing(tmp_path, env, broken_ts):
    out = callers_tool.answer(str(_repo(tmp_path, FILES)), ["web/server.ts"], "handler")
    assert out["link_failed"] == ["typescript"]
    assert out.get("complete") is False


def test_a_clean_run_carries_no_link_failed_key(tmp_path, env):
    repo = str(_repo(tmp_path, FILES))
    for out in (surface_tool.answer(repo, None, 50), unused_tool.answer(repo, None, 50)):
        assert "link_failed" not in out
