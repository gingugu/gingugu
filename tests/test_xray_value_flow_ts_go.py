"""Value flow, TS/JS and Go: the Python rules (test_xray_value_flow_py) in both.

Measured 2026-12-18 on a fixture (memory 40cd3b69 follow-up):

- TS ``app.get('/a', asyncHandler(runA))`` and ``app.get('/derive', makeDerive('s'))``
  made no entry at all: ``ts_surface_walk._handlers`` takes an inline function or a
  name-shaped last argument, never a call. ``app.get('/ui', ui)`` reached nothing:
  ``setImmediate(dispatch, req)`` hands ``dispatch`` over as a value.
- Go ``http.HandleFunc("/derive", derive("s"))`` made no entry: ``_wrapped`` looks
  only at a call's first argument and finds a string. (``mw(runA)`` already resolves
  to ``runA``, but ``mw``'s own work is not reached.)

Rules, both languages:

- A handler argument that is a call is unwrapped as Go already does (first
  argument, at most 4 calls deep) - now in TS too. When nothing handler-shaped is
  inside, the outermost call is a **factory** candidate: a new walk record
  ``factories`` (``[scope, label, form, x, y, line, method, route, recv]``; the
  existing ``entries`` record is unchanged), promoted by the linker to an entry
  whose handler is the factory when ``x``/``y`` resolves to a repo definition and
  dropped otherwise. Its call site (file, line) seeds parameter binding.
- When a handler is found through wrappers, the outermost wrapper that resolves to
  a repo definition is a start node too, with that call site.
- A function name used as a value (an argument, an array/object element, a return
  value, an assignment) is reachable from the scope that names it; a called
  parameter binds per call site as in Python. TS/JS anonymous functions and Go
  function literals open no scope, so a returned closure's calls already belong to
  the factory: binding the factory's parameters is what matters.
- A path through any value edge is ``by_value``.
"""

from __future__ import annotations

import pytest

from gingugu.xray import surface_tool
from tests.test_xray_edit_hook import _repo

TS = {
    "package.json": '{"name": "x", "dependencies": {"express": "4"}}\n',
    "src/app.ts": (
        "import express from 'express';\n"
        "import { exec } from 'child_process';\n"
        "function asyncHandler(fn: any) {\n"
        "  return (req: any, res: any) => fn(req, res);\n"
        "}\n"
        "function runA(req: any, res: any) { exec('a'); }\n"
        "function runB(req: any, res: any) { eval('b'); }\n"
        "function makeDerive(store: any) {\n"
        "  return (req: any, res: any) => { exec(store); };\n"
        "}\n"
        "function dispatch(req: any) { exec('d'); }\n"
        "function ui(req: any, res: any) { setImmediate(dispatch, req); }\n"
        "const app = express();\n"
        "app.get('/a', asyncHandler(runA));\n"
        "app.get('/b', asyncHandler(runB));\n"
        "app.get('/derive', makeDerive('s'));\n"
        "app.get('/ui', ui);\n"
    ),
}

GO = {
    "go.mod": "module example.com/x\n\ngo 1.22\n",
    "srv/main.go": (
        "package main\n\n"
        'import (\n    "net/http"\n    "os"\n    "os/exec"\n)\n\n'
        'func runA(w http.ResponseWriter, r *http.Request) { exec.Command("a").Run() }\n'
        'func runB(w http.ResponseWriter, r *http.Request) { os.RemoveAll("x") }\n'
        "func mw(next http.HandlerFunc) http.HandlerFunc {\n"
        '    exec.Command("audit").Run()\n'
        "    return func(w http.ResponseWriter, r *http.Request) { next(w, r) }\n"
        "}\n"
        "func derive(store string) http.HandlerFunc {\n"
        "    return func(w http.ResponseWriter, r *http.Request) { exec.Command(store).Run() }\n"
        "}\n"
        "func main() {\n"
        '    http.HandleFunc("/a", mw(runA))\n'
        '    http.HandleFunc("/b", mw(runB))\n'
        '    http.HandleFunc("/derive", derive("s"))\n'
        '    http.ListenAndServe(":8080", nil)\n'
        "}\n"
    ),
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def _by_route(tmp_path, files) -> dict[str, dict]:
    out = surface_tool.answer(str(_repo(tmp_path, files)))
    return {e["route"]: e for e in out["entries"] if e["route"]}


def _sinks(entry) -> set[str]:
    return {r["sink"] for r in entry["reach"]}


def test_ts_a_wrapped_handler_is_an_entry_bound_per_route(tmp_path, env):
    r = _by_route(tmp_path, TS)
    assert _sinks(r["/a"]) == {"child_process.exec"}
    assert _sinks(r["/b"]) == {"eval"}


def test_ts_a_factory_call_is_an_entry_reaching_its_closure(tmp_path, env):
    r = _by_route(tmp_path, TS)
    assert r["/derive"]["handler"] == "makeDerive"
    assert _sinks(r["/derive"]) == {"child_process.exec"}


def test_ts_a_callback_handed_to_a_builtin_is_reached(tmp_path, env):
    r = _by_route(tmp_path, TS)
    (reach,) = r["/ui"]["reach"]
    assert (reach["sink"], reach["via"], reach.get("by_value")) == (
        "child_process.exec",
        ["ui", "dispatch"],
        True,
    )


def test_go_a_factory_call_is_an_entry(tmp_path, env):
    r = _by_route(tmp_path, GO)
    assert r["/derive"]["handler"] == "derive"
    assert _sinks(r["/derive"]) == {"os/exec.Command"}


def test_go_the_wrapper_is_reached_and_the_wrapped_handler_bound_per_route(tmp_path, env):
    r = _by_route(tmp_path, GO)
    a, b = _sinks(r["/a"]), _sinks(r["/b"])
    assert "os/exec.Command" in a  # runA, and mw's own audit
    assert "os.RemoveAll" in b and "os.RemoveAll" not in a
    audit = [x for x in r["/b"]["reach"] if x["sink"] == "os/exec.Command"]
    assert audit and audit[0]["symbol"] == "mw"  # /b runs no command but mw's
