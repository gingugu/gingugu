"""A router imported through a package re-export keeps every prefix it is mounted under.

Found 2026-12-18 on the held-out after-run (langflow@28adacade9): only 6 of 337
served routes carried ``/api``; 1,352 calls to ``/api/v1/...`` and ``/api/v2/...``
fell through to a 404 catch-all. langflow's ``api/router.py`` imports its routers
from the package, ``from langflow.api.v1 import users_router``, and
``api/v1/__init__.py`` re-exports them (``from langflow.api.v1.users import router
as users_router``). Round 1's unit 1 follows re-exports when linking CALLS
(``symbols._export``); mount values (``symbols_value._imported_name``) still stop
at the ``__init__``, so the mount of ``users_router`` names nothing and its routes
lose ``/api/v1``. Measured: the same fixture with a direct import composes
``GET /api/v1/users/me``; through the re-export it gives ``GET /users/me``.

Rule: a mounted or registered child named through a from-import follows the
same re-export chain as calls (up to unit 1's cap, cycle-safe, a local
definition wins), for Python (``include_router``, ``register_blueprint``,
``add_namespace``) and TS/JS (``app.use(prefix, router)`` through an index file).
"""

from __future__ import annotations

from gingugu.xray import surface_tool
from tests.test_xray_edit_hook import _repo

USERS = (
    "from fastapi import APIRouter\n"
    "router = APIRouter(tags=['Users'], prefix='/users')\n"
    "@router.get('/me')\ndef me():\n    return 1\n"
)
ROUTER = (
    "from fastapi import APIRouter\n"
    "from app.api.v1 import users_router\n"
    "router_v1 = APIRouter(prefix='/v1')\n"
    "router_v1.include_router(users_router)\n"
    "router = APIRouter(prefix='/api')\n"
    "router.include_router(router_v1)\n"
)
MAIN = (
    "from fastapi import FastAPI\n"
    "from app.api.router import router\n"
    "def create_app():\n    app = FastAPI()\n    app.include_router(router)\n    return app\n"
)


def _names(tmp_path, monkeypatch, files) -> list[str]:
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    out = surface_tool.answer(str(_repo(tmp_path, files)), None, 50)
    return [e["name"] for e in out["entries"] if e["kind"] == "http"]


def test_a_router_reexported_by_its_package_keeps_every_prefix(tmp_path, monkeypatch):
    files = {
        "app/__init__.py": "",
        "app/api/__init__.py": "",
        "app/api/v1/__init__.py": "from app.api.v1.users import router as users_router\n",
        "app/api/v1/users.py": USERS,
        "app/api/router.py": ROUTER,
        "app/main.py": MAIN,
    }
    assert _names(tmp_path, monkeypatch, files) == ["GET /api/v1/users/me"]


def test_a_two_step_reexport(tmp_path, monkeypatch):
    files = {
        "app/__init__.py": "",
        "app/api/__init__.py": "",
        "app/api/v1/__init__.py": "from app.api.v1.routes import users_router\n",
        "app/api/v1/routes.py": "from app.api.v1.users import router as users_router\n",
        "app/api/v1/users.py": USERS,
        "app/api/router.py": ROUTER,
        "app/main.py": MAIN,
    }
    assert _names(tmp_path, monkeypatch, files) == ["GET /api/v1/users/me"]


def test_ts_a_router_mounted_through_an_index_barrel(tmp_path, monkeypatch):
    files = {
        "package.json": '{"name": "x", "dependencies": {"express": "4"}}\n',
        "src/routes/users.ts": (
            "import express from 'express';\nconst router = express.Router();\n"
            "router.get('/me', (req, res) => res.send('x'));\nexport default router;\n"
        ),
        "src/routes/index.ts": "export { default as usersRouter } from './users';\n",
        "src/app.ts": (
            "import express from 'express';\nimport { usersRouter } from './routes';\n"
            "const app = express();\napp.use('/api/v1/users', usersRouter);\n"
        ),
    }
    assert _names(tmp_path, monkeypatch, files) == ["GET /api/v1/users/me"]
