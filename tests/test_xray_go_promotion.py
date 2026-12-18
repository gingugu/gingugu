"""T6b (2026-12-18): Go method promotion, concrete-struct field calls, and interface
edges seen by ``callers`` and ``unused``.

Found by T6 on memos (memos@ffa686698b): zero-reach stayed 217 of 220 after interface
dispatch landed, for three reasons.

1. Promotion. Go gives a struct every method of a struct it embeds. Generated gRPC
   servers satisfy their interface only through an embedded ``Unimplemented...``
   struct (``mustEmbedUnimplemented...``), so a method set without promotion never
   matches and nothing links. ``outer.Promoted()`` must also resolve, as a plain
   call edge, to the embedded type's method; an outer method of the same name wins.
   Pointer embeds (``*Base``) promote too. Depth: Go's own rules, capped at 4.
2. ``s.Store.GetUser()`` where ``Store`` is a field typed as a CONCRETE repo struct
   (``*store.Store``): a plain call edge, as T4 gave TS ``this.f.m()``.
3. ``callers`` and ``unused`` read call edges only, so a method reached only by
   interface dispatch came out "dead" - the worst wrong answer ``unused`` can give.
   A virtual edge counts as a caller: ``unused`` never labels such a def dead or
   tests-only, and ``callers`` lists those callers with ``by_interface: true``.
"""

from __future__ import annotations

import pytest

from gingugu.xray import callers_tool, unused_tool
from gingugu.xray.lang import golang
from tests.test_xray_edit_hook import _repo
from tests.test_xray_interface_dispatch import GO_STORE, GOMOD, _virtual


def _go(files):
    return golang.ADAPTER.extract({k: v.encode() for k, v in files.items()}, GOMOD).symbols


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setenv("GINGUGU_CACHE_DIR", str(tmp_path / "cache"))


PROMO = {
    "api/api.go": (
        "package api\n\n"
        "type Server interface {\n\tGet(id int) string\n\tmustEmbedUnimplemented()\n}\n\n"
        "type Unimplemented struct{}\n\n"
        'func (Unimplemented) Get(id int) string { return "" }\n'
        "func (Unimplemented) mustEmbedUnimplemented() {}\n"
    ),
    "svc/svc.go": (
        'package svc\n\nimport (\n\t"os"\n\t"example.com/m/api"\n)\n\n'
        "type Base struct{}\n\n"
        'func (b *Base) Helper() { os.Remove("h") }\n'
        "func (b *Base) Both() {}\n\n"
        "type Service struct {\n\tapi.Unimplemented\n\t*Base\n}\n\n"
        'func (s *Service) Get(id int) string { os.Remove("g"); return "" }\n'
        "func (s *Service) Both() {}\n\n"
        "func Use(s *Service) {\n\ts.Helper()\n\ts.Both()\n}\n"
        "func Serve(x api.Server) {\n\tx.Get(1)\n}\n"
    ),
}


def test_a_promoted_method_completes_the_method_set():
    v = _virtual(_go(PROMO), "svc/svc.go", "Serve")
    assert ("svc/svc.go", "Service.Get") in v  # matched only via the embedded struct


def test_a_promoted_method_call_resolves_and_an_outer_method_wins():
    edges = set(_go(PROMO).edges)
    assert ("svc/svc.go", "Use", "svc/svc.go", "Base.Helper") in edges  # *Base embed
    assert ("svc/svc.go", "Use", "svc/svc.go", "Service.Both") in edges
    assert ("svc/svc.go", "Use", "svc/svc.go", "Base.Both") not in edges


def test_a_field_typed_as_a_concrete_repo_struct_resolves():
    files = {
        **GO_STORE,
        "server/server.go": (
            'package server\n\nimport "example.com/m/store"\n\n'
            "type APIService struct {\n\tStore *store.Store\n}\n\n"
            "func (a *APIService) GetUser(id int) string {\n\treturn a.Store.GetUser(id)\n}\n"
        ),
    }
    edges = set(_go(files).edges)
    assert ("server/server.go", "APIService.GetUser", "store/store.go", "Store.GetUser") in edges


GO_UNUSED = {
    "go.mod": "module example.com/m\n\ngo 1.22\n",
    "store/driver.go": "package store\n\ntype Driver interface {\n\tGetUser(id int) string\n}\n",
    "store/store.go": (
        "package store\n\ntype Store struct {\n\tdriver Driver\n}\n\n"
        "func (s *Store) GetUser(id int) string {\n\treturn s.driver.GetUser(id)\n}\n"
    ),
    "store/sqlite/db.go": (
        "package sqlite\n\ntype DB struct{}\n\n"
        'func (d *DB) GetUser(id int) string {\n\treturn ""\n}\n'
        "func (d *DB) unusedHelper() {}\n"
    ),
    "cmd/main.go": (
        'package main\n\nimport "example.com/m/store"\n\n'
        "func main() {\n\tvar s store.Store\n\ts.GetUser(1)\n}\n"
    ),
}


def test_unused_never_calls_an_interface_implementer_dead(tmp_path, env):
    out = unused_tool.answer(str(_repo(tmp_path, GO_UNUSED)), None, 200)
    rows = {r["symbol"]: r for r in out["unused"]}
    assert "DB.GetUser" not in rows or rows["DB.GetUser"]["label"] not in ("dead", "tests only")
    assert rows["DB.unusedHelper"]["label"] == "dead"  # still finds real dead code


def test_callers_lists_interface_callers_labelled(tmp_path, env):
    out = callers_tool.answer(str(_repo(tmp_path, GO_UNUSED)), ["store/sqlite/db.go"], "DB.GetUser")
    direct = out.get("direct") or out.get("callers") or []
    hits = [c for c in direct if c.get("symbol") == "Store.GetUser"]
    assert hits and hits[0].get("by_interface") is True
