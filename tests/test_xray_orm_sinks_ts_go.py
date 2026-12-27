"""ORM and DB-client sinks, TS/JS and Go (the rules of test_xray_orm_sinks_py).

Held-out forms that carry the corpus (memory 842cc0c5): Sequelize model statics and
instances (outline ~2k + ~1k), TypeORM ``getRepository(E).m()`` (Flowise ~320),
Prisma (umami), Go ``database/sql`` through a struct field (memos ~100).

**Typed (certain):**

- TS: a repo class whose ``extends`` chain reaches an external ORM base
  (``Model`` from ``sequelize``/``sequelize-typescript``, ``BaseEntity`` from
  ``typeorm``): a static ``User.findAll()`` not defined in the repo is
  ``<spec>.Model.findAll``; an instance (``new User()``, an annotation ``u: User``, or
  ``await User.findByPk()/findOne()/create()``) calling ``save``/``destroy``/
  ``update``/``reload`` is ``<spec>.Model.<m>``. TS gains a ``bases`` walk record
  like Python's.
- TS: a value typed to an external ORM client class - ``new PrismaClient()``, a field
  or parameter annotated ``Repository<E>`` (TypeORM, also through Nest
  ``@InjectRepository``), ``DataSource``, ``Knex`` - calling a catalogued method:
  ``typeorm.Repository.save``; Prisma model delegates are any field of the client:
  ``prisma.user.create()`` is ``@prisma/client.PrismaClient.*.create``.
- Go: a parameter, variable or struct field whose type is ``*sql.DB``/``*sql.Tx``/
  ``*sql.Conn``/``*sql.Stmt`` (``database/sql``), ``*gorm.DB``, ``*sqlx.DB``/``*sqlx.Tx``,
  ``*xorm.Engine``/``*xorm.Session``, ``*ent.Client``: ``d.db.QueryContext(...)`` through
  a field of the receiver struct is ``database/sql.DB.QueryContext``.

**Pattern (labelled uncertain):** the two-call chain ``<x>.getRepository(<RepoClass>)
.<m>()`` in a file that imports ``typeorm`` is ``typeorm.Repository.<m>?`` - the
trailing ``?`` marks a sink found by shape, not by type; the tool row says
``"certain": false`` and the text adds ``(by pattern)``. Gitea's xorm through
``db.GetEngine(ctx).X()`` (a repo interface over xorm, ~1k sites): decided 2026-12-18
(the owner reversed the earlier "measured gap") - the interface's DECLARED result types
the call (``Where(...) *xorm.Session`` makes ``.Find`` a sink), and a repo function whose
returns are a catalogued client gives that client. Typed only, never by method name;
tests/test_xray_precision_reach_go_iface.py pins it.

Every sink carries ``mode`` (write / read / query) as in Python.
"""

from __future__ import annotations

import pytest

from gingugu.xray import surface_tool
from tests.test_xray_edit_hook import _repo


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def _sinks(tmp_path, files) -> dict[tuple, list[dict]]:
    """(entry index, name, handler) -> its reach rows, over every entry. Keyed per
    entry: inline TS routes all have the handler "<module>", so a handler key kept
    only the last route's rows."""
    out = surface_tool.answer(str(_repo(tmp_path, files)), None, 200)
    return {(i, e.get("name"), e["handler"]): e["reach"] for i, e in enumerate(out["entries"])}


def _names(rows) -> set[str]:
    return {r["sink"] for r in rows}


SEQ = {
    "package.json": '{"name": "x", "dependencies": {"sequelize-typescript": "2", "koa": "2"}}\n',
    "server/models/base.ts": (
        "import { Model } from 'sequelize-typescript';\n" "export class IdModel extends Model {}\n"
    ),
    "server/models/User.ts": (
        "import { IdModel } from './base';\n"
        "export class User extends IdModel {\n"
        "  rename(n: string) { this.name = n; return this.save(); }\n"
        "  name = '';\n"
        "}\n"
    ),
    "server/routes.ts": (
        "import Router from 'koa-router';\n"
        "import { User } from './models/User';\n"
        "const router = new Router();\n"
        "router.get('/users', async (ctx: any) => { ctx.body = await User.findAll(); });\n"
        "router.post('/users/x', async (ctx: any) => {\n"
        "  const u = await User.findByPk(ctx.id);\n"
        "  await u.destroy();\n"
        "});\n"
        "router.post('/users/y', async (ctx: any) => { const u = new User(); await u.save(); });\n"
    ),
}


def test_sequelize_statics_and_instances(tmp_path, env):
    rows = [r for rs in _sinks(tmp_path, SEQ).values() for r in rs]
    names = _names(rows)
    assert {
        "sequelize-typescript.Model.findAll",
        "sequelize-typescript.Model.findByPk",
        "sequelize-typescript.Model.destroy",
        "sequelize-typescript.Model.save",
    } <= names
    modes = {r["sink"]: r["mode"] for r in rows}
    assert modes["sequelize-typescript.Model.findAll"] == "read"
    assert modes["sequelize-typescript.Model.destroy"] == "write"


TYPEORM = {
    "package.json": '{"name": "x", "dependencies": {"typeorm": "0.3", "express": "4"}}\n',
    "src/entity.ts": "import { Entity } from 'typeorm';\n@Entity()\nexport class ChatFlow {}\n",
    "src/routes.ts": (
        "import express from 'express';\n"
        "import { Repository, DataSource } from 'typeorm';\n"
        "import { PrismaClient } from '@prisma/client';\n"
        "import { ChatFlow } from './entity';\n"
        "const app = express();\n"
        "const prisma = new PrismaClient();\n"
        "declare const repo: Repository<ChatFlow>;\n"
        "declare const ds: DataSource;\n"
        "app.get('/a', async () => repo.find());\n"
        "app.get('/b', async () => ds.getRepository(ChatFlow).delete({}));\n"
        "app.get('/c', async () => prisma.website.create({ data: {} }));\n"
    ),
}


def test_typeorm_typed_and_by_pattern_and_prisma(tmp_path, env):
    rows = [r for rs in _sinks(tmp_path, TYPEORM).values() for r in rs]
    got = {r["sink"]: r for r in rows}
    assert got["typeorm.Repository.find"]["mode"] == "read"
    assert "certain" not in got["typeorm.Repository.find"]
    pat = got["typeorm.Repository.delete?"]
    assert (pat["mode"], pat["certain"]) == ("write", False)
    assert got["@prisma/client.PrismaClient.*.create"]["mode"] == "write"


GO = {
    "go.mod": "module example.com/x\n\ngo 1.22\n",
    "store/db.go": (
        "package store\n\n"
        'import (\n    "context"\n    "database/sql"\n)\n\n'
        "type DB struct {\n    db *sql.DB\n}\n\n"
        "func (d *DB) ListMemos(ctx context.Context) error {\n"
        '    _, err := d.db.QueryContext(ctx, "SELECT 1")\n    return err\n}\n\n'
        "func Save(ctx context.Context, tx *sql.Tx) error {\n"
        '    _, err := tx.ExecContext(ctx, "UPDATE x SET y = 1")\n    return err\n}\n'
    ),
    "api/api.go": (
        "package api\n\n"
        'import (\n    "net/http"\n    "example.com/x/store"\n)\n\n'
        "var s *store.DB\n\n"
        "func list(w http.ResponseWriter, r *http.Request) { s.ListMemos(r.Context()) }\n\n"
        "func Run() {\n"
        '    http.HandleFunc("/memos", list)\n'
        "}\n"
    ),
}


def test_go_database_sql_through_a_struct_field_and_a_param(tmp_path, env):
    out = surface_tool.answer(str(_repo(tmp_path, GO)), None, 200)
    reach = {e["route"]: e["reach"] for e in out["entries"]}
    assert "database/sql.DB.QueryContext" in _names(reach["/memos"])
    every = {u["sink"] for u in out["unreached"]} | {r["sink"] for rs in reach.values() for r in rs}
    assert "database/sql.Tx.ExecContext" in every


# --- precision guards -----------------------------------------------------------------


def test_save_and_find_on_non_orm_values_are_no_sinks(tmp_path, env):
    files = {
        "package.json": '{"name": "x", "dependencies": {"express": "4", "typeorm": "0.3"}}\n',
        "src/a.ts": (
            "import express from 'express';\n"
            "class Draft { save() {} static findAll() { return []; } }\n"
            "class Cache { getRepository(x: any) { return { delete() {} }; } }\n"
            "const app = express();\n"
            "const cache = new Cache();\n"
            "app.get('/a', (req: any) => {\n"
            "  new Draft().save(); Draft.findAll(); req.body.save();\n"
            "});\n"
            "app.get('/b', () => cache.getRepository(Draft).delete());\n"
        ),
    }
    rows = [r for rs in _sinks(tmp_path, files).values() for r in rs]
    assert not {r["sink"] for r in rows if r["category"] == "db"}


def test_go_a_repo_type_with_an_exec_method_is_a_call_not_a_sink(tmp_path, env):
    files = {
        "go.mod": "module example.com/x\n\ngo 1.22\n",
        "x/x.go": (
            "package x\n\n"
            'import "net/http"\n\n'
            "type Fake struct{}\n\n"
            "func (f *Fake) Exec(q string) {}\n\n"
            'func h(w http.ResponseWriter, r *http.Request) { (&Fake{}).Exec("x") }\n\n'
            'func Run() { http.HandleFunc("/x", h) }\n'
        ),
    }
    out = surface_tool.answer(str(_repo(tmp_path, files)), None, 200)
    assert not any(r["category"] == "db" for e in out["entries"] for r in e["reach"])
