"""Every reach consumer follows value edges the way ``surface.reach`` does.

Unit 4 taught ``surface.reach`` the value edges (callbacks, returned closures, bound
parameters, one level of context). Two other walks still built their own
call-only adjacency (``surface._adjacency``) and so disagreed with the surface map:

- ``dep_reach`` (``code_xray deps symbol=<pkg>``, compromise reach):
  ``exposed_entries``/``exposed`` list the entry points whose reach touches the
  package's importing files; a file reached only by value was missed.
- ``surface_hook`` (the after-edit note): "``q`` is on a path from <entry> to <sink>"
  walked ``_reach_of`` over call edges only.

Rule: one reach walk, the context-aware one, serves all three; an entry's reach set is
the same everywhere. A hit through a value edge carries ``by_value`` as in surface.

Also pinned here (d): a factory call seeds its call site even when the registration
spans several lines - the factory call sits on a later line than the entry
(``app.add_route(\\n PATH,\\n make(h),\\n)``, or a dict value on the line after its
key). Seeding matches the factory call inside the registration's span, not on the
entry's line.
"""

from __future__ import annotations

import ast

from gingugu.xray import dep_reach, edit_note, surface, symbols, symbols_walk
from gingugu.xray.resolve import ModuleIndex
from tests.test_xray_edit_hook import _repo
from tests.test_xray_surface_hooks import _edited, _surface, _warm, state  # noqa: F401


def _sym(files):
    raws = {rel: symbols_walk.walk(ast.parse(src)) for rel, src in files.items()}
    return symbols.link(raws, ModuleIndex(list(files)))


FILES = {
    "app/__init__.py": "",
    "app/load.py": "import yaml\n\ndef parse(text):\n    return yaml.load(text)\n",
    "app/b.py": "import pickle\n\ndef _run_b(ctx, args):\n    return pickle.loads(args)\n",
    "app/server.py": (
        "import subprocess\n"  # 1
        "import anyio\n"  # 2
        "from starlette.applications import Starlette\n"  # 3
        "from app.load import parse\n"  # 4
        "from app.b import _run_b\n"  # 5
        "\n"  # 6
        "def _run_a(ctx, args):\n"  # 7
        "    return subprocess.run(args)\n"  # 8
        "\n"  # 9
        "def _endpoint(run, ctx):\n"  # 10
        "    async def handle(request):\n"  # 11
        "        return await anyio.to_thread.run_sync(lambda: run(ctx, request))\n"  # 12
        "    return handle\n"  # 13
        "\n"  # 14
        "async def ui(request):\n"  # 15
        "    return await anyio.to_thread.run_sync(parse, request)\n"  # 16
        "\n"  # 17
        "def build(ctx):\n"  # 18
        "    app = Starlette()\n"  # 19
        "    app.add_route('/a', _endpoint(_run_a, ctx))\n"  # 20
        "    app.add_route(\n"  # 21
        "        '/b',\n"  # 22
        "        _endpoint(_run_b, ctx),\n"  # 23
        "    )\n"  # 24
        "    app.add_route('/ui', ui)\n"  # 25
        "    return app\n"  # 26
    ),
}


def test_compromise_reach_follows_a_callback():
    hits = {h["name"]: h for h in dep_reach.exposed(_sym(FILES), {"app/load.py"})}
    assert set(hits) == {"GET /ui"}
    assert hits["GET /ui"]["via"] == ["ui", "parse"] and hits["GET /ui"]["by_value"] is True


def test_compromise_reach_keeps_per_route_binding():
    hits = {h["name"] for h in dep_reach.exposed(_sym(FILES), {"app/b.py"})}
    assert hits == {"GET /b"}  # /a binds _run_a: it never reaches app/b.py


def test_exposed_entries_counts_agree():
    rows = [{"_files": ["app/load.py"]}, {"_files": ["app/b.py"]}]
    dep_reach.exposed_entries(rows, _sym(FILES), lambda p: True)
    assert [r["exposed_entries"] for r in rows] == [1, 1]  # /ui; /b (not /a)


def test_a_multi_line_registration_seeds_its_factory_call():
    out = surface.build(_sym(FILES))
    reach = {e.route: {r.sink for r in found} for e, found in out["entries"]}
    assert reach["/a"] == {"subprocess.run"}
    assert reach["/b"] == {"pickle.loads"}  # the factory call is on line 23, the entry on 21


def test_a_route_table_value_on_the_line_after_its_key_seeds_too():
    files = {
        **FILES,
        "app/table.py": (
            "from starlette.applications import Starlette\n"
            "from app.server import _endpoint, _run_a\n"
            "from app.b import _run_b\n"
            "def routes(ctx):\n"
            "    return {\n"
            '        "/ta":\n'
            "            _endpoint(_run_a, ctx),\n"
            '        "/tb": _endpoint(\n'
            "            _run_b, ctx),\n"
            "    }\n"
            "def serve(ctx):\n"
            "    app = Starlette()\n"
            "    for path, h in routes(ctx).items():\n"
            "        app.add_route(path, h)\n"
        ),
    }
    out = surface.build(_sym(files))
    reach = {e.route: {r.sink for r in found} for e, found in out["entries"]}
    assert reach.get("/ta") == {"subprocess.run"}
    assert reach.get("/tb") == {"pickle.loads"}


def test_the_hook_path_line_agrees_with_the_surface(tmp_path, state):  # noqa: F811
    repo = _repo(tmp_path, FILES)
    _warm(repo, state, "app/load.py")
    text = edit_note.check(
        _edited(
            repo,
            "app/load.py",
            "    return yaml.load(text)\n",
            "    t = text\n    return yaml.load(t)\n",
        ),
        state,
    )
    lines = _surface(text)
    assert any("`parse` is on a path from http GET /ui" in ln for ln in lines), lines
