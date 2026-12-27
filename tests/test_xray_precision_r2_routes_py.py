"""Precision round 2, routes (Python): served routes X-ray failed to read.

Blind sample 2 (2026-12-18, tip 14b3756) graded 9 of 20 ``unserved`` rows wrong; six
of them are Python routes the walk never read, so their callers looked unserved.

1. **A class route decorator reads constants too.** ``Names.text`` resolves a
   same-file or imported constant for a FUNCTION decorator (``surface_route_py``
   ``_http``, ``names.text(arg)``), but a CLASS decorator (flask-restx
   ``@ns.route(X)`` on a ``Resource``) goes through ``surface_route_py.paths``,
   which reads ``_literal(arg)`` only. dify ``api_tool_providers.py:88``
   ``@openapi_ns.route(_COLLECTION)`` (``_COLLECTION: Final = "/workspaces/..."``)
   and ``index.py:29`` ``@openapi_ns.route(CATALOG_ROUTE)`` (imported from
   ``_catalog``) serve nothing today. (rows: test_api_tool_providers.py:122,
   cli catalog types.ts:5)
2. **An f-string of constants is a constant.** ``f"{_PROVIDER_PATH}/credentials"``
   and ``_ITEM: Final = f"{_COLLECTION}/<string:provider_id>"`` are fully known
   when every ``{}`` is a constant name (same-file, or an imported placeholder):
   ``Names.text`` returns None for ``ast.JoinedStr`` and ``module_consts``
   (``symbols_member.py:146``) drops an f-string value. dify ``model_providers.py``
   306 ``@openapi_ns.route(f"{_PROVIDER_PATH}/credentials/<string:credential_id>")``,
   ``mcp_providers.py:172`` ``@openapi_ns.route(_ITEM)``. (rows:
   test_model_providers.py:347 and :373, test_grant_access.py:212)
3. **A router mounted through a helper's parameter.** langflow ``router.py:93``
   ``def include_migration_router(target_router): target_router.include_router(
   migration_router)`` then ``include_migration_router(router_v1)``: the mount is
   on the parameter, so ``/migration/...`` is served unprefixed and
   ``migration_pause.py:65`` ``"/api/v1/migration/"`` looked unserved. A function
   whose parameter receives ``include_router(child)`` mounts ``child`` on each
   router the function is called with, in the same file.

Guards: an f-string with a runtime part (a parameter, a call) is still no route; a
constant rebound to a non-string is still no route; a helper called with no router
mounts nothing.
"""

from __future__ import annotations

from gingugu.xray.lang import python

A = python.ADAPTER

NS = "from flask_restx import Namespace, Resource\nns = Namespace('x', path='/')\n"
VIEW = "class C(Resource):\n    def get(self): pass\n"


def _linked(files: dict[str, str]) -> list[tuple[str, str, str]]:
    sym = A.extract({k: v.encode() for k, v in files.items()}, {}).symbols
    return sorted((e.path, e.method, e.route) for e in sym.entries if e.kind == "http")


# --- 1. class decorators read constants ----------------------------------------------


def test_a_class_route_decorator_reads_a_same_file_constant():
    src = NS + "_COLLECTION: Final = '/workspaces/<string:workspace_id>/tools'\n"
    src += "@ns.route(_COLLECTION)\n" + VIEW
    route = "/workspaces/<string:workspace_id>/tools"
    assert _linked({"api/a.py": src}) == [("api/a.py", "GET", route)]


def test_a_class_route_decorator_reads_an_imported_constant():
    files = {
        "api/__init__.py": "",
        "api/k.py": "CATALOG_ROUTE: Final = '/_catalog'\n",
        "api/index.py": NS.replace("\n", "\nfrom api.k import CATALOG_ROUTE\n", 1)
        + "@ns.route(CATALOG_ROUTE)\n"
        + VIEW,
    }
    assert _linked(files) == [("api/index.py", "GET", "/_catalog")]


def test_add_resource_reads_a_constant_path():
    src = NS + "P = '/apps'\n" + VIEW + "ns.add_resource(C, P)\n"
    assert _linked({"api/a.py": src}) == [("api/a.py", "GET", "/apps")]


# --- 2. f-strings of constants ---------------------------------------------------------


def test_an_f_string_of_a_constant_on_a_class_decorator():
    src = NS + "_P: Final = '/ws/<string:w>/providers/<path:provider>'\n"
    src += "@ns.route(f'{_P}/credentials/<string:credential_id>')\n" + VIEW
    route = "/ws/<string:w>/providers/<path:provider>/credentials/<string:credential_id>"
    assert _linked({"api/a.py": src}) == [("api/a.py", "GET", route)]


def test_a_constant_defined_as_an_f_string_of_constants():
    src = NS + "_COLLECTION: Final = '/ws/<string:w>/mcp'\n"
    src += "_ITEM: Final = f'{_COLLECTION}/<string:provider_id>'\n"
    src += "@ns.route(_ITEM)\n" + VIEW
    route = "/ws/<string:w>/mcp/<string:provider_id>"
    assert _linked({"api/a.py": src}) == [("api/a.py", "GET", route)]


def test_an_f_string_of_a_constant_on_a_function_decorator():
    src = NS + "P = '/c'\n@ns.get(f'{P}/items')\ndef items(): pass\n"
    assert _linked({"api/a.py": src}) == [("api/a.py", "GET", "/c/items")]


def test_an_f_string_of_an_imported_constant():
    files = {
        "api/__init__.py": "",
        "api/k.py": "BASE = '/v2'\n",
        "api/a.py": NS.replace("\n", "\nfrom api.k import BASE\n", 1)
        + "@ns.route(f'{BASE}/jobs')\n"
        + VIEW,
    }
    assert _linked(files) == [("api/a.py", "GET", "/v2/jobs")]


def test_guard_an_f_string_with_a_runtime_part_is_no_route():
    src = NS + "def make(prefix):\n    @ns.route(f'{prefix}/x')\n"
    src += "    class D(Resource):\n        def get(self): pass\n"
    src += "@ns.route(f'/y/{compute()}')\n" + VIEW
    assert [r for r in _linked({"api/a.py": src}) if r[2]] == []


def test_guard_a_constant_rebound_to_a_non_string_is_no_route():
    src = NS + "P = '/c'\nP = make()\n@ns.route(f'{P}/x')\n" + VIEW
    assert [r for r in _linked({"api/a.py": src}) if r[2]] == []


# --- 3. a mount through a helper's parameter -------------------------------------------

CHILD = (
    "from fastapi import APIRouter\n"
    "router = APIRouter(prefix='/migration')\n"
    "@router.post('/checks')\ndef checks(): pass\n"
)


def _app(body: str) -> dict[str, str]:
    head = (
        "from fastapi import FastAPI, APIRouter\n"
        "from app.child import router as child\n"
        "app = FastAPI()\n"
        "v1 = APIRouter(prefix='/api/v1')\n"
    )
    return {"app/__init__.py": "", "app/child.py": CHILD, "app/main.py": head + body}


def test_a_router_mounted_through_a_helper_parameter_gets_the_callers_prefix():
    body = (
        "def include_child(target):\n"
        "    if FLAGS.on:\n"
        "        target.include_router(child)\n"
        "include_child(v1)\n"
        "app.include_router(v1)\n"
    )
    assert _linked(_app(body)) == [("app/child.py", "POST", "/api/v1/migration/checks")]


def test_guard_a_direct_mount_still_works():
    body = "v1.include_router(child)\napp.include_router(v1)\n"
    assert _linked(_app(body)) == [("app/child.py", "POST", "/api/v1/migration/checks")]


def test_guard_a_helper_never_called_mounts_nothing():
    body = "def include_child(target):\n    target.include_router(child)\napp.include_router(v1)\n"
    assert _linked(_app(body)) == [("app/child.py", "POST", "/migration/checks")]
