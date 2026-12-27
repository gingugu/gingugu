"""Precision round, Go reach: three over-approximations behind gitea's wrong rows.

Blind sample 2026-12-18 (x-ray 998bae1, memory 90fa9c46); the gitea rows of
by_value, by_interface and reach_first come from three shapes, all reproduced here:

(a) an INSTANCE passed to an external call fans out to every method of its type.
    ``PackageSnapshot(ctx *context.Context)`` hands ``ctx`` to a library; the type
    escapes, ``symbols_flow._methods`` gives the type node an edge to every method, and
    the handler "reaches" ``Context.DoerNeedTwoFactorAuth`` (and from there a session
    store) though it never calls it:
    ``PackageSnapshot > Context > Context.DoerNeedTwoFactorAuth > mockMemStore.Get``.
    An instance escape keeps feeding ``unused`` (test_xray_unused_escape: a library
    may call a public method), but it is not a path for reach.
(b) a function in a template func map is reached by every page render.
    ``newFuncMapWebPage`` returns ``map[string]any{"MirrorRemoteAddress":
    mirrorRemoteAddress, ...}``; the map is handed to ``html/template``, which calls
    an entry only when a template names it. Every ``ctx.HTML`` (every 500 page:
    ``ServerErrorAuto > Context.HTML > pageRenderer.HTML > TemplateLookup > funcMap``)
    "reaches" ``exec.Command`` in ``mirrorRemoteAddress``. The Go side cannot see
    which template runs, so a func-map value is not a reach edge (it is still a use:
    the function is never ``dead``).
(c) interface dispatch to an implementer only tests construct.
    ``modules/session/mem.go`` defines ``mockMemStore`` in a production file, but its
    only constructor ``NewMockMemStore`` is called only from ``*_test.go``; the
    ``var _ Store = (*mockMemStore)(nil)`` line is a compile-time assertion, not a
    construction. ``ctx.Session.Get`` links to ``mockMemStore.Get`` and every
    handler that checks 2FA "reaches" ``gob.NewDecoder``.

Each test also pins the nearby correct edge, so a fix cannot pass by cutting it.
"""

from __future__ import annotations

import pytest

from gingugu.xray import surface, unused_tool
from gingugu.xray.lang import golang
from tests.test_xray_edit_hook import _repo

GOMOD = {"go.mod": b"module example.com/m\n\ngo 1.22\n"}

FILES = {
    "modules/session/store.go": (
        "package session\n\ntype Store interface {\n"
        "\tGet(key any) any\n\tSet(key, v any) error\n}\n"
    ),
    "modules/session/mem.go": (
        'package session\n\nimport "encoding/gob"\n\n'
        "type mockMemStore struct {\n\tdata map[any][]byte\n}\n\n"
        "var _ Store = (*mockMemStore)(nil)\n\n"
        "func NewMockMemStore(sid string) Store {\n"
        "\treturn &mockMemStore{data: map[any][]byte{}}\n}\n\n"
        "func (m *mockMemStore) Set(key, v any) error { return nil }\n\n"
        "func (m *mockMemStore) Get(key any) any {\n\tgob.NewDecoder(nil)\n\treturn nil\n}\n"
    ),
    "modules/session/db.go": (
        'package session\n\nimport "os"\n\n'
        "type dbStore struct{}\n\n"
        "func NewDBStore() Store {\n\treturn &dbStore{}\n}\n\n"
        "func (s *dbStore) Set(key, v any) error { return nil }\n\n"
        'func (s *dbStore) Get(key any) any {\n\tos.WriteFile("s", nil, 0o600)\n\treturn nil\n}\n'
    ),
    "modules/session/mem_test.go": (
        'package session\n\nimport "testing"\n\n'
        'func TestMem(t *testing.T) {\n\ts := NewMockMemStore("x")\n\ts.Get(1)\n}\n'
    ),
    "modules/templates/page.go": (
        'package templates\n\nimport (\n\t"html/template"\n\t"io"\n\t"os/exec"\n)\n\n'
        "type PageRenderer struct{}\n\n"
        "func mirrorRemoteAddress(name string) string {\n"
        '\tout, _ := exec.Command("git", name).Output()\n\treturn string(out)\n}\n\n'
        "func newFuncMap() template.FuncMap {\n\treturn map[string]any{\n"
        '\t\t"MirrorRemoteAddress": mirrorRemoteAddress,\n\t}\n}\n\n'
        "func (r *PageRenderer) funcMap() template.FuncMap {\n"
        "\tfm := newFuncMap()\n\treturn fm\n}\n\n"
        "func (r *PageRenderer) HTML(w io.Writer, name string) error {\n"
        '\tt := template.Must(template.New(name).Funcs(r.funcMap()).Parse("x"))\n'
        "\treturn t.Execute(w, nil)\n}\n"
    ),
    "services/context/context.go": (
        'package context\n\nimport (\n\t"net/http"\n\t"os"\n\t"sync"\n\n'
        '\t"example.com/m/modules/session"\n\t"example.com/m/modules/templates"\n)\n\n'
        "type Context struct {\n\tResp    http.ResponseWriter\n"
        "\tSession session.Store\n\tRender  *templates.PageRenderer\n}\n\n"
        "func (ctx *Context) DoerNeedTwoFactorAuth() bool {\n"
        '\treturn ctx.Session.Get("k") == false\n}\n\n'
        'func (ctx *Context) Wipe() {\n\tos.RemoveAll("/tmp/x")\n}\n\n'
        "func (ctx *Context) HTML(name string) {\n\tctx.Render.HTML(ctx.Resp, name)\n}\n\n"
        'func (ctx *Context) ServerErrorAuto(err error) {\n\tctx.HTML("status/500")\n}\n\n'
        'func initKeys() {\n\tos.Chmod("/keys", 0o600)\n}\n\n'
        "var once sync.Once\n\n"
        "func (ctx *Context) Boot() {\n\tonce.Do(initKeys)\n}\n"
    ),
    "routers/web/web.go": (
        'package web\n\nimport (\n\t"log/slog"\n\n\t"github.com/go-chi/chi/v5"\n\n'
        '\t"example.com/m/modules/session"\n\t"example.com/m/services/context"\n)\n\n'
        'func PackageSnapshot(ctx *context.Context) {\n\tslog.Info("x", "ctx", ctx)\n}\n\n'
        "func OAuthEdit(ctx *context.Context) {\n"
        "\tif ctx.DoerNeedTwoFactorAuth() {\n\t\treturn\n\t}\n}\n\n"
        "func Purge(ctx *context.Context) {\n\tctx.Wipe()\n}\n\n"
        "func Unlock(ctx *context.Context) {\n\tctx.ServerErrorAuto(nil)\n}\n\n"
        "func Boot(ctx *context.Context) {\n\tctx.Boot()\n}\n\n"
        "func Routes(r chi.Router) {\n\t_ = session.NewDBStore()\n"
        '\tr.Get("/snapshot", PackageSnapshot)\n\tr.Post("/oauth", OAuthEdit)\n'
        '\tr.Post("/purge", Purge)\n\tr.Post("/unlock", Unlock)\n\tr.Post("/boot", Boot)\n}\n'
    ),
}


def _sym(files=FILES):
    return golang.ADAPTER.extract({k: v.encode() for k, v in files.items()}, GOMOD).symbols


def _reach(files=FILES) -> dict[str, list[tuple]]:
    """route -> [(sink, via)]."""
    out = surface.build(_sym(files))
    return {e.route or e.handler: [(r.sink, r.via) for r in found] for e, found in out["entries"]}


def _through(rows: list[tuple], qual: str) -> bool:
    return any(qual in via for _, via in rows)


def _sinks(rows: list[tuple]) -> set[str]:
    return {s for s, _ in rows}


# --- (a) an instance handed to a library does not fan out to its type's methods ------


def test_a_handler_that_passes_its_context_to_a_library_reaches_none_of_its_methods():
    r = _reach()
    for method in ("Context.Wipe", "Context.DoerNeedTwoFactorAuth", "Context.ServerErrorAuto"):
        assert not _through(r["/snapshot"], method), (method, r["/snapshot"])
    assert r["/snapshot"] == []


def test_guard_a_direct_method_call_still_reaches_its_sink():
    r = _reach()
    assert ("os.RemoveAll", ("Purge", "Context.Wipe")) in r["/purge"]


# --- (b) a template func map is not a reach edge from the render ----------------------


def test_a_page_render_does_not_reach_the_functions_in_its_func_map():
    r = _reach()
    assert not _through(r["/unlock"], "mirrorRemoteAddress"), r["/unlock"]
    assert "os/exec.Command" not in _sinks(r["/unlock"])


def test_guard_a_callback_handed_straight_to_a_library_is_still_reached():
    r = _reach()
    assert any(s == "os.Chmod" and "initKeys" in via for s, via in r["/boot"]), r["/boot"]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def test_guard_a_func_map_value_is_still_used_not_dead(tmp_path, env):
    files = {**{k: v.decode() for k, v in GOMOD.items()}, **FILES}
    out = unused_tool.answer(str(_repo(tmp_path, files)), None, 200)
    rows = {r["symbol"]: r for r in out["unused"]}
    assert rows.get("mirrorRemoteAddress", {}).get("label") != "dead"


# --- (c) interface dispatch skips implementers only tests construct -------------------


def _virtual(sym, path, qual):
    return {(k[2], k[3]) for k in sym.virtual if (k[0], k[1]) == (path, qual)}


def test_an_interface_call_does_not_link_an_implementer_only_tests_construct():
    got = _virtual(_sym(), "services/context/context.go", "Context.DoerNeedTwoFactorAuth")
    assert ("modules/session/mem.go", "mockMemStore.Get") not in got


def test_guard_the_production_implementer_is_still_linked():
    got = _virtual(_sym(), "services/context/context.go", "Context.DoerNeedTwoFactorAuth")
    assert ("modules/session/db.go", "dbStore.Get") in got


def test_a_2fa_check_reaches_the_real_store_not_the_test_mock():
    r = _reach()
    assert "encoding/gob.NewDecoder" not in _sinks(r["/oauth"]), r["/oauth"]
    assert "os.WriteFile" in _sinks(r["/oauth"]), r["/oauth"]


def test_a_compile_time_assertion_is_not_a_construction():
    """``var _ Store = (*mockMemStore)(nil)`` alone must not make it production-built."""
    files = {**FILES}
    files["modules/session/mem_test.go"] = (
        'package session\n\nimport "testing"\n\nfunc TestNothing(t *testing.T) {}\n'
    )
    got = _virtual(_sym(files), "services/context/context.go", "Context.DoerNeedTwoFactorAuth")
    assert ("modules/session/mem.go", "mockMemStore.Get") not in got
