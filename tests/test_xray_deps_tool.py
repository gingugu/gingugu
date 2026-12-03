"""X8a: ``code_xray`` action ``deps`` - third-party packages on the graph.

Which packages the code imports, where each is declared, and how many files lean
on it (load-bearing first). The one-sided rows come first: imported but declared
nowhere, a dev dependency that source code imports (it breaks a production
install), and declared but imported nowhere. Answered where the checkout is,
like ``tables``; the brain is never asked.
"""

from __future__ import annotations

import pytest

from gingugu.xray import dep_tool
from tests.test_xray_edit_hook import _repo

FILES = {
    "pyproject.toml": (
        '[project]\nname = "app"\n'
        'dependencies = ["requests>=2", "Pillow", "PyYAML>=6", "unused-lib"]\n\n'
        '[dependency-groups]\ndev = ["pytest>=8"]\n'
    ),
    "app/__init__.py": "",
    "app/http.py": "import os\nimport requests\nfrom PIL import Image\n",
    "app/conf.py": "import json\nimport yaml\nimport requests.adapters\nfrom app import http\n",
    "app/cli.py": "import pytest\nimport rich.console\n",
    "scripts/run.py": "import helper\n",
    "scripts/helper.py": "X = 1\n",
    "tests/test_http.py": "import pytest\nimport requests\nimport responses\n",
    "ui/package.json": (
        '{"dependencies": {"react": "^18", "left-pad": "1.0.0"},\n'
        ' "devDependencies": {"vitest": "^1"}}\n'
    ),
    "ui/src/App.tsx": (
        "import React from 'react';\nimport { x } from './util';\n"
        "import fs from 'node:fs';\n"
        "import { useVirtualizer } from '@tanstack/react-virtual/core';\n"
    ),
    "ui/src/util.ts": "export const x = 1;\n",
    "ui/src/App.test.ts": "import { test } from 'vitest';\n",
    "go.mod": (
        "module example.com/svc\n\ngo 1.22\n\nrequire (\n"
        "\tgithub.com/gin-gonic/gin v1.9.1\n"
        "\tgithub.com/stretchr/testify v1.8.4 // indirect\n)\n"
    ),
    "cmd/main.go": (
        'package main\n\nimport (\n\t"fmt"\n\t"github.com/gin-gonic/gin/binding"\n'
        '\t"example.com/svc/internal/x"\n\t"github.com/google/uuid"\n)\n\n'
        "func main() { fmt.Println(binding.JSON, x.X, uuid.New()) }\n"
    ),
    "internal/x/x.go": "package x\n\nconst X = 1\n",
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


def test_every_third_party_package_is_listed_and_stdlib_and_local_are_not(repo, env):
    out = dep_tool.answer(str(repo))
    assert out["ok"] is True
    names = {r["name"] for r in out["packages"]}
    assert {"requests", "Pillow", "PyYAML", "pytest", "rich", "responses", "unused-lib"} <= names
    assert {"react", "left-pad", "vitest", "@tanstack/react-virtual"} <= names
    assert {"github.com/gin-gonic/gin", "github.com/google/uuid"} <= names
    for gone in (
        "os",
        "json",
        "fs",
        "node:fs",
        "fmt",
        "app",
        "helper",
        "example.com/svc/internal/x",
    ):
        assert gone not in names  # stdlib, builtins, the repo's own modules and sibling scripts
    # an indirect go.mod require is transitive, never "imported nowhere"
    assert "github.com/stretchr/testify" not in names


def test_flags_put_the_one_sided_packages_first(repo, env):
    rows = _rows(dep_tool.answer(str(repo)))
    assert rows[("python", "rich")]["flag"] == "not declared"
    assert rows[("python", "responses")]["flag"] == "not declared"
    assert rows[("npm", "@tanstack/react-virtual")]["flag"] == "not declared"
    assert rows[("go", "github.com/google/uuid")]["flag"] == "not declared"
    assert rows[("python", "pytest")]["flag"] == "dev dependency, imported by source"
    assert rows[("python", "unused-lib")]["flag"] == "declared, imported nowhere"
    assert rows[("npm", "left-pad")]["flag"] == "declared, imported nowhere"
    for ok in (("python", "requests"), ("python", "Pillow"), ("npm", "react"), ("npm", "vitest")):
        assert rows[ok]["flag"] is None
    assert rows[("go", "github.com/gin-gonic/gin")]["flag"] is None


def test_a_row_carries_where_declared_and_how_many_files_import_it(repo, env):
    rows = _rows(dep_tool.answer(str(repo)))
    req = rows[("python", "requests")]
    assert req["declared_in"] == [{"path": "pyproject.toml", "line": 3}]
    assert req["importers"] == 3  # app/http.py, app/conf.py, tests/test_http.py
    assert req["source_importers"] == 2  # tests do not make a package load-bearing
    assert req["dev"] is False
    assert rows[("python", "rich")]["declared_in"] == []
    assert rows[("python", "unused-lib")]["importers"] == 0


def test_order_is_flagged_first_then_load_bearing(repo, env):
    rows = dep_tool.answer(str(repo))["packages"]
    flags = [r["flag"] for r in rows]
    first_none = flags.index(None)
    assert all(f is not None for f in flags[:first_none])
    assert all(f is None for f in flags[first_none:])
    unflagged = [r["source_importers"] for r in rows[first_none:]]
    assert unflagged == sorted(unflagged, reverse=True)
    assert rows[first_none]["name"] == "requests"


def test_totals_and_limit(repo, env):
    out = dep_tool.answer(str(repo), limit=2)
    assert len(out["packages"]) == 2
    t = out["totals"]
    assert (t["not_declared"], t["dev_in_source"], t["imported_nowhere"]) == (4, 1, 2)
    assert t["packages"] >= 13


def test_named_files_list_their_packages(repo, env):
    out = dep_tool.answer(str(repo), "app/http.py,cmd/main.go")
    files = {f["path"]: f for f in out["files"]}
    assert [p["name"] for p in files["app/http.py"]["packages"]] == ["requests", "Pillow"]
    gin, uuid = files["cmd/main.go"]["packages"]
    assert gin["name"] == "github.com/gin-gonic/gin"
    assert gin["declared_in"] == [{"path": "go.mod", "line": 6}]
    assert uuid["flag"] == "not declared"


def test_text_is_compact_and_names_the_flags(repo, env):
    text = dep_tool.answer(str(repo))["text"]
    assert text.startswith("GINGUGU X-RAY DEPS: repo - ")
    assert "rich: not declared" in text
    assert "pytest: dev dependency, imported by source" in text
    assert "requests: declared in pyproject.toml:3, imported by 2 source files" in text
    assert len(text) <= dep_tool.MAX_CHARS


def test_the_switch_turns_it_off(repo, env, monkeypatch):
    monkeypatch.setenv("MEMORY_XRAY_DEPS", "off")
    with pytest.raises(ValueError, match="MEMORY_XRAY_DEPS"):
        dep_tool.answer(str(repo))


def test_deps_is_a_code_xray_action():
    from gingugu.handlers import xray as handler

    assert "deps" in dep_tool.ACTIONS
    assert "deps" in handler._ACTIONS
