"""Precision round, routes: a catch-all edge must be a call the catch-all really answers.

The blind sample of 2026-12-18 (bench/local/sheet-scored.jsonl, 998bae1) graded 14 of
20 ``catch_all_edge`` rows wrong. Four causes, one rule each:

1. **A reject handler serves nothing.** langflow ``main.py:1449``
   ``@app.api_route("/api/{_path:path}") async def api_not_found(...): raise
   HTTPException(status_code=404, ...)`` exists to refuse unknown API paths. A route
   whose handler body (docstring aside) is a single ``raise`` of an HTTP 404 -
   ``HTTPException(404)``/``HTTPException(status_code=404)``, ``abort(404)``,
   ``NotFound()`` - is no serve: it joins nothing. (8ac13d957023, b08cb6498442,
   5d721334a2cc, 1f1bfbd5a3e8, 8a23e60b8768, 43e1f186abac, 8a93bf9998b3, ced7733e031f,
   38715d13251a, 3e36701a0f5a, 18c5d3ce3d1b, 0fb58ffa05fa all joined it.)
2. **A call that matches a fixed route in its own file is that route's own mention.**
   ``join`` skips a serve in the caller's file (the declaration), and the call then
   fell through to a catch-all in ANOTHER file: langflow ``authz_teams.py:259``
   ``response.headers["Location"] = f"/api/v1/authz/teams/{team.id}"`` beside
   ``@router.get("/{team_id}")``. Such a call joins nothing.
   (18c5d3ce3d1b, 0fb58ffa05fa, 3e36701a0f5a, 38715d13251a)
3. **A base URL is not a call.** A call that is a strict prefix of a fixed served route
   (langflow ``base_url=f"{base}/api/v1/"``, compose ``PathPrefix(`/api/v1`)``; gitea
   ``"/{username}/{reponame}/commits/"`` in a list of crawler-protected prefixes beside
   ``/commits/branch/*``...) joins no catch-all. (8a23e60b8768, 43e1f186abac,
   8a93bf9998b3, b4a5983a1fe4)
4. **An unknown runtime base is no evidence for a catch-all.** ``f"{base_url}/api/states"``
   (Home Assistant), ```${viteHost}/static/${entry}``` (outline's dev server) name a host
   only at runtime. Such a call may join a fixed route that matches it (langflow
   ``f"{base_url}/api/v1/mcp/project/{id}/sse"`` is its own server), but never a
   catch-all. (5d721334a2cc, 1f1bfbd5a3e8, 2124ad921ad2)

Guards: a catch-all that answers with content still joins a relative call it alone
matches; a fixed route still beats a catch-all; a runtime-base call still joins a
fixed route.
"""

from __future__ import annotations

from gingugu_xray import route_join as rj
from gingugu_xray.links import model
from gingugu_xray.route_join import Call

from tests.test_xray_edit_hook import _repo


def _s(route, path="srv/app.py", line=1, method="GET"):
    return rj.serve(route, path, line, method)


def _c(key, path="web/api.ts", line=5):
    return Call(model.norm_route(key), path, line, "")


def _map(tmp_path, monkeypatch, files):
    """The route map of a small repo, read the way the held-out run reads one."""
    from gingugu_xray import local, route_map

    from gingugu.config import load_config

    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    repo = local.root(str(_repo(tmp_path, files)))
    return route_map.read(repo, load_config().db_path.parent / "hook-sessions")


def _rows(m) -> set[tuple[str, str, bool]]:
    """(caller path:line, served route, catch_all) per edge."""
    return {(f"{e.call.path}:{e.call.line}", e.serve.key, e.catch_all) for e in m.edges}


# --- 1. a reject handler serves nothing ----------------------------------------------

REJECT = (
    "from fastapi import FastAPI, HTTPException\n"  # 1
    "app = FastAPI()\n"  # 2
    "@app.get('/api/v1/flows')\n"  # 3
    "def flows():\n    return []\n"  # 4-5
    "@app.api_route('/api/{_path:path}', methods=['GET', 'HEAD'])\n"  # 6
    "async def api_not_found(_path: str):\n"  # 7
    "    '''Reject unknown API routes.'''\n"  # 8
    "    raise HTTPException(status_code=404, detail='Not Found')\n"  # 9
)
CONTENT = REJECT.replace(
    "    raise HTTPException(status_code=404, detail='Not Found')\n",
    "    return {'spa': True}\n",
)
CALLER = (
    "export const a = () => fetch('/api/v1/flows');\n"
    "export const b = () => fetch('/api/now/v1/table/incident');\n"
)


def test_a_catch_all_whose_handler_only_raises_404_joins_nothing(tmp_path, monkeypatch):
    m = _map(
        tmp_path, monkeypatch, {"srv/__init__.py": "", "srv/app.py": REJECT, "web/api.ts": CALLER}
    )
    assert rj.catch_all_only(m.edges) == []
    assert ("web/api.ts:1", "/api/v1/flows", False) in _rows(m)  # guard: fixed still joins


def test_the_abort_and_status_positional_forms_are_rejects_too(tmp_path, monkeypatch):
    flask = (
        "from flask import Flask, abort\n"
        "app = Flask(__name__)\n"
        "@app.get('/api/v1/flows')\n"
        "def flows():\n    return []\n"
        "@app.route('/api/<path:rest>')\n"
        "def nope(rest):\n    abort(404)\n"
    )
    m = _map(
        tmp_path, monkeypatch, {"srv/__init__.py": "", "srv/app.py": flask, "web/api.ts": CALLER}
    )
    assert rj.catch_all_only(m.edges) == []


def test_guard_a_catch_all_that_answers_with_content_still_joins(tmp_path, monkeypatch):
    m = _map(
        tmp_path, monkeypatch, {"srv/__init__.py": "", "srv/app.py": CONTENT, "web/api.ts": CALLER}
    )
    assert [c.line for c in rj.catch_all_only(m.edges)] == [2]


# --- 2. a call matching a fixed route in its own file joins nothing -------------------


def test_a_self_mention_does_not_fall_through_to_a_catch_all_elsewhere():
    serves = [
        _s("/api/{_path:path}", path="srv/main.py", line=1449),
        _s("/api/v1/authz/teams/{team_id}", path="srv/authz_teams.py", line=178),
    ]
    call = _c("/api/v1/authz/teams/{x}", path="srv/authz_teams.py", line=259)
    assert rj.join(serves, [call]) == []


def test_guard_a_call_from_another_file_still_joins_the_fixed_route():
    serves = [
        _s("/api/{_path:path}", path="srv/main.py", line=1449),
        _s("/api/v1/authz/teams/{team_id}", path="srv/authz_teams.py", line=178),
    ]
    (edge,) = rj.join(serves, [_c("/api/v1/authz/teams/{x}", path="web/teams.ts")])
    assert (edge.serve.path, edge.catch_all) == ("srv/authz_teams.py", False)


# --- 3. a base URL joins no catch-all --------------------------------------------------


def test_a_strict_prefix_of_a_fixed_route_joins_no_catch_all():
    serves = [_s("/api/{_path:path}", line=1), _s("/api/v1/flows", line=9)]
    assert rj.join(serves, [_c("/api/v1/")]) == []


def test_a_prefix_listed_beside_its_specific_routes_joins_no_catch_all():
    serves = [
        _s("/{u}/{r}/commits/branch/{p:path}", path="web.go", line=1701),
        _s("/{u}/{r}/commits/{p:path}", path="web.go", line=1704),
        _s("/{u}/{r}/commits/{sha}/files", path="web.go", line=1710),
    ]
    call = _c("/{username}/{reponame}/commits/", path="common/blockexpensive.go", line=50)
    assert rj.join(serves, [call]) == []


def test_guard_a_full_path_only_the_catch_all_answers_still_joins_it():
    serves = [_s("/api/{_path:path}", line=1), _s("/api/v1/flows", line=9)]
    (edge,) = rj.join(serves, [_c("/api/v1/users/me")])
    assert edge.catch_all is True


# --- 4. a runtime base joins a fixed route, never a catch-all -------------------------

PY_CLIENT = (
    "import httpx\n"  # 1
    "def states(base_url):\n"  # 2
    "    return httpx.get(f'{base_url}/api/states')\n"  # 3
    "def flows(base_url):\n"  # 4
    "    return httpx.get(f'{base_url}/api/v1/flows')\n"  # 5
)
REL_CLIENT = "import httpx\ndef rel():\n    return httpx.get('/api/states')\n"  # call on line 3
TS_CLIENT = (
    "const viteHost = process.env.URL;\n"  # 1
    "export const src = `${viteHost}/api/client`;\n"  # 2
)


def test_a_runtime_base_call_joins_no_catch_all(tmp_path, monkeypatch):
    files = {
        "srv/__init__.py": "",
        "srv/app.py": CONTENT,
        "bundles/__init__.py": "",
        "bundles/ha.py": PY_CLIENT,
        "bundles/rel.py": REL_CLIENT,
        "web/page.ts": TS_CLIENT,
    }
    m = _map(tmp_path, monkeypatch, files)
    called = {(c.path, c.line) for c in m.calls}
    assert {("bundles/ha.py", 3), ("web/page.ts", 2)} <= called  # both are read as calls
    rows = _rows(m)
    catch = {c for c, _, ca in rows if ca}
    assert "bundles/ha.py:3" not in catch
    assert "web/page.ts:2" not in catch
    assert "bundles/rel.py:3" in catch  # guard: a relative call keeps its catch-all
    assert ("bundles/ha.py:5", "/api/v1/flows", False) in rows  # guard: base joins fixed


def test_a_symlinked_handler_file_is_never_read(tmp_path):
    # route_reject reads the handler's file from the checkout; a symlink out of it is
    # not followed, so its handler is not judged a reject (the catch-all stays served).
    from gingugu_xray import route_reject

    outside = tmp_path / "outside.py"
    outside.write_text("def h():\n    raise HTTPException(status_code=404)\n")
    root = tmp_path / "repo"
    root.mkdir()
    (root / "main.py").symlink_to(outside)
    assert route_reject.handler_rejects(root, "main.py", "h", {}) is False
    (root / "real.py").write_text(outside.read_text())
    assert route_reject.handler_rejects(root, "real.py", "h", {}) is True
