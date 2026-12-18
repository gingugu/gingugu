"""A package declared by a nested ``pyproject.toml`` is an import root at any depth.

Found 2026-12-18 on langflow@28adacade9, after the TS/Go round's C6 fix: its routes
still lost ``/api/v1`` (catch_all_only stayed 1,582). The mount records were right;
the imports were not. langflow's real package is ``src/backend/base/langflow/``
(``src/backend/base/pyproject.toml``: ``[tool.hatch.build.targets.wheel] packages =
["langflow"]``), and a shim namespace ``src/backend/langflow/`` (only ``version/``)
is packaged by the root pyproject. ``resolve.infer_roots`` takes a root only 1-2
levels deep (resolve.py:41), so it found ``src/backend/`` - where ``langflow`` is
the shim - and never ``src/backend/base/``. Measured: ``ModuleIndex`` knew
``langflow.version`` and nothing else under ``langflow``, so every ``from
langflow.api... import`` in the real package - the router mounts among them -
resolved to nothing.

Rule: a directory holding a ``pyproject.toml`` (any depth) that directly holds a
regular package (``<dir>/<pkg>/__init__.py``), or whose build config names a
package dir (hatch ``packages``, setuptools ``packages.find.where`` /
``package-dir``, poetry ``packages[].from``), is an inferred root, unless that
directory is inside a package. The Python adapter passes its manifests (every
``pyproject.toml`` already reaches it) to ``ModuleIndex``. A file under such a
root imports against it first (``ModuleIndex.view``, deepest root first).
"""

from __future__ import annotations

from gingugu.xray import surface_tool
from gingugu.xray.lang import python
from tests.test_xray_edit_hook import _repo

BASE = "src/backend/base/"
FILES = {
    "pyproject.toml": (
        '[project]\nname = "app"\n\n[tool.hatch.build.targets.wheel]\n'
        'packages = ["src/backend/app"]\n'
    ),
    "src/backend/app/version/__init__.py": "VERSION = '1'\n",  # the shim namespace
    BASE
    + "pyproject.toml": (
        '[project]\nname = "app-base"\n\n[tool.hatch.build.targets.wheel]\n' 'packages = ["app"]\n'
    ),
    BASE + "app/__init__.py": "",
    BASE + "app/api/__init__.py": "",
    BASE + "app/api/v1/__init__.py": "from app.api.v1.users import router as users_router\n",
    BASE
    + "app/api/v1/users.py": (
        "import subprocess\n"
        "from fastapi import APIRouter\n"
        "router = APIRouter(tags=['Users'], prefix='/users')\n"
        "@router.get('/whoami')\ndef whoami():\n    subprocess.run(['id'])\n"
    ),
    BASE
    + "app/api/router.py": (
        "from fastapi import APIRouter\n"
        "from app.api.v1 import users_router\n"
        "router_v1 = APIRouter(prefix='/v1')\n"
        "router_v1.include_router(users_router)\n"
        "router = APIRouter(prefix='/api')\n"
        "router.include_router(router_v1)\n"
    ),
    BASE
    + "app/main.py": (
        "from fastapi import FastAPI\n"
        "from app.api.router import router\n"
        "def create_app():\n    app = FastAPI()\n    app.include_router(router)\n    return app\n"
    ),
}


def _extract(files):
    src = {k: v.encode() for k, v in files.items() if k.endswith(".py")}
    man = {k: v.encode() for k, v in files.items() if k.endswith("pyproject.toml")}
    return python.ADAPTER.extract(src, man)


def test_imports_inside_a_nested_declared_package_resolve():
    res = _extract(FILES)
    edges = {(e.src, e.dst) for e in res.edges}
    assert (BASE + "app/api/router.py", BASE + "app/api/v1/__init__.py") in edges
    assert (BASE + "app/main.py", BASE + "app/api/router.py") in edges


def test_its_router_mounts_compose_every_prefix(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    out = surface_tool.answer(str(_repo(tmp_path, FILES)), None, 50)
    http = [e for e in out["entries"] if e["kind"] == "http"]
    assert [e["name"] for e in http] == ["GET /api/v1/users/whoami"]
    assert http[0]["reach_total"] >= 1  # and its handler still reaches its sink


def test_a_src_layout_and_setuptools_where_are_honoured():
    files = {
        "libs/core/pyproject.toml": (
            '[project]\nname = "core"\n\n[tool.setuptools.packages.find]\nwhere = ["src"]\n'
        ),
        "libs/core/src/core/__init__.py": "",
        "libs/core/src/core/a.py": "from core.b import f\n",
        "libs/core/src/core/b.py": "def f():\n    return 1\n",
    }
    edges = {(e.src, e.dst) for e in _extract(files).edges}
    assert ("libs/core/src/core/a.py", "libs/core/src/core/b.py") in edges


def test_guards_a_manifest_with_no_package_or_inside_a_package_adds_no_root():
    files = {
        "pkg/__init__.py": "",
        "pkg/vendored/pyproject.toml": '[project]\nname = "v"\n',  # inside a package
        "pkg/vendored/thing/__init__.py": "",
        "docs/pyproject.toml": '[project]\nname = "docs"\n',  # no package beside it
        "docs/conf.py": "",
        "app.py": "import thing\nimport conf\n",
    }
    edges = {(e.src, e.dst) for e in _extract(files).edges}
    assert ("app.py", "pkg/vendored/thing/__init__.py") not in edges
    assert ("app.py", "docs/conf.py") not in edges
