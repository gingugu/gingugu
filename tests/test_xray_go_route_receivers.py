"""A Go call is a route registration only when it can be one (2026-12-18, T6b on memos).

memos@ffa686698b: ``s.userCache.Delete(ctx, userCacheKey(id))`` (store/user_delete.go)
became an entry "DELETE (route not literal)": the verb gate took any receiver and any
non-literal first argument as a route. About 12 of memos' entries were these.

Rule, when the path argument is NOT a literal (a literal path keeps today's rules):
- at least two arguments (a path and a handler);
- the first argument is not a context: not named ``ctx``/``c`` of a context type,
  never typed ``context.Context``;
- the receiver is not typed as a struct, pointer or package type known to hold
  something other than routes (a repo type that defines the verb as a method, or an
  external non-router such as a cache): a field or variable whose declared type is
  known and is not a router stays out.
A router parameter (``m *Router``), a router built in scope (``chi.NewRouter()``) and
a group keep the non-literal form, as tests/test_xray_route_gaps_go.py pins.
"""

from __future__ import annotations

import json

from gingugu.xray.lang import golang

A = golang.ADAPTER


def _entries(src: str) -> list[list]:
    raw = A.parse("a.go", src.encode())
    assert A.valid(json.loads(json.dumps(raw)))
    return raw["sym"]["entries"]


CACHE = (
    'package store\n\nimport (\n\t"context"\n\t"example.com/m/cache"\n)\n\n'
    "type Store struct {\n\tuserCache *cache.Cache\n}\n\n"
    'func key(id int) string { return "" }\n\n'
    "func (s *Store) Drop(ctx context.Context, id int) {\n"
    "\ts.userCache.Delete(ctx, key(id))\n"
    "\ts.userCache.Get(ctx, key(id))\n"
    "}\n"
    "func Plain(c *cache.Cache, k string) {\n\tc.Delete(k)\n}\n"
)


def test_a_cache_delete_with_a_context_is_no_route():
    assert _entries(CACHE) == []


def test_a_router_with_a_non_literal_path_still_registers():
    src = (
        'package api\n\nimport "github.com/go-chi/chi/v5"\n\n'
        "func Routes(path string) {\n"
        "\tr := chi.NewRouter()\n"
        "\tr.Delete(path, remove)\n"
        "}\n"
        "func remove() {}\n"
    )
    found = [(e[1], e[8]) for e in _entries(src)]
    assert ("r.Delete", "DELETE") in found


GOMOD = {"go.mod": b"module example.com/m\n\ngo 1.22\n"}


def _sinks(files):
    sym = A.extract({k: v.encode() for k, v in files.items()}, GOMOD).symbols
    return {(caller, name) for _, caller, name, _ in sym.sinks}


def test_a_grpc_client_stub_invoke_is_a_net_sink():
    """memos: 98 gateway entries reach the generated client stub, which ends in
    ``c.cc.Invoke(...)`` on a ``grpc.ClientConnInterface``: a network call. It is a
    ``net`` sink, typed by the field (never by the method name)."""
    src = (
        'package apipb\n\nimport (\n\t"context"\n\t"google.golang.org/grpc"\n)\n\n'
        "type userServiceClient struct {\n\tcc grpc.ClientConnInterface\n}\n\n"
        "func (c *userServiceClient) GetUser(ctx context.Context, in *Req) (*Resp, error) {\n"
        "\tout := new(Resp)\n"
        '\terr := c.cc.Invoke(ctx, "/memos.UserService/GetUser", in, out)\n'
        "\treturn out, err\n}\n"
        "func (c *userServiceClient) Watch(ctx context.Context) error {\n"
        '\t_, err := c.cc.NewStream(ctx, nil, "/memos.UserService/Watch")\n'
        "\treturn err\n}\n"
        "type Req struct{}\ntype Resp struct{}\n"
        "type fake struct{}\n"
        "func (fake) Invoke() {}\n"
        "func Lookalike(f fake) { f.Invoke() }\n"
    )
    s = _sinks({"api.go": src})
    assert ("userServiceClient.GetUser", "google.golang.org/grpc.ClientConnInterface.Invoke") in s
    assert ("userServiceClient.Watch", "google.golang.org/grpc.ClientConnInterface.NewStream") in s
    assert not any(c == "Lookalike" for c, _ in s)  # a repo type's Invoke is no sink
