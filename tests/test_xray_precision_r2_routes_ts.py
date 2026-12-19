"""Precision round 2, routes (TS/JS): served routes X-ray failed to read.

Blind sample 2 (2026-12-18, tip 14b3756), two Flowise ``unserved`` rows:

1. **A route path that is a constant.** ``ts_surface_walk._entry`` makes an entry only
   when the path argument is a ``string``/``template_string`` node; any other node
   returns. Flowise ``enterprise/sso/Auth0SSO.ts:107``
   ``this.app.get(Auth0SSO.CALLBACK_URI, ...)`` with ``static CALLBACK_URI =
   '/api/v1/auth0/callback'`` (line 41) is never served, so ``utils/XSS.ts:50``
   ``'/api/v1/auth0/callback'`` looked unserved. Read as the literal: a same-file
   ``const NAME = '<literal>'`` (never reassigned: ``const`` only), and
   ``Cls.NAME`` where class ``Cls`` in the same file declares
   ``static NAME = '<literal>'`` (``readonly`` too).
2. **``app.use(path, inlineHandler)`` serves ``path``.** Express ``use`` with a path
   and a handler function answers that path (and below it). Flowise
   ``metrics/Prometheus.ts:120`` ``this.app.use('/api/v1/metrics', async (req, res)
   => ...)`` - ``use`` is not an HTTP verb (``surface_catalog._JS_VERBS``) and
   ``ts_surface_mounts`` takes ``use`` only with a router child, so the route was
   never served and the same file's literal looked unserved.

Guards: a path that is a parameter or a reassigned ``let`` is no route; a static
on ANOTHER class is not borrowed; ``app.use(middleware())`` with no path makes no
entry; ``app.use('/api', router)`` stays a mount, not an entry; ``app.use('/s',
express.static('p'))`` (a call, not an inline function) makes no entry.
"""

from __future__ import annotations

from gingugu.xray.lang import typescript

A = typescript.ADAPTER

EXPRESS = "import express from 'express'\nconst app = express()\n"
H = "(req, res) => res.send(1)"


def _routes(files: dict[str, str]) -> list[tuple[str, str]]:
    sym = A.extract({k: v.encode() for k, v in files.items()}, {}).symbols
    return sorted((e.path, e.route) for e in sym.entries if e.kind == "http")


# --- 1. a constant path ----------------------------------------------------------------


def test_a_same_file_const_path():
    src = EXPRESS + f"const HEALTH = '/healthz'\napp.get(HEALTH, {H})\n"
    assert _routes({"s.ts": src}) == [("s.ts", "/healthz")]


def test_a_static_class_member_path():
    src = (
        "class Auth0SSO {\n"
        "  static LOGIN_URI = '/api/v1/auth0/login'\n"
        "  static readonly CALLBACK_URI = '/api/v1/auth0/callback'\n"
        "  init() {\n"
        f"    this.app.get(Auth0SSO.LOGIN_URI, {H})\n"
        f"    this.app.get(Auth0SSO.CALLBACK_URI, {H})\n"
        "  }\n"
        "}\n"
    )
    assert _routes({"sso.ts": src}) == [
        ("sso.ts", "/api/v1/auth0/callback"),
        ("sso.ts", "/api/v1/auth0/login"),
    ]


def test_guard_a_parameter_or_a_let_path_is_no_route():
    src = EXPRESS + (
        f"function mount(p) {{ app.get(p, {H}) }}\n" f"let P = '/a'\nP = '/b'\napp.get(P, {H})\n"
    )
    assert [r for r in _routes({"s.ts": src}) if r[1]] == []


def test_guard_a_static_on_another_class_is_not_borrowed():
    src = (
        "class Other {\n  static URI = '/x'\n}\n"
        "class S {\n  init() {\n"
        f"    this.app.get(Missing.URI, {H})\n"
        "  }\n}\n"
    )
    assert [r for r in _routes({"s.ts": src}) if r[1]] == []


# --- 2. app.use(path, inline handler) --------------------------------------------------


def test_use_with_a_path_and_an_inline_handler_serves_the_path():
    src = (
        "class Prometheus {\n  setup() {\n"
        "    this.app.use('/api/v1/metrics', async (req, res) => { res.send(1) })\n"
        "  }\n}\n"
    )
    assert _routes({"metrics/Prometheus.ts": src}) == [("metrics/Prometheus.ts", "/api/v1/metrics")]


def test_use_on_an_express_app_with_a_function_handler():
    src = EXPRESS + "app.use('/hooks', function (req, res) { res.end() })\n"
    assert _routes({"s.ts": src}) == [("s.ts", "/hooks")]


def test_guard_use_without_a_path_or_with_a_router_or_a_call_makes_no_entry():
    src = EXPRESS + (
        "import { Router } from 'express'\n"
        "const router = Router()\n"
        "app.use(express.json())\n"
        "app.use(cors())\n"
        "app.use('/api', router)\n"
        "app.use('/static', express.static('public'))\n"
    )
    assert _routes({"s.ts": src}) == []
