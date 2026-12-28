"""Precision round, Python routes: a Blueprint keeps its ``url_prefix`` across files.

dify ``controllers/mcp/__init__.py``: ``shared_bp = Blueprint("mcp_shared", __name__,
url_prefix="/openapi/v1")``; ``controllers/mcp/oauth.py`` does ``from controllers.mcp
import shared_bp`` and ``shared_bp.add_url_rule("/oauth/revoke", view_func=...)``.
Measured on 998bae1: the route is served as ``/oauth/revoke`` - ``surface_route_py.
_prefix`` looks the receiver up in the same file only - so ``/openapi/v1/oauth/revoke``
and ``/openapi/v1/mcp/knowledge`` were reported unserved. (8a2b4459471e, 251c5cb38326)

Rule: a route registered on a receiver imported from another repo module
(``add_url_rule``, ``.route``, ``.get``/``.post``..., flask-restx ``Namespace.route``)
takes the prefix that receiver's own constructor sets (``Blueprint(url_prefix=)``,
``APIRouter(prefix=)``, ``Namespace(path=)``), through the same import and re-export
resolution as calls; the mount it is registered under still applies on top.

Guards: a same-file blueprint is unchanged; an imported receiver whose constructor sets
no prefix adds none; a receiver that is not a router class adds none.
"""

from __future__ import annotations

from tests.test_xray_edit_hook import _repo

INIT = (
    "from flask import Blueprint\n"
    "shared_bp = Blueprint('mcp_shared', __name__, url_prefix='/openapi/v1')\n"
)
OAUTH = (
    "from flask.views import MethodView\n"
    "from api.mcp import shared_bp\n"
    "class RevokeApi(MethodView):\n    def post(self):\n        return ''\n"
    "shared_bp.add_url_rule('/oauth/revoke', view_func=RevokeApi.as_view('oauth_revoke'))\n"
    "@shared_bp.route('/oauth/token', methods=['POST'])\ndef token():\n    return ''\n"
)
APP = (
    "from flask import Flask\nfrom api.mcp import shared_bp\n"
    "app = Flask(__name__)\napp.register_blueprint(shared_bp)\n"
)
CLIENT = (
    "export const a = () => fetch('/openapi/v1/oauth/revoke', {method: 'POST'});\n"
    "export const b = () => fetch('/openapi/v1/oauth/token', {method: 'POST'});\n"
)


def _map(tmp_path, monkeypatch, files):
    from gingugu_xray import local, route_map

    from gingugu.config import load_config

    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    repo = local.root(str(_repo(tmp_path, files)))
    return route_map.read(repo, load_config().db_path.parent / "hook-sessions")


def _served(m) -> set[str]:
    return {s.key for s in m.serves}


def test_an_imported_blueprint_keeps_its_url_prefix(tmp_path, monkeypatch):
    files = {
        "api/__init__.py": "",
        "api/mcp/__init__.py": INIT,
        "api/mcp/oauth.py": OAUTH,
        "api/app.py": APP,
        "web/client.ts": CLIENT,
    }
    m = _map(tmp_path, monkeypatch, files)
    assert {"/openapi/v1/oauth/revoke", "/openapi/v1/oauth/token"} <= _served(m)
    assert sorted(e.call.line for e in m.edges if not e.catch_all) == [1, 2]
    assert m.unserved == ()


def test_guard_a_registered_prefix_still_replaces_the_blueprints_own(tmp_path, monkeypatch):
    app = APP.replace(
        "register_blueprint(shared_bp)", "register_blueprint(shared_bp, url_prefix='/x')"
    )
    files = {
        "api/__init__.py": "",
        "api/mcp/__init__.py": INIT,
        "api/mcp/oauth.py": OAUTH,
        "api/app.py": app,
    }
    served = _served(_map(tmp_path, monkeypatch, files))
    # Flask: register_blueprint(url_prefix=) REPLACES the blueprint's own prefix
    assert "/x/oauth/revoke" in served and "/openapi/v1/oauth/revoke" not in served


def test_guard_a_same_file_blueprint_is_unchanged(tmp_path, monkeypatch):
    one = INIT + "@shared_bp.get('/ping')\ndef ping():\n    return ''\n"
    files = {"api/__init__.py": "", "api/one.py": one}
    assert "/openapi/v1/ping" in _served(_map(tmp_path, monkeypatch, files))


def test_guard_an_imported_receiver_with_no_prefix_adds_none(tmp_path, monkeypatch):
    files = {
        "api/__init__.py": "",
        "api/mcp/__init__.py": (
            "from flask import Blueprint\nshared_bp = Blueprint('s', __name__)\n"
        ),
        "api/mcp/oauth.py": OAUTH,
    }
    assert "/oauth/revoke" in _served(_map(tmp_path, monkeypatch, files))
