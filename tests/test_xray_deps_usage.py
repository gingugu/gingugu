"""X8a, self-test D1/D2: build requirements, and packages used without an import.

Found on gingugu itself (bench/xray): ``hatchling`` (``[build-system].requires``)
was "not declared", and twelve dev tools - ruff, black, pytest plugins, @types/*,
typescript, tailwind, postcss - were "declared, imported nowhere".

- D1: ``[build-system].requires`` entries are declared with ``build=True``
  (``Entry``/``Declared`` grow a ``build`` field, default False). A package only
  build-declared is never a one-sided finding: imported (a build hook) or not.
- D2: a declared package the code never imports gets ``flag: None`` and
  ``used_as: {"how": ..., "path": ..., "line": ...}`` when the repo shows it used
  another way, checked in this order:
    "config"  - pyproject has a ``[tool.<name>]`` table (PEP 503 name match), or the
                repo tracks a ``<name>.config.<ext>``/``.<name>rc*`` file, or a tool
                config file (``*.config.<ext>``) quotes the package name;
    "plugin"  - a Python ``pytest-*`` package while ``pytest`` is declared;
    "cli"     - a ``package.json`` script runs it: a token equal to the name or to
                its bin (``typescript`` -> ``tsc``, the short table in dep_usage);
    "types"   - ``@types/x`` (``@types/a__b`` -> ``@a/b``) while ``x`` is declared
                or imported;
    "css"     - a tracked .css/.scss/.sass/.less file ``@import``s/``@plugin``s/
                ``@use``s it by name.
  A package used none of these ways stays "declared, imported nowhere". Every
  ``used_as`` carries the path and 1-based line of its evidence.
"""

from __future__ import annotations

import pytest

from gingugu.xray import dep_manifests, dep_scan, dep_tool
from tests.test_xray_edit_hook import _repo

PYPROJECT = """[project]
name = "demo"
dependencies = ["requests>=2"]

[dependency-groups]
dev = [
    "pytest>=8",
    "pytest-asyncio>=1",
    "ruff>=0.15",
    "black>=26",
    "unusedtool>=1",
]

[build-system]
requires = ["hatchling", "hatch-vcs"]
build-backend = "hatchling.build"

[tool.ruff]
line-length = 100

[tool.black]
line-length = 100
"""

PACKAGE = """{
  "name": "ui",
  "scripts": {"build": "tsc -b && vite build", "test": "vitest run"},
  "dependencies": {"react": "^18", "three": "^0.1"},
  "devDependencies": {
    "@types/react": "^18",
    "@types/three": "^0.1",
    "@types/ghost": "^1",
    "typescript": "^5",
    "vite": "^8",
    "vitest": "^5",
    "postcss": "^8",
    "@tailwindcss/postcss": "^4",
    "tailwindcss": "^4",
    "left-pad": "^1"
  }
}
"""

FILES = {
    "pyproject.toml": PYPROJECT,
    "hatch_build.py": "from hatchling.builders.hooks.plugin.interface import BuildHookInterface\n",
    "app/main.py": "import requests\n",
    "tests/test_main.py": "import pytest\n",
    "ui/package.json": PACKAGE,
    "ui/postcss.config.js": "export default { plugins: { '@tailwindcss/postcss': {} } }\n",
    "ui/vite.config.ts": "import { defineConfig } from 'vite'\nexport default defineConfig({})\n",
    "ui/src/main.tsx": "import React from 'react'\nimport * as THREE from 'three'\n",
    "ui/src/index.css": '@import "tailwindcss";\n',
}


def test_build_system_requires_are_declared_as_build():
    entries = {e.name: e for e in dep_manifests.pyproject(PYPROJECT)}
    assert entries["hatchling"].build is True and entries["hatch-vcs"].build is True
    assert entries["requests"].build is False
    decl = {d.name: d for d in dep_scan.declared({"pyproject.toml": PYPROJECT.encode()})}
    assert decl["hatchling"].build is True


@pytest.fixture
def out(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.delenv("MEMORY_XRAY_DEPS", raising=False)
    res = dep_tool.answer(str(_repo(tmp_path, FILES)), limit=200)
    return {f"{p['ecosystem']}:{p['name']}": p for p in res["packages"]}


def test_build_requirements_are_never_one_sided(out):
    assert out["python:hatchling"]["flag"] is None  # imported by the build hook
    assert out["python:hatch-vcs"]["flag"] is None  # imported by nothing


@pytest.mark.parametrize(
    "key,how",
    [
        ("python:ruff", "config"),
        ("python:black", "config"),
        ("python:pytest-asyncio", "plugin"),
        ("npm:typescript", "cli"),
        ("npm:vitest", "cli"),
        ("npm:postcss", "config"),
        ("npm:@tailwindcss/postcss", "config"),
        ("npm:@types/react", "types"),
        ("npm:@types/three", "types"),
        ("npm:tailwindcss", "css"),
    ],
)
def test_packages_used_without_an_import_say_how(out, key, how):
    row = out[key]
    assert row["flag"] is None, row
    assert row["used_as"]["how"] == how
    assert isinstance(row["used_as"]["path"], str) and row["used_as"]["line"] >= 1


def test_packages_used_no_way_stay_one_sided(out):
    for key in ("python:unusedtool", "npm:left-pad", "npm:@types/ghost"):
        assert out[key]["flag"] == dep_tool.NOWHERE, key
        assert out[key].get("used_as") is None


def test_imported_packages_carry_no_used_as(out):
    assert out["npm:react"].get("used_as") is None and out["npm:react"]["flag"] is None
