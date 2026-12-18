"""Precision round, routes: ``unserved`` must be a call nothing here answers.

The blind sample of 2026-12-18 graded 19 of 20 ``unserved`` rows wrong. Most were
served routes X-ray failed to read (Go ``Combo``/``Methods``/closure variables:
``test_xray_precision_routes_go``; Express path arrays: ``..._routes_ts``; a
Blueprint imported from another module: ``..._routes_bp_py``). Two are join rules,
pinned here on ``route_join.unserved`` alone:

1. **A route's own declaration is not a call.** dify ``oauth_device.py:129``
   ``@openapi_ns.route("/oauth/device/token")`` is read by X23 as a mention of
   ``/oauth/device/token``; its serve, at the same ``path:line``, carries the
   namespace's mounted prefix (``/openapi/v1/oauth/device/token``), so no route
   matches the bare literal and it was reported unserved. A call at the exact
   ``path:line`` of a serve whose route ends with the call's route is that serve's
   declaration: never unserved. (95d6052efd2f; its four siblings 107/152/165/191 too)
2. **A base is not a call, parameters included.** ``unserved`` already skips a call
   that is "only the start of a served route" - but only up to a served route's first
   parameter (``_prefixes``). A call that matches the leading segments of a served
   route, a parameter segment matching any name, is a base too:
   gitea ``"/api/v1/repos/user2"`` + ``"/statuses/..."`` (served
   ``/api/v1/repos/{username}/{reponame}/statuses``), dify's prose
   ``/openapi/v1/oauth/device/*`` (a glob: its trailing rest segment matches nothing
   more specific than the base), dify tests' ``f"/console/api/apps/{ID}/{prefix}"``.
   (e000745def00, 7e7e2feb84dc, 6e64cc4468cb, 2dbd0ae8b190)

Guards: a typo'd call that diverges inside a served route's names is still unserved;
a same-file call on another line to a missing route is still unserved.
"""

from __future__ import annotations

from gingugu.xray import route_join as rj
from gingugu.xray.links import model
from gingugu.xray.route_join import Call


def _s(route, path="api/srv.py", line=1, method="GET"):
    return rj.serve(route, path, line, method)


def _c(key, path="tests/test_api.py", line=5):
    return Call(model.norm_route(key), path, line, "")


def _miss(serves, calls) -> list[str]:
    edges = rj.join(serves, calls)
    return [f"{c.path}:{c.line} {c.key}" for c in rj.unserved(serves, calls, edges)]


# --- 1. a route's own declaration ------------------------------------------------------

DEVICE = [
    _s("/openapi/v1/oauth/device/code", "api/oauth_device.py", 107, "POST"),
    _s("/openapi/v1/oauth/device/token", "api/oauth_device.py", 129, "POST"),
    _s("/oauth/device/sso-initiate", "api/oauth_device_sso.py", 131),
]


def test_a_route_literal_at_its_own_serve_is_never_unserved():
    calls = [
        _c("/oauth/device/code", "api/oauth_device.py", 107),
        _c("/oauth/device/token", "api/oauth_device.py", 129),
    ]
    assert _miss(DEVICE, calls) == []


def test_guard_a_same_file_call_on_another_line_is_still_unserved():
    calls = [_c("/oauth/device/tokens", "api/oauth_device.py", 140)]
    assert _miss(DEVICE, calls) == ["api/oauth_device.py:140 /oauth/device/tokens"]


# --- 2. a base, through parameters ---------------------------------------------------

REPOS = [
    _s("/api/v1/repos/{username}/{reponame}/statuses/{sha}", "routers/api.go", 1586),
    _s("/api/v1/repos/{username}/{reponame}/forks", "routers/api.go", 1345, "POST"),
    _s("/api/v1/repos/search", "routers/api.go", 1200),
]


def test_a_base_ending_inside_a_parameter_is_not_unserved():
    calls = [_c("/api/v1/repos/user2", "tests/integration/repo_commits_test.go", 257)]
    assert _miss(REPOS, calls) == []


def test_a_prose_glob_over_served_routes_is_not_unserved():
    calls = [_c("/openapi/v1/oauth/device/*", "api/oauth_device.py", 1)]
    assert _miss(DEVICE, calls) == []


def test_a_test_base_with_runtime_segments_is_not_unserved():
    serves = [
        _s("/console/api/apps/{app_id}/workflows/draft/variables", "api/wdv.py", 149),
        _s("/console/api/apps/{app_id}/workflows/draft/human-input/nodes/{n}/run", "api/h.py", 61),
    ]
    calls = [
        _c("/console/api/apps/00000000-0000-0000-0000-000000000001/{prefix}", "tests/t.py", 425),
        _c("/console/api/{a}/{b}/{c}/{d}", "tests/u.py", 230),
    ]
    assert _miss(serves, calls) == []


def test_guard_a_call_that_diverges_inside_a_route_is_still_unserved():
    calls = [_c("/api/v1/repos/user2/repo1/forkz", "tests/integration/api_pull_test.go", 231)]
    assert _miss(REPOS, calls) == [
        "tests/integration/api_pull_test.go:231 /api/v1/repos/user2/repo1/forkz"
    ]
