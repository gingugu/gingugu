"""A catch-all route must not hide calls whose real route X-ray failed to find.

Found 2026-12-18 on the held-out after-run (langflow@28adacade9): 1,582 of 1,792
route edges joined ONE route, ``/api/{_path:path}`` (src/backend/base/langflow/
main.py:1449), a 404 catch-all ("Unknown /api/* GETs must return a JSON 404").
Every join was ``exact=True`` and ``unserved`` went to 0: round 1's REST
parameter (unit 2) let the catch-all swallow every call whose real route X-ray
had lost (1,352 of the 1,582 had lost their router prefix: see
test_xray_mount_reexport.py). gitea had 277 such joins, dify 31.

Rule:
- An edge matched through a provider that ends in ``REST`` (``**``) carries
  ``catch_all=True`` and is never ``exact``.
- A fixed-length route that matches the same call always wins (no catch-all edge).
- ``route_join.catch_all_only(edges)`` lists the calls joined ONLY through a
  catch-all. The routes tool reports them: ``totals.catch_all_only``, a
  ``catch_all_only`` list beside ``unserved``, and "only via catch-all" in the
  text, so a missing route cannot hide behind one.
- An edge row in the tool carries ``"catch_all": true`` only when true.
"""

from __future__ import annotations

from gingugu.xray import route_join as rj
from gingugu.xray import route_tool
from gingugu.xray.links import model
from gingugu.xray.route_join import Call
from tests.test_xray_edit_hook import _repo


def _s(route, path="srv/app.py", line=1, method="GET"):
    return rj.serve(route, path, line, method)


def _c(key, path="web/api.ts", line=5):
    return Call(model.norm_route(key), path, line, "")


def test_a_catch_all_join_is_marked_and_never_exact():
    (edge,) = rj.join([_s("/api/{_path:path}")], [_c("/api/v1/users/me")])
    assert edge.catch_all is True and edge.exact is False


def test_a_fixed_route_under_the_same_prefix_wins_and_is_not_catch_all():
    serves = [_s("/api/{_path:path}", line=1), _s("/api/v1/users/me", line=9)]
    (edge,) = rj.join(serves, [_c("/api/v1/users/me")])
    assert (edge.serve.line, edge.catch_all, edge.exact) == (9, False, True)


def test_catch_all_only_lists_calls_that_only_a_catch_all_answers():
    serves = [_s("/api/{_path:path}", line=1), _s("/api/v1/flows", line=9)]
    calls = [_c("/api/v1/flows"), _c("/api/v1/users/me", line=7)]
    edges = rj.join(serves, calls)
    assert [c.key for c in rj.catch_all_only(edges)] == ["/api/v1/users/me"]


FILES = {
    "srv/__init__.py": "",
    "srv/app.py": (
        "from fastapi import FastAPI\n"
        "app = FastAPI()\n"
        "@app.get('/api/v1/flows')\n"
        "def flows():\n    return []\n"
        "@app.get('/api/{_path:path}')\n"
        "def not_found(_path: str):\n    return {'detail': 'Not Found'}\n"
    ),
    "web/api.ts": (
        "export const a = () => fetch('/api/v1/flows');\n"
        "export const b = () => fetch('/api/v1/users/me');\n"
    ),
}


def test_the_routes_tool_reports_catch_all_only_calls(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    out = route_tool.answer(str(_repo(tmp_path, FILES)), None, 50)
    assert out["totals"]["catch_all_only"] == 1
    assert [r["route"] for r in out["catch_all_only"]] == ["/api/v1/users/me"]
    assert "only via catch-all" in out["text"]
    by_key = {e.get("call_key") or e.get("route"): e for e in out.get("edges", [])}
    if by_key:  # edge rows, where the tool lists them
        assert all(e.get("catch_all") is True for k, e in by_key.items() if "users" in str(k))
        assert all("catch_all" not in e for k, e in by_key.items() if "flows" in str(k))
