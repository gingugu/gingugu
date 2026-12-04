"""X8b: ``code_xray deps`` with lockfile depth.

With a lockfile in the checkout every row carries the versions it resolved to and
how many packages it pulls in; an undeclared import that the lock still provides
says which declared package brings it ("locked via"). Without a lockfile the rows
are what X8a gave, with empty depth fields. Rows are keyed as in X8a.
"""

from __future__ import annotations

import json

import pytest

from gingugu.xray import dep_tool
from tests.test_xray_deps_locks import GO_SUM, PACKAGE_LOCK, UV_LOCK
from tests.test_xray_deps_tool import FILES as X8A_FILES
from tests.test_xray_edit_hook import _repo

FILES = {
    "pyproject.toml": ('[project]\nname = "app"\ndependencies = ["requests>=2", "typer"]\n'),
    "uv.lock": UV_LOCK,
    "app/__init__.py": "",
    "app/main.py": "import requests\nimport rich\nimport typer\n",
    "ui/package.json": '{"dependencies": {"react": "^18"}, "devDependencies": {"vite": "^5"}}\n',
    "ui/package-lock.json": json.dumps(PACKAGE_LOCK, indent=2),
    "ui/src/App.tsx": "import React from 'react';\nimport { x } from 'scheduler';\n",
    "ui/vite.config.ts": "import { defineConfig } from 'vite';\nexport default defineConfig({});\n",
    "go.mod": ("module example.com/svc\n\ngo 1.22\n\nrequire github.com/gin-gonic/gin v1.9.1\n"),
    "go.sum": GO_SUM,
    "cmd/main.go": (
        'package main\n\nimport (\n\t"github.com/gin-gonic/gin"\n\t"github.com/google/uuid"\n)\n\n'
        "func main() { _ = gin.New(); _ = uuid.New() }\n"
    ),
}


@pytest.fixture
def repo(tmp_path):
    return _repo(tmp_path, FILES)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.delenv("MEMORY_XRAY_DEPS", raising=False)


def _rows(out):
    return {(r["ecosystem"], r["name"]): r for r in out["packages"]}


def test_a_declared_package_carries_its_version_and_what_it_pulls_in(repo, env):
    rows = _rows(dep_tool.answer(str(repo)))
    req = rows[("python", "requests")]
    assert req.get("versions") == ["2.32.3"]
    assert req.get("transitive") == 3  # certifi, idna, urllib3
    assert req.get("via") == []
    assert rows[("python", "typer")].get("transitive") == 6
    react = rows[("npm", "react")]
    assert react.get("versions") == ["18.2.0"]
    assert react.get("transitive") == 3  # loose-envify, scheduler, js-tokens


def test_an_undeclared_import_the_lock_provides_names_who_brings_it(repo, env):
    rows = _rows(dep_tool.answer(str(repo)))
    rich = rows[("python", "rich")]
    assert rich["flag"] == "not declared"  # still a finding: it rides on typer
    assert rich.get("versions") == ["13.7.1"]
    assert rich.get("via") == ["typer"]
    sched = rows[("npm", "scheduler")]
    assert sched["flag"] == "not declared"
    assert sched.get("via") == ["react"]


def test_go_gets_versions_from_go_sum_but_no_depth(repo, env):
    rows = _rows(dep_tool.answer(str(repo)))
    gin = rows[("go", "github.com/gin-gonic/gin")]
    assert gin.get("versions") == ["v1.9.1"]
    assert "transitive" in gin and gin["transitive"] is None  # go.sum has no graph
    uuid = rows[("go", "github.com/google/uuid")]
    assert uuid["flag"] == "not declared"
    assert uuid.get("versions") == ["v1.6.0"]
    assert uuid.get("via") == []


def test_a_build_tool_config_does_not_make_a_dev_dependency_load_bearing(repo, env):
    vite = _rows(dep_tool.answer(str(repo)))[("npm", "vite")]
    assert vite["importers"] == 1  # ui/vite.config.ts
    assert vite["source_importers"] == 0
    assert vite["flag"] is None  # not "dev dependency, imported by source"


def test_totals_count_locked_packages_and_name_the_lockfiles(repo, env):
    t = dep_tool.answer(str(repo))["totals"]
    # python 11 (uv.lock minus the editable root), npm 7 (root, workspace dir and
    # link left out; js-tokens once; fsevents is an edge, not an entry), go 3
    # (modules go.sum holds a build hash for)
    assert t.get("locked") == 21
    assert t.get("lockfiles") == ["go.sum", "ui/package-lock.json", "uv.lock"]


def test_text_shows_versions_depth_and_via(repo, env):
    text = dep_tool.answer(str(repo))["text"]
    assert "21 packages locked in 3 lockfiles." in text
    assert (
        "- requests@2.32.3: declared in pyproject.toml:3, imported by 1 source file, "
        "pulls in 3" in text
    )
    assert "- rich@13.7.1: not declared (locked via typer, imported by 1 file)" in text
    assert "- github.com/gin-gonic/gin@v1.9.1: declared in go.mod:5" in text
    assert len(text) <= dep_tool.MAX_CHARS


def test_named_files_rows_carry_the_depth_fields(repo, env):
    out = dep_tool.answer(str(repo), "app/main.py")
    (f,) = out["files"]
    names = {p["name"]: p for p in f["packages"]}
    assert names["requests"].get("versions") == ["2.32.3"]
    assert names["rich"].get("via") == ["typer"]


def test_without_a_lockfile_rows_keep_the_x8a_shape_with_empty_depth(tmp_path, env):
    out = dep_tool.answer(str(_repo(tmp_path, X8A_FILES)))
    for r in out["packages"]:
        assert r.get("versions") == [] and r.get("via") == []
        assert "transitive" in r and r["transitive"] is None
    assert out["totals"].get("locked") == 0
    assert out["totals"].get("lockfiles") == []
    assert "locked in" not in out["text"]
    assert "requests: declared in pyproject.toml:3, imported by 2 source files" in out["text"]


def test_a_lockfile_past_the_source_cap_is_still_read(tmp_path, env):
    big = dict(PACKAGE_LOCK)
    big["padding"] = "x" * (dep_tool.MAX_FILE_BYTES + 1)  # bigger than a source may be
    files = {**FILES, "ui/package-lock.json": json.dumps(big)}
    rows = _rows(dep_tool.answer(str(_repo(tmp_path, files))))
    assert rows[("npm", "react")].get("versions") == ["18.2.0"]
    assert dep_tool.MAX_LOCK_BYTES > dep_tool.MAX_FILE_BYTES
