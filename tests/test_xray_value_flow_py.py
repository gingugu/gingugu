"""Value flow, Python: functions and classes used as values reach what they call.

Found on gingugu (2026-12-18 retest, memory 40cd3b69): the call graph recorded
calls only, so every reach that passed through a value was cut:

- A, a factory returns a closure: ``app.add_route("/derive", _derive(store))``
  starts at ``_derive``, whose own body calls nothing; the work is in the nested
  ``derive`` it returns. Rule: a def that names a nested def as a value
  (``return derive``, or any other value use) reaches it.
- B, a callback handed to a call: ``run_sync(dispatch, request)`` passes
  ``dispatch`` as an argument. Rule: a def used as a value in scope ``S`` (an
  argument, a dict/list/tuple/set element, a return value, the right side of an
  assignment) is reachable from ``S`` - the address-taken approximation.
- C, a parameter is called: ``_endpoint(run, ctx)`` returns ``handle``, which calls
  ``run(...)`` (inside a lambda). ``run`` is bound at each call site of
  ``_endpoint``: ``/a`` passes ``_run_a`` and ``/b`` passes ``_run_b``. Rule: a call
  to a parameter ``p`` of ``F`` (in ``F`` or a def nested in it) reaches the value
  passed as ``p`` where the walk entered ``F`` from - one level of context:
    * an entry whose handler is a factory call seeds that one call site (same
      file and line): ``/a`` reaches ``_run_a`` and not ``_run_b``;
    * following a call edge from ``n`` into ``F``: the values ``n`` passes as ``p``
      at any of its call sites to ``F`` (none named -> nothing is reached);
    * ``F`` (or a closure of it) reached with no context at all - seeded directly,
      or through a value edge: every value any site passes as ``p`` (the union).
  ``callers`` is context-free: a def bound to ``p`` anywhere has, as direct
  callers, the defs inside ``F`` that call ``p``.
- A class passed as a value to an external call (``ThreadingHTTPServer(addr,
  Handler)``): the library instantiates it and calls its methods, so the scope
  passing it reaches every method the class defines.

A path that uses any of these value edges is a may-path: ``surface.Reach`` gains
``by_value: bool = False``; the tool row carries ``"by_value": True`` only when
set (absent otherwise, so existing rows keep their exact shape), and the text adds
``", by value"`` after the hop count. ``EXTRACTOR_VERSION`` goes up: the walk's
records changed.
"""

from __future__ import annotations

import ast
import json

from gingugu.xray import extract, surface, surface_tool, symbols, symbols_model, symbols_walk
from gingugu.xray.resolve import ModuleIndex
from tests.test_xray_edit_hook import _repo

SERVER = (
    "import subprocess\n"  # 1
    "import anyio\n"  # 2
    "from starlette.applications import Starlette\n"  # 3
    "from app.work import dispatch\n"  # 4
    "\n"  # 5
    "def _run_a(ctx, args):\n"  # 6
    "    return subprocess.run(args)\n"  # 7
    "\n"  # 8
    "def _run_b(ctx, args):\n"  # 9
    "    return eval(args)\n"  # 10
    "\n"  # 11
    "def _endpoint(run, ctx):\n"  # 12
    "    async def handle(request):\n"  # 13
    "        return await anyio.to_thread.run_sync(lambda: run(ctx, request))\n"  # 14
    "    return handle\n"  # 15
    "\n"  # 16
    "def _derive(store):\n"  # 17
    "    async def derive(request):\n"  # 18
    "        return subprocess.Popen(store)\n"  # 19
    "    return derive\n"  # 20
    "\n"  # 21
    "async def ui(request):\n"  # 22
    "    return await anyio.to_thread.run_sync(dispatch, request)\n"  # 23
    "\n"  # 24
    "def build(ctx):\n"  # 25
    "    app = Starlette()\n"  # 26
    "    app.add_route('/a', _endpoint(_run_a, ctx))\n"  # 27
    "    app.add_route('/b', _endpoint(_run_b, ctx))\n"  # 28
    "    app.add_route('/derive', _derive(ctx))\n"  # 29
    "    app.add_route('/ui', ui)\n"  # 30
    "    return app\n"  # 31
)
FILES = {
    "app/__init__.py": "",
    "app/work.py": "import pickle\n\ndef dispatch(path):\n    return pickle.loads(path)\n",
    "app/server.py": SERVER,
}


def _sym(files: dict[str, str]):
    raws = {rel: symbols_walk.walk(ast.parse(src)) for rel, src in files.items()}
    for raw in raws.values():
        assert symbols_walk.valid(json.loads(json.dumps(raw)))
    return symbols.link(raws, ModuleIndex(list(files)))


def _at(sym) -> dict:
    at: dict = {}
    for path, caller, name, line in sym.sinks:
        at.setdefault((path, caller), []).append((name, line))
    return at


def _reach(files: dict[str, str]) -> dict[str, list[tuple]]:
    """route -> [(sink, via, by_value)] for every entry."""
    out = surface.build(_sym(files))
    return {
        e.route or e.handler: [(r.sink, r.via, r.by_value) for r in found]
        for e, found in out["entries"]
    }


def test_a_factory_entry_reaches_the_closure_it_returns():
    r = _reach(FILES)
    assert r["/derive"] == [("subprocess.Popen", ("_derive", "_derive.derive"), True)]


def test_a_callback_passed_to_an_external_call_is_reached():
    r = _reach(FILES)
    assert r["/ui"] == [("pickle.loads", ("ui", "dispatch"), True)]


def test_a_called_parameter_binds_per_call_site():
    r = _reach(FILES)
    assert r["/a"] == [("subprocess.run", ("_endpoint", "_endpoint.handle", "_run_a"), True)]
    assert r["/b"] == [("eval", ("_endpoint", "_endpoint.handle", "_run_b"), True)]


def test_a_caller_that_binds_nothing_named_reaches_nothing_through_the_parameter():
    files = {
        **FILES,
        "app/cli.py": (
            "from app.server import _endpoint\n"
            "import click\n"
            "@click.command()\n"
            "def go():\n"
            "    _endpoint(None, None)\n"  # binds run to nothing it can name
        ),
    }
    # go -> _endpoint (context: go) -> handle -> run: go binds no def, so nothing
    # is invented for it - not the union of what the server's sites pass.
    assert _reach(files)["go"] == []


def test_with_no_context_every_bound_value_is_reached_and_callers_say_so():
    sym = _sym(FILES)
    seeded = symbols_model.Entry(
        "app/server.py",
        "x",
        "http",
        13,
        "_endpoint.handle",
        (("app/server.py", "_endpoint.handle"),),
    )
    sinks = {r.sink for r in surface.reach(seeded, surface._adjacency(sym), _at(sym))}
    assert sinks == {"subprocess.run", "eval"}
    got = symbols.callers(sym, "app/server.py", "_run_a")
    assert ("app/server.py", "_endpoint.handle") in {
        (d["path"], d["symbol"]) for d in got["direct"]
    }
    got = symbols.callers(sym, "app/server.py", "_run_b")
    assert ("app/server.py", "_endpoint.handle") in {
        (d["path"], d["symbol"]) for d in got["direct"]
    }


def test_values_in_a_dispatch_dict_and_a_returned_lambda_are_reached():
    files = {
        "app/__init__.py": "",
        "app/routes.py": (
            "import subprocess, pickle\n"
            "from starlette.applications import Starlette\n"
            "def _a(req):\n    return subprocess.run(req)\n"
            "def _b(req):\n    return pickle.loads(req)\n"
            "TABLE = {'/a': _a, '/b': _b}\n"
            "def build():\n"
            "    app = Starlette()\n"
            "    for path, fn in TABLE.items():\n"
            "        app.add_route(path, fn)\n"
            "    return app\n"
            "def pick(name):\n"
            "    handlers = [_a, _b]\n"
            "    return handlers[0]\n"
        ),
    }
    sym = _sym(files)
    got = symbols.callers(sym, "app/routes.py", "_a")
    assert {(d["path"], d["symbol"]) for d in got["direct"]} >= {("app/routes.py", "pick")}


def test_a_class_passed_to_an_external_constructor_reaches_its_methods():
    files = {
        "app/__init__.py": "",
        "app/web.py": (
            "import subprocess\n"
            "from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\n"
            "class Handler(BaseHTTPRequestHandler):\n"
            "    def do_GET(self):\n"
            "        subprocess.run(['ls'])\n"
            "def build(port):\n"
            "    return ThreadingHTTPServer(('', port), Handler)\n"
        ),
        "app/main.py": (
            "from app import web\n"
            "def main():\n"
            "    web.build(1).serve_forever()\n"
            "if __name__ == '__main__':\n"
            "    main()\n"
        ),
    }
    r = _reach(files)  # the __main__ block is an inline entry: its key is "<module>"
    assert r["<module>"] == [
        ("subprocess.run", ("main", "build", "Handler", "Handler.do_GET"), True)
    ]


def test_plain_calls_are_not_marked_by_value():
    r = _reach(
        {
            "app/__init__.py": "",
            "app/s.py": (
                "import subprocess\nfrom fastapi import FastAPI\napp = FastAPI()\n"
                "def _go():\n    subprocess.run(['x'])\n"
                "@app.get('/x')\ndef x():\n    _go()\n"
            ),
        }
    )
    assert r["/x"] == [("subprocess.run", ("x", "_go"), False)]


def test_the_tool_row_and_text_say_by_value(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    repo = _repo(tmp_path, FILES)
    out = surface_tool.answer(str(repo))
    rows = {e["route"]: e for e in out["entries"]}
    (reach,) = rows["/derive"]["reach"]
    assert reach["by_value"] is True
    assert "(1 hop: _derive > _derive.derive, by value)" in out["text"]


def test_the_extractor_version_moved():
    assert extract.EXTRACTOR_VERSION >= 13


def test_a_name_that_is_not_a_def_adds_nothing():
    sym = _sym(
        {
            "app/__init__.py": "",
            "app/x.py": "X = 1\ndef f(cb):\n    cb()\ndef g():\n    f(X)\n    f(print)\n",
        }
    )
    assert not any(k[3] in ("X", "print") for k in sym.edges)
