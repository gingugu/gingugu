"""Catch-all routes match many segments; an expected path in a test is not a call.

Found on gingugu (2026-12-18, memory 40cd3b69): ``GET /ui/api/{rest:path}``
(serve_ui.py) answers ``/ui/api/memory/<id>``, but every parameter form was
normalised to ``*`` and ``*`` matches exactly one segment, so the calls showed
as "served nowhere here".

**F. A rest parameter.** ``links.model.REST`` (``"**"``) is what ``norm_route``
makes of a parameter that spans segments, when it is the LAST segment:

    starlette/fastapi ``{x:path}``; flask/werkzeug/django ``<path:x>``;
    express ``*``, ``*name``, ``{*name}``, ``(.*)``, ``:x*``, ``:x(.*)``;
    Go 1.22 ``{x...}``; gin/echo ``*name``; chi ``*``; Next.js ``[...x]``, ``[[...x]]``.

Anywhere but last it is an ordinary parameter (``*``). ``REST`` matches zero or
more segments. It is not a name: ``concrete`` does not count it, so ``/**`` and
``/{x:path}`` alone join nothing (``serve`` drops a route with no name).
On the call side a mention's ``**`` is read as ``*``. A route ending in ``REST``
ranks below every route that matches with fixed length (most specific wins).
A partial route (runtime ``{prefix}``) whose tail ends in ``REST`` matches when the
tail's fixed part appears, after the head, followed by anything.

Go ``net/http`` ServeMux (package-level ``http.Handle``/``http.HandleFunc``, or a
receiver assigned from ``http.NewServeMux()``): a pattern ending in ``/`` (other than
``/`` itself) is a subtree, so its route is ``<pattern>{rest...}``. Other routers'
trailing slashes (gorilla ``mux.Router.HandleFunc``) stay exact.

**G. An expectation is not a call.** In a test file, a route literal that is an
operand of ``==``/``!=``/``in`` (also inside ``[``/``(``, f/b/r-prefixed) or the
expected argument of ``assertEqual``/``toEqual``/``toBe``/``toStrictEqual`` is not
a ROUTE mention. ``client.get("/x").status_code == 200`` still is: the literal is
the call's argument, not the comparison's operand.
"""

from __future__ import annotations

from gingugu.xray import route_join as rj
from gingugu.xray import surface_tool
from gingugu.xray.links import mentions, model
from gingugu.xray.route_join import Call
from tests.test_xray_edit_hook import _repo


def test_rest_forms_normalise_to_rest_when_last():
    for raw in (
        "/ui/api/{rest:path}",
        "/files/<path:p>",
        "/files/*",
        "/files/*splat",
        "/files/{*splat}",
        "/files/(.*)",
        "/files/:p*",
        "/files/:p(.*)",
        "/files/{p...}",
        "/files/*filepath",
        "/docs/[...slug]",
        "/docs/[[...slug]]",
    ):
        got = model.norm_route(raw)
        assert got is not None and got.endswith("/" + model.REST), raw
    assert model.norm_route("/a/{p:path}/b") == "/a/*/b"
    assert model.norm_route("/users/{id}") == "/users/*"
    assert model.norm_route("/users/[id]") == "/users/*"
    assert model.concrete("/ui/api/" + model.REST) == 2


def _s(route, path="srv/app.py", line=1, method="GET"):
    return rj.serve(route, path, line, method)


def _c(key, path="web/api.ts", line=5):
    return Call(model.norm_route(key), path, line, "")


def test_a_rest_route_answers_deeper_calls_and_the_bare_prefix():
    serves = [_s("/ui/api/{rest:path}")]
    calls = [_c("/ui/api/memory/{id}"), _c("/ui/api/stats"), _c("/ui/api")]
    edges = rj.join(serves, calls)
    assert sorted(e.call.key for e in edges) == ["/ui/api", "/ui/api/memory/*", "/ui/api/stats"]
    assert rj.unserved(serves, calls, edges) == []


def test_a_fixed_route_wins_over_a_rest_route():
    serves = [_s("/ui/api/{rest:path}", line=1), _s("/ui/api/memory/{id}", line=9)]
    edges = rj.join(serves, [_c("/ui/api/memory/{id}")])
    assert [(e.serve.line, e.ambiguous) for e in edges] == [(9, False)]


def test_a_rest_route_with_no_name_joins_nothing():
    assert _s("/{rest:path}") is None
    assert _s("/*") is None


def test_a_partial_route_ending_in_rest():
    serves = [_s("/api/{prefix}/files/{p:path}")]
    edges = rj.join(serves, [_c("/api/v1/files/a/b.txt")])
    assert [e.exact for e in edges] == [False]


def test_go_servemux_subtree_and_gorilla_exact(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    files = {
        "go.mod": "module example.com/x\n\ngo 1.22\n",
        "srv/main.go": (
            "package main\n\n"
            'import (\n    "net/http"\n    "github.com/gorilla/mux"\n)\n\n'
            "func h(w http.ResponseWriter, r *http.Request) {}\n\n"
            "func main() {\n"
            '    http.HandleFunc("/static/", h)\n'
            "    m := http.NewServeMux()\n"
            '    m.HandleFunc("/files/", h)\n'
            "    r := mux.NewRouter()\n"
            '    r.HandleFunc("/exact/", h)\n'
            '    http.ListenAndServe(":8080", m)\n'
            "}\n"
        ),
    }
    routes = {e["route"] for e in surface_tool.answer(str(_repo(tmp_path, files)))["entries"]}
    assert {"/static/{rest...}", "/files/{rest...}", "/exact/"} <= routes


def _routes(files):
    return {(f.key, f.line) for f in mentions.extract(files) if f.kind == model.ROUTE}


def test_an_expected_path_in_a_test_is_not_a_call():
    src = (
        "def test_x(client, brain):\n"  # 1
        '    assert client.get("/ui/api/stats").status_code == 200\n'  # 2
        '    assert [p for p, _ in brain.seen] == [f"/ui/api/memory/{rule}"]\n'  # 3
        '    assert brain.last != "/ui/api/other"\n'  # 4
        '    assert "/ui/api/listed" in brain.seen\n'  # 5
        '    self.assertEqual(brain.path, "/ui/api/eq")\n'  # 6
    )
    got = _routes({"tests/test_proxy.py": src})
    assert got == {("/ui/api/stats", 2)}


def test_a_comparison_outside_tests_still_counts():
    src = 'if request.path == "/ui/api/stats":\n    pass\n'
    assert _routes({"app/mw.py": src}) == {("/ui/api/stats", 1)}


def test_jest_expectations_are_not_calls():
    src = (
        "it('x', async () => {\n"  # 1
        "  await fetch('/api/items/list');\n"  # 2
        "  expect(seen.url).toBe('/api/items/expected');\n"  # 3
        "  expect(paths).toEqual(['/api/items/also']);\n"  # 4
        "});\n"
    )
    assert _routes({"web/items.test.ts": src}) == {("/api/items/list", 2)}
