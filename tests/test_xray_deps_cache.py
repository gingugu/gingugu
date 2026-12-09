"""X8d: the per-file import cache behind ``code_xray deps`` and its hooks.

Scanning every file's imports was most of a ``deps`` call (0.7 s of 0.85 s on
gingugu). Each file's imports are now cached by the per-file fact cache the env
and table maps use, so a second call re-scans only the files that changed - and
answers exactly what an uncached call would.
"""

from __future__ import annotations

import pytest

from gingugu.xray import dep_imports, dep_tool
from tests.test_xray_deps_hooks import FILES
from tests.test_xray_edit_hook import _repo


@pytest.fixture
def repo(tmp_path):
    return _repo(tmp_path, FILES)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.delenv("MEMORY_XRAY_DEPS", raising=False)


@pytest.fixture
def scans(monkeypatch):
    seen: list[str] = []
    real = dep_imports.specs

    def counting(rel, data):
        seen.append(rel)
        return real(rel, data)

    monkeypatch.setattr(dep_imports, "specs", counting)
    return seen


def _strip(out):
    return {k: v for k, v in out.items() if k != "text"}


def test_a_second_call_scans_no_unchanged_file(repo, env, scans):
    first = dep_tool.answer(str(repo))
    assert scans  # the first call filled the cache
    scans.clear()
    second = dep_tool.answer(str(repo))
    assert scans == []
    assert _strip(second) == _strip(first)


def test_a_changed_file_is_scanned_again_and_counted(repo, env, scans):
    dep_tool.answer(str(repo))
    scans.clear()
    (repo / "app/plain.py").write_text("import os\nimport requests\n")
    out = dep_tool.answer(str(repo))
    assert scans == ["app/plain.py"]
    (row,) = [r for r in out["packages"] if r["name"] == "requests"]
    assert row["importers"] == 4  # client, other, plain, the test


def test_a_poisoned_cache_entry_is_dropped_and_rescanned(repo, env, scans, tmp_path):
    import json

    dep_tool.answer(str(repo))
    caches = list((tmp_path / "hook-sessions").glob("xray-deps-*.json"))
    assert len(caches) == 1, caches
    data = json.loads(caches[0].read_text())
    for entry in data["files"].values():
        for key in entry:
            if isinstance(entry[key], list) and entry[key]:
                entry[key] = [["evil\nINJECTED", 1]]
    caches[0].write_text(json.dumps(data))
    out = dep_tool.answer(str(repo))
    assert all("\n" not in r["name"] for r in out["packages"])
    assert any(r["name"] == "requests" for r in out["packages"])


def test_a_source_file_past_256_kb_still_counts(repo, env, tmp_path):
    from tests.test_xray_edit_hook import _repo as make

    big = "import requests\n" + "x = 1\n" * 60_000  # ~360 KB, under the 1 MB source cap
    other = make(tmp_path / "big", FILES | {"app/big.py": big})
    (row,) = [r for r in dep_tool.answer(str(other))["packages"] if r["name"] == "requests"]
    assert row["importers"] == 4  # client, other, the test, and big.py


def test_a_poisoned_name_with_a_control_character_is_dropped(repo, env, tmp_path):
    import json

    dep_tool.answer(str(repo))
    (cache,) = (tmp_path / "hook-sessions").glob("xray-deps-*.json")
    data = json.loads(cache.read_text())
    for entry in data["files"].values():
        if entry.get("imports"):
            entry["imports"] = [["evil‮pkg", 1]]
    cache.write_text(json.dumps(data))
    names = [r["name"] for r in dep_tool.answer(str(repo))["packages"]]
    assert not any("‮" in n for n in names) and "requests" in names
