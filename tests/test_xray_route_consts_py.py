"""Self-test R1/R2/S2: Python routes that are not a literal at the call.

Found on gingugu itself (bench/xray): ``code_xray routes`` served 0 routes, although
``gingugu serve`` registers six hook routes, two token routes and a UI prefix, and
``gingugu ui`` serves ``/api/*`` from the standard library's ``http.server``.

- A path that is a module-level string constant of the same file resolves in the
  walk. One imported from another file (``from .paths import DERIVE_PATH``, at module
  or function level) is recorded as the placeholder ``${py:NAME}`` and resolved by
  the linker through the import binding to that module's constant; a placeholder it
  cannot resolve becomes ``""`` (route not literal), never a route.
- ``CONST + "literal"`` (either side, either a same-file or an imported constant)
  joins the two (``surface_route.join``).
- A route table: a function whose body returns a dict literal whose keys are all
  route-shaped string literals (start with ``/``, pass ``surface_route.clean``)
  yields one ``http`` entry per key, method ``""``; the handler is the value - a
  name, or for a call ``factory(...)`` the factory - resolved like any handler.
- A registrar call (``add_route``, ``add_api_route``, ...) whose path is the target
  of the ``for`` loop it sits in (``for path, h in X.items(): app.add_route(path, h)``)
  is not an entry: the table it iterates is.
- ``http.server``: in a class whose bases include a name ending ``HTTPRequestHandler``,
  each ``do_<VERB>`` method is an ``http`` entry with method VERB. Its routes are the
  route-shaped literals the method compares with ``==``/``!=`` (``"/x"``) or passes to
  ``.startswith`` (``"/x/"`` -> ``/x/{rest}``); none -> one entry with route ``""``.
"""

from __future__ import annotations

import pytest

from gingugu.xray import route_tool, surface_tool
from tests.test_xray_edit_hook import _repo

FILES = {
    "app/__init__.py": "",
    "app/paths.py": 'DERIVE_PATH = "/token/derive"\nRELEASE_PATH = "/token/release"\n',
    "app/serve.py": (
        "from starlette.routing import Route\n"
        "from .hooks import hook_routes\n"
        'HEALTH = "/healthz"\n'
        'UI_PREFIX = "/ui/api/"\n'
        "def health(request):\n    return None\n"
        "def ui(request):\n    return None\n"
        "def derive(request):\n    return None\n"
        "def build(app, ctx):\n"
        "    from .paths import DERIVE_PATH, RELEASE_PATH\n"
        "    app.add_route(HEALTH, health)\n"
        '    app.add_route(DERIVE_PATH, derive, methods=["POST"])\n'
        '    app.add_route(RELEASE_PATH, derive, methods=["POST"])\n'
        "    for path, handler in hook_routes(ctx).items():\n"
        '        app.add_route(path, handler, methods=["POST"])\n'
        '    app.router.routes.append(Route(UI_PREFIX + "{rest:path}", ui, methods=["GET"]))\n'
    ),
    "app/hooks.py": (
        "import os\n"
        "def _endpoint(parse, run, ctx):\n    return run\n"
        "def _run_recall(body):\n    os.remove(body)\n"
        "def inbox(request):\n    return None\n"
        "def hook_routes(ctx):\n"
        "    return {\n"
        '        "/hook/recall": _endpoint(None, _run_recall, ctx),\n'
        '        "/hook/inbox": inbox,\n'
        "    }\n"
        "def not_routes():\n"
        '    return {"name": 1, "/x": 2}\n'
    ),
    "app/webui.py": (
        "from http.server import BaseHTTPRequestHandler\n"
        "class Handler(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        route = self.path.split('?')[0]\n"
        '        if route.startswith("/api/"):\n            return self._api(route)\n'
        '        if route == "/health":\n            return None\n'
        "    def do_POST(self):\n        return None\n"
        "    def _api(self, r):\n        return r\n"
    ),
}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    for var in ("MEMORY_XRAY_ROUTES", "MEMORY_XRAY_SURFACE"):
        monkeypatch.delenv(var, raising=False)
    return str(_repo(tmp_path, FILES))


def _served(repo: str) -> list[str]:
    return [r["route"] for r in route_tool.answer(repo, None, 200)["routes"]]


def test_constants_imported_constants_and_prefix_concat_are_served(repo):
    served = " | ".join(_served(repo))
    for want in ("/healthz", "POST /token/derive", "POST /token/release", "/ui/api/*"):
        assert want in served, (want, served)


def test_a_route_table_serves_each_key_and_a_mixed_dict_serves_nothing(repo):
    served = " | ".join(_served(repo))
    assert "/hook/recall" in served and "/hook/inbox" in served
    assert "/x" not in served.replace("/ui/api/", "")  # route_tool shows {param} as *


def test_the_loop_registrar_is_not_an_unresolved_entry(repo):
    out = surface_tool.answer(repo, None, 200)
    serve = [e for e in out["entries"] if e["path"] == "app/serve.py"]
    assert all(e["resolved"] for e in serve), serve
    assert not any(e["route"] == "" for e in serve if e["kind"] == "http")


def test_a_route_table_handler_built_by_a_factory_resolves_to_the_factory(repo):
    out = surface_tool.answer(repo, None, 200)
    recall = next(e for e in out["entries"] if e["route"] == "/hook/recall")
    assert recall["resolved"] and recall["handler"].endswith("_endpoint")


def test_stdlib_http_server_methods_are_entries_with_their_routes(repo):
    served = " | ".join(_served(repo))
    assert "GET /api/*" in served and "GET /health" in served
    out = surface_tool.answer(repo, None, 200)
    posts = [e for e in out["entries"] if e["path"] == "app/webui.py" and e["method"] == "POST"]
    assert len(posts) == 1 and posts[0]["route"] == ""


def test_a_registrar_handed_a_factory_call_serves_the_route(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    files = {
        "svc/__init__.py": "",
        "svc/paths.py": 'TOKEN_PATH = "/token/derive"\n',
        "svc/app.py": (
            "def endpoint(store):\n"
            "    def handle(request):\n        return store\n"
            "    return handle\n"
            "def build(app, store):\n"
            "    from .paths import TOKEN_PATH\n"
            '    app.add_route(TOKEN_PATH, endpoint(store), methods=["POST"])\n'
        ),
    }
    repo = str(_repo(tmp_path, files))
    assert "POST /token/derive" in " | ".join(_served(repo))
    entry = next(e for e in surface_tool.answer(repo, None, 50)["entries"] if e["kind"] == "http")
    assert entry["resolved"] and entry["handler"].endswith("endpoint")
