"""Precision round 2, routes: join rules behind the remaining wrong route rows.

Blind sample 2 (2026-12-18, tip 14b3756):

1. **A prose ellipsis is a glob.** dify ``controllers/mcp/oauth.py:3-4`` docstring
   "served at `/openapi/v1/oauth/...` and at ... (`/mcp/knowledge/oauth/...`)": the
   file serves ``/openapi/v1/oauth/register`` etc. ``links.route_norm.norm_route``
   reads ``...`` as a name (``_SEGMENT`` allows dots), so the base rule
   (``route_base.is_base``, a trailing ``**`` matches the rest) never fires and the
   mention was reported unserved. A LAST segment that is exactly ``...`` is ``**``.
   (unserved row oauth.py:4; oauth.py:3 is the same)
2. **A declaration split over lines is still its own mention.** langflow
   ``api/v2/workflow.py:1367`` ``@router.get(`` / ``1368 "/{job_id}/events",``: the
   serve is recorded at the decorator's line (1367), the literal is mentioned at
   1368, so ``route_base.declared_at`` (exact ``path:line``) missed it and the
   mention joined ANOTHER app's ``/{job_id}/events`` (lfx ``cli/serve_durable.py:454``)
   as an exact edge. Rule: a call whose route a serve IN ITS OWN FILE ends with is
   that serve's mention: it joins nothing in another file (round 1 made this rule
   for catch-alls only, ``BaseIndex.no_catch_all``). (route_edge row workflow.py:1368)
3. **A data file is not a code caller.** langflow ``scripts/a11y/a11y_routes.json:26``
   ``"path": "/mcp"`` is a frontend page list for an accessibility crawl; it joined
   the API ``/mcp`` route as a ``code`` edge. ``route_join.caller_class`` returns
   ``code`` for anything not a test or doc. A ``.json``/``.yaml``/``.yml``/``.toml``
   file that is not an OpenAPI/Swagger spec is ``data``, never ``code``.
   (route_edge row a11y_routes.json:26)
4. **An example host is not ours.** dify ``core/mcp/auth/auth_flow.py:53``, an MCP
   CLIENT's docstring: "https://example.com/.well-known/oauth-protected-resource/
   public/mcp" (a remote server's discovery URL). ``model.norm_host`` drops reserved
   example hosts to None, ``mentions_net.scan_net`` then records the route with
   detail ``""`` - a relative call - and it joined dify's own
   ``/.well-known/oauth-protected-resource/<path:resource_path>`` catch-all
   (``well_known.py:67``). A route under an ``example.com/.org/.net`` (or ``.example``)
   host joins no catch-all; it may still join a fixed route.
   (catch_all_edge row auth_flow.py:53)

Guards: a middle ``...`` is not a glob; a call in a file with no matching serve still
joins another file; an OpenAPI ``.json`` stays ``doc``, a ``.ts`` stays ``code``;
a relative call still joins the catch-all; an example-host URL still joins an exact
fixed route; ``localhost`` stays local.
"""

from __future__ import annotations

from gingugu_xray import route_join as rj
from gingugu_xray.links import model
from gingugu_xray.route_join import Call

from tests.test_xray_edit_hook import _repo


def _map(tmp_path, monkeypatch, files):
    from gingugu_xray import local, route_map

    from gingugu.config import load_config

    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    repo = local.root(str(_repo(tmp_path, files)))
    return route_map.read(repo, load_config().db_path.parent / "hook-sessions")


def _rows(m) -> set[tuple[str, str, bool]]:
    return {(f"{e.call.path}:{e.call.line}", e.serve.key, e.catch_all) for e in m.edges}


# --- 1. a prose ellipsis --------------------------------------------------------------


def test_a_trailing_ellipsis_is_a_glob():
    assert model.norm_route("/openapi/v1/oauth/...") == "/openapi/v1/oauth/**"


def test_guard_a_middle_ellipsis_is_not_a_glob():
    assert model.norm_route("/a/.../b") != "/a/**/b"
    assert model.norm_route("/a/.../b") != "/a/**"


def test_an_ellipsis_mention_beside_served_routes_is_not_unserved():
    serves = [
        rj.serve("/openapi/v1/oauth/register", "api/mcp/oauth.py", 100, "GET"),
        rj.serve("/openapi/v1/oauth/token", "api/mcp/oauth.py", 120, "GET"),
    ]
    calls = [Call(model.norm_route("/openapi/v1/oauth/..."), "api/mcp/oauth.py", 3, "")]
    assert rj.unserved(serves, calls, rj.join(serves, calls)) == []


# --- 2. a declaration split over lines -------------------------------------------------

MAIN = (
    "from fastapi import FastAPI\n"
    "from backend.workflow import router\n"
    "app = FastAPI()\n"
    "app.include_router(router)\n"
)
WORKFLOW = (
    "from fastapi import APIRouter\n"  # 1
    "router = APIRouter(prefix='/api/v2/workflows')\n"  # 2
    "@router.get(\n"  # 3
    "    '/{job_id}/events',\n"  # 4
    "    summary='Re-attach',\n"  # 5
    ")\n"  # 6
    "def events(job_id): ...\n"  # 7
)
OTHER_APP = (
    "from fastapi import APIRouter\n"
    "router = APIRouter()\n"
    "@router.get('/{job_id}/events')\n"
    "def stream(job_id): ...\n"
)


def test_a_multi_line_declaration_joins_no_other_apps_route(tmp_path, monkeypatch):
    files = {
        "backend/__init__.py": "",
        "backend/main.py": MAIN,
        "backend/workflow.py": WORKFLOW,
        "lfx/serve.py": OTHER_APP,
    }
    m = _map(tmp_path, monkeypatch, files)
    assert not [r for r in _rows(m) if r[0].startswith("backend/workflow.py")]


def test_guard_a_call_with_no_serve_in_its_file_still_joins(tmp_path, monkeypatch):
    files = {
        "lfx/serve.py": OTHER_APP,
        "web/client.ts": "export const f = (id: string) => fetch(`/${id}/events`)\n",
    }
    m = _map(tmp_path, monkeypatch, files)
    assert ("web/client.ts:1", "/*/events", False) in _rows(m)


# --- 3. a data file --------------------------------------------------------------------


def test_a_json_page_list_is_not_a_code_caller():
    assert rj.caller_class("scripts/a11y/a11y_routes.json") != "code"
    assert rj.caller_class("config/routes.yaml") != "code"


def test_guard_spec_and_source_callers_keep_their_class():
    assert rj.caller_class("docs/openapi.json") == "doc"
    assert rj.caller_class("web/api.ts") == "code"
    assert rj.caller_class("scripts/load.py") == "code"


# --- 4. an example host ----------------------------------------------------------------

WELL_KNOWN = (
    "from flask import Blueprint\n"
    "bp = Blueprint('wk', __name__)\n"
    "@bp.get('/.well-known/oauth-protected-resource/<path:resource_path>')\n"
    "def resource(resource_path):\n"
    "    return {'resource': resource_path}\n"
    "@bp.get('/api/flows')\n"
    "def flows():\n"
    "    return []\n"
)
CLIENT = (
    '"""Discovery order:\n'  # 1
    "2. https://example.com/.well-known/oauth-protected-resource/public/mcp\n"  # 2
    '"""\n'  # 3
    "DOCS = 'see https://example.com/api/flows'\n"  # 4
    "LOCAL = 'http://localhost:5001/.well-known/oauth-protected-resource/x'\n"  # 5
)


def test_an_example_host_url_joins_no_catch_all(tmp_path, monkeypatch):
    m = _map(tmp_path, monkeypatch, {"api/well_known.py": WELL_KNOWN, "core/auth.py": CLIENT})
    assert not [r for r in _rows(m) if r[0] == "core/auth.py:2"]


def test_guard_example_host_fixed_localhost_and_relative_still_join(tmp_path, monkeypatch):
    files = {
        "api/well_known.py": WELL_KNOWN,
        "core/auth.py": CLIENT,
        "web/a.ts": "fetch('/.well-known/oauth-protected-resource/public/mcp')\n",
    }
    rows = _rows(_map(tmp_path, monkeypatch, files))
    assert ("core/auth.py:4", "/api/flows", False) in rows
    assert ("core/auth.py:5", "/.well-known/oauth-protected-resource/**", True) in rows
    assert ("web/a.ts:1", "/.well-known/oauth-protected-resource/**", True) in rows
