"""Precision round, reach (Go): gitea's database work behind ``db.GetEngine(ctx)``.

The blind sample of 2026-12-18 graded the gitea ``zero_reach`` rows wrong:
``ListPublicKeys`` reaches ``db.FindAndCount`` (5e85908ef580's ``CreateWebhook`` reaches
``db.Insert``; ``GetRepositoryList``, ``VerifyLockHandler``: 107bb4e91a15, acff70c9e9eb,
8d658f091785). On 998bae1 those entries "reach" only through the funcMap and
``mockMemStore`` edges the same sample rejected; their real path reaches nothing.

``test_xray_orm_sinks_ts_go`` recorded this as a measured gap, "a repo interface over
xorm... its methods have no definition to type, and guessing by name is what this design
refuses". Both rules below are TYPED, not guessed - they reverse that call, which is the
main thread's to make:

1. **A repo interface method's declared result types its call.** gitea ``models/db/
   engine.go`` ``type SQLSession interface { Where(any, ...any) *xorm.Session; ... }``,
   embedded in ``type Engine interface``; ``func GetEngine(ctx) Engine``. Then
   ``sess := GetEngine(ctx).Where(c)`` is a ``*xorm.Session`` (``xorm.io/xorm``), and
   ``sess.FindAndCount(&objs)`` is the sink ``xorm.io/xorm.Session.FindAndCount``
   (``read``; today the xorm catalogue lists ``Find`` but not ``FindAndCount``).
2. **A repo function whose every return is a catalogued client gives that client.**
   ``func GetEngine(ctx) Engine { if e, ok := ctx.Value(k).(Engine); ok { return e };
   return xormEngine.Context(ctx) }`` - one return is a ``*xorm.Session`` from a
   ``*xorm.Engine`` package var, the other is the interface itself. So
   ``GetEngine(ctx).Insert(beans...)`` (gitea ``db.Insert``) is
   ``xorm.io/xorm.Session.Insert`` (``write``). Needs ``surface_orm.RETURNS`` entry
   ``xorm.io/xorm.Engine.Context -> xorm.io/xorm.Session``.

Guards: a repo interface whose methods declare only repo types gives no sink; a repo
type with an ``Insert`` method is a call, never a sink (existing rule, kept).
"""

from __future__ import annotations

import pytest

from gingugu.xray import surface_tool
from tests.test_xray_edit_hook import _repo

DB = (
    "package db\n\n"
    'import (\n    "context"\n\n    "xorm.io/xorm"\n)\n\n'
    "type SQLSession interface {\n"
    "    Where(any, ...any) *xorm.Session\n"
    "    Insert(...any) (int64, error)\n"
    "    FindAndCount(any, ...any) (int64, error)\n"
    "}\n\n"
    "type Engine interface {\n    SQLSession\n    Ping() error\n}\n\n"
    "type ctxKey struct{}\n\n"
    "var xormEngine *xorm.Engine\n\n"
    "func GetEngine(ctx context.Context) Engine {\n"
    "    if e, ok := ctx.Value(ctxKey{}).(Engine); ok {\n        return e\n    }\n"
    "    return xormEngine.Context(ctx)\n"
    "}\n\n"
    "func FindAndCount(ctx context.Context, cond any, out any) (int64, error) {\n"
    "    sess := GetEngine(ctx).Where(cond)\n"
    "    return sess.FindAndCount(out)\n"
    "}\n\n"
    "func Insert(ctx context.Context, beans ...any) error {\n"
    "    _, err := GetEngine(ctx).Insert(beans...)\n    return err\n"
    "}\n\n"
    "func Find(ctx context.Context, cond any, out any) error {\n"
    "    return GetEngine(ctx).Where(cond).Find(out)\n"
    "}\n"
)
API = (
    "package api\n\n"
    'import (\n    "net/http"\n\n    "example.com/x/models/db"\n)\n\n'
    "func listKeys(w http.ResponseWriter, r *http.Request) {\n"
    "    var keys []string\n    db.FindAndCount(r.Context(), nil, &keys)\n}\n\n"
    "func createHook(w http.ResponseWriter, r *http.Request) {\n"
    "    db.Insert(r.Context(), struct{}{})\n}\n\n"
    "func listLocks(w http.ResponseWriter, r *http.Request) {\n"
    "    var locks []string\n    db.Find(r.Context(), nil, &locks)\n}\n\n"
    "func Run() {\n"
    '    http.HandleFunc("/keys", listKeys)\n'
    '    http.HandleFunc("/hooks", createHook)\n'
    '    http.HandleFunc("/locks", listLocks)\n'
    "}\n"
)
FILES = {
    "go.mod": "module example.com/x\n\ngo 1.22\n\nrequire xorm.io/xorm v1.3.9\n",
    "models/db/db.go": DB,
    "routers/api/api.go": API,
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def _reach(tmp_path, files) -> dict[str, set[tuple[str, str]]]:
    out = surface_tool.answer(str(_repo(tmp_path, files)), None, 200)
    return {
        e["route"]: {(r["sink"], r.get("mode", "")) for r in e["reach"]} for e in out["entries"]
    }


def test_an_interface_methods_declared_result_types_the_call(tmp_path, env):
    # chained: GetEngine(ctx).Where(c).Find(out); Find is already a catalogued xorm read
    assert ("xorm.io/xorm.Session.Find", "read") in _reach(tmp_path, FILES)["/locks"]


def test_an_interface_result_assigned_then_used(tmp_path, env):
    # sess := GetEngine(ctx).Where(c); sess.FindAndCount(out) - needs rule 1 AND the catalogue
    assert ("xorm.io/xorm.Session.FindAndCount", "read") in _reach(tmp_path, FILES)["/keys"]


def test_find_and_count_is_a_xorm_read(tmp_path, env):
    db = (
        "package db\n\n"
        'import (\n    "context"\n\n    "xorm.io/xorm"\n)\n\n'
        "func FindAndCount(ctx context.Context, cond any, out any) (int64, error) {\n"
        "    var sess *xorm.Session\n    return sess.FindAndCount(out)\n}\n\n"
        "func Insert(ctx context.Context, beans ...any) error { return nil }\n\n"
        "func Find(ctx context.Context, cond any, out any) error { return nil }\n"
    )
    got = _reach(tmp_path, FILES | {"models/db/db.go": db})["/keys"]
    assert ("xorm.io/xorm.Session.FindAndCount", "read") in got


def test_a_function_returning_a_catalogued_client_types_its_call(tmp_path, env):
    got = _reach(tmp_path, FILES)["/hooks"]
    assert ("xorm.io/xorm.Session.Insert", "write") in got


def test_guard_an_interface_over_repo_types_gives_no_sink(tmp_path, env):
    db = (
        "package db\n\n"
        'import "context"\n\n'
        "type Store struct{}\n\n"
        "func (s *Store) Insert(v ...any) (int64, error) { return 0, nil }\n\n"
        "type Engine interface {\n    Where(any) *Store\n    Insert(...any) (int64, error)\n}\n\n"
        "var store *Store\n\n"
        "func GetEngine(ctx context.Context) Engine { return nil }\n\n"
        "func FindAndCount(ctx context.Context, cond any, out any) (int64, error) {\n"
        "    return GetEngine(ctx).Where(cond).Insert(out)\n}\n\n"
        "func Insert(ctx context.Context, beans ...any) error {\n"
        "    _, err := store.Insert(beans...)\n    return err\n}\n\n"
        "func Find(ctx context.Context, cond any, out any) error { return nil }\n"
    )
    got = _reach(tmp_path, FILES | {"models/db/db.go": db})
    assert not any(cat for rows in got.values() for cat in rows if "xorm" in cat[0])
    assert all(not rows for rows in got.values())
