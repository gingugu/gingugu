"""DB clients reached through what a typed call RETURNS, chained (TS, Go, Python).

Found 2026-12-18 on the held-out corpus. Unit 7 types a receiver from an
annotation, a constructor, a field or a parameter. Real code mostly gets its
client from another call:

- umami@71b7be5424: 204 of 209 zero-reach entries reach ``prisma.client.<model>.<op>``,
  where ``prisma`` is a repo object (``export default { client }``) whose ``client``
  is a ``new PrismaClient()``;
- Flowise@9291856d1e: ``this.dataSource.createQueryRunner()`` -> ``qr.manager.save``,
  and ``appServer.AppDataSource.getRepository(Tool).save`` (36+35 entries);
- outline@5d92dc3a40: ``this.scope(...).findOne`` on a Sequelize model;
- Go: ``tx, _ := db.BeginTx(ctx, nil); tx.ExecContext(...)``.

Rule: an explicit catalogue ``RETURNS`` maps an external method (or property) to
the class it returns, and a repo function's declared return type counts too. A
value made by such a call (assigned, or chained inline) is typed by it; the
existing typed-receiver sinks then apply. Sequelize ``scope``/``unscoped``/``schema``
return the model they are called on. A repo object's property holding a
catalogued client (``{ client }`` with ``const client = new PrismaClient()``) is
that client. Never by method name alone: unit 7's guards still hold.
"""

from __future__ import annotations

from gingugu.xray.lang import golang, python, typescript

GOMOD = {"go.mod": b"module example.com/m\n\ngo 1.22\n"}


def _sinks(adapter, files, manifests=None) -> set[tuple[str, str]]:
    sym = adapter.extract({k: v.encode() for k, v in files.items()}, manifests or {}).symbols
    return {(s[1], s[2]) for s in sym.sinks}


def _ts(files):
    return _sinks(typescript.ADAPTER, {"package.json": '{"name": "x"}\n', **files})


def test_typeorm_query_runner_manager_and_repository_chains():
    s = _ts(
        {
            "src/a.ts": (
                "import { DataSource } from 'typeorm';\n"
                "export async function run(ds: DataSource) {\n"
                "  const qr = ds.createQueryRunner();\n"
                "  await qr.manager.save({});\n"
                "  await ds.getRepository('T').save({});\n"
                "  await ds.manager.getRepository('T').find();\n"
                "}\n"
            )
        }
    )
    assert ("run", "typeorm.EntityManager.save") in s
    assert ("run", "typeorm.Repository.save") in s
    assert ("run", "typeorm.Repository.find") in s


def test_a_repo_function_and_a_repo_field_that_return_a_data_source():
    s = _ts(
        {
            "src/app.ts": (
                "import { DataSource } from 'typeorm';\n"
                "export class App {\n  AppDataSource: DataSource;\n}\n"
                "let app: App;\n"
                "export function getRunningExpressApp(): App { return app; }\n"
            ),
            "src/svc.ts": (
                "import { getRunningExpressApp } from './app';\n"
                "export const createTool = async (t: object) => {\n"
                "  const appServer = getRunningExpressApp();\n"
                "  return appServer.AppDataSource.getRepository('Tool').save(t);\n"
                "};\n"
            ),
        }
    )
    assert ("createTool", "typeorm.Repository.save") in s


def test_prisma_through_a_repo_wrapper_object():
    s = _ts(
        {
            "src/lib/prisma.ts": (
                "import { PrismaClient } from '@prisma/client';\n"
                "const client = new PrismaClient();\n"
                "export default { client };\n"
            ),
            "src/q.ts": (
                "import prisma from './lib/prisma';\n"
                "export async function upd(id: string) {\n"
                "  return prisma.client.user.update({ where: { id } });\n"
                "}\n"
            ),
        }
    )
    assert ("upd", "@prisma/client.PrismaClient.*.update") in s


def test_sequelize_scope_returns_the_model():
    s = _ts(
        {
            "src/m.ts": (
                "import { Model } from 'sequelize-typescript';\n"
                "export class Doc extends Model {\n"
                "  static async findByIdentifier(id: string) {\n"
                "    return this.scope('withUser').findOne({ where: { id } });\n"
                "  }\n"
                "}\n"
            )
        }
    )
    assert ("Doc.findByIdentifier", "sequelize-typescript.Model.findOne") in s


def test_go_a_transaction_a_connection_and_a_statement():
    src = (
        'package m\n\nimport (\n\t"context"\n\t"database/sql"\n)\n\n'
        "func Save(ctx context.Context, db *sql.DB) error {\n"
        "\ttx, err := db.BeginTx(ctx, nil)\n"
        "\tif err != nil {\n\t\treturn err\n\t}\n"
        '\t_, err = tx.ExecContext(ctx, "UPDATE t SET a = 1")\n'
        "\tconn, _ := db.Conn(ctx)\n"
        '\tconn.QueryRowContext(ctx, "SELECT 1")\n'
        '\tst, _ := db.PrepareContext(ctx, "SELECT 2")\n'
        "\tst.QueryContext(ctx)\n"
        "\treturn err\n}\n"
    )
    s = _sinks(golang.ADAPTER, {"db.go": src}, GOMOD)
    assert ("Save", "database/sql.Tx.ExecContext") in s
    assert ("Save", "database/sql.Conn.QueryRowContext") in s
    assert ("Save", "database/sql.Stmt.QueryContext") in s


def test_go_a_repo_function_declared_to_return_a_tx():
    src = (
        'package m\n\nimport (\n\t"context"\n\t"database/sql"\n)\n\n'
        "var pool *sql.DB\n\n"
        "func begin(ctx context.Context) (*sql.Tx, error) {\n\treturn pool.BeginTx(ctx, nil)\n}\n\n"
        "func Save(ctx context.Context) {\n"
        "\ttx, _ := begin(ctx)\n"
        '\ttx.ExecContext(ctx, "UPDATE t SET a = 1")\n}\n'
    )
    assert ("Save", "database/sql.Tx.ExecContext") in _sinks(golang.ADAPTER, {"db.go": src}, GOMOD)


def test_go_a_plain_assignment_types_a_predeclared_variable():
    # `var tx *sql.Tx` / `tx, err = db.Begin()`: an `=` assignment into a variable
    # declared earlier (or a named result) types it the same as `:=` does.
    src = (
        'package m\n\nimport (\n\t"context"\n\t"database/sql"\n)\n\n'
        "func Save(ctx context.Context, db *sql.DB) (err error) {\n"
        "\tvar tx *sql.Tx\n"
        '\ttx.ExecContext(ctx, "UPDATE t SET a = 0")\n'
        "\tvar st *sql.Stmt\n"
        "\tvar e error\n"
        "\tconn, e := db.Conn(ctx)\n"
        '\tst, err = conn.PrepareContext(ctx, "SELECT 1")\n'
        "\tst.QueryContext(ctx)\n"
        "\t_ = e\n"
        "\treturn err\n}\n"
        "func Later(ctx context.Context, db *sql.DB) error {\n"
        "\tvar err error\n"
        "\tvar tx2 *sql.Tx\n"
        "\ttx2, err = db.BeginTx(ctx, nil)\n"
        '\ttx2.ExecContext(ctx, "UPDATE t SET a = 1")\n'
        "\treturn err\n}\n"
    )
    s = _sinks(golang.ADAPTER, {"db.go": src}, GOMOD)
    assert ("Save", "database/sql.Tx.ExecContext") in s  # a `var x T` declaration
    assert ("Save", "database/sql.Stmt.QueryContext") in s  # `st, err = ...`
    assert ("Later", "database/sql.Tx.ExecContext") in s


def test_python_a_session_from_a_sessionmaker_and_a_connection_from_an_engine():
    src = (
        "from sqlalchemy import create_engine, text\n"
        "from sqlalchemy.orm import sessionmaker\n"
        "engine = create_engine('sqlite://')\n"
        "SessionLocal = sessionmaker(bind=engine)\n"
        "def save(obj):\n"
        "    db = SessionLocal()\n"
        "    db.add(obj)\n"
        "def raw():\n"
        "    with engine.connect() as conn:\n"
        "        conn.execute(text('SELECT 1'))\n"
    )
    s = _sinks(python.ADAPTER, {"app.py": src})
    assert ("save", "sqlalchemy.orm.Session.add") in s
    assert ("raw", "sqlalchemy.engine.Connection.execute") in s


def test_guards_an_unknown_return_or_a_repo_lookalike_is_no_sink():
    s = _ts(
        {
            "src/a.ts": (
                "import { make } from 'lib';\n"
                "class Fake { getRepository(x: string) { return { save: (y: object) => y }; } }\n"
                "export async function run(f: Fake, u: unknown) {\n"
                "  await make().manager.save({});\n"
                "  await f.getRepository('T').save({});\n"
                "  await (u as any).createQueryRunner().manager.save({});\n"
                "}\n"
            )
        }
    )
    assert not {name for caller, name in s if caller == "run"}


def test_the_returns_catalogue_keeps_every_language():
    # 2026-12-18: the Python and Go halves were built in parallel and each wrote
    # `RETURNS: dict = {...}`; git merged both and the second silently replaced the
    # first. Each language adds to one table, never rebinds it.
    from gingugu.xray import surface_orm

    keys = surface_orm.RETURNS
    assert any(k.startswith("sqlalchemy.") for k in keys)  # Python
    assert any(k.startswith("database/sql.") for k in keys)  # Go
    src = open(surface_orm.__file__, encoding="utf-8").read()
    assert src.count("RETURNS: dict") == 1  # one binding; the rest .update() it
