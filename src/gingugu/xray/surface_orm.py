"""X7d: ORM and DB-client sinks - the catalogue half (data, no logic).

A database call is a sink only when the RECEIVER's type is known (an annotation, a
constructor, an inherited ORM base...) - never by method name alone. Names are the
dotted import path of the class plus the method (``sqlmodel.Session.add``,
``django.db.models.Manager.filter``), category ``db``; each carries a *mode*:

- ``write``: changes rows (add, save, delete, create, update, commit...);
- ``read``: fetches rows (get, query, filter, find, count...);
- ``query``: runs an arbitrary statement (execute, raw, QueryContext).

Several import paths name one class (``sqlmodel.Session`` is a ``sqlalchemy.orm``
session): each is listed, so a sink is named as the code imports it.
A name ending ``?`` is the one pattern tier: ``<x>.getRepository(<E>).<m>()`` in a
file that imports ``typeorm``, found by shape and not by type.
"""

from __future__ import annotations

PATTERN = "?"
SECRET_MODES = {
    "secrets.token_urlsafe": "mint",
    "secrets.token_hex": "mint",
    "secrets.token_bytes": "mint",
    "keyring.get_password": "read",
    "keyring.set_password": "write",
    "keyring.delete_password": "delete",
}


def _modes(**by_mode: str) -> dict[str, str]:
    return {m: mode for mode, names in by_mode.items() for m in names.split()}


def _family(classes: str, methods: dict[str, str]) -> dict[str, str]:
    return {f"{c}.{m}": mode for c in classes.split() for m, mode in methods.items()}


_SESSION = _modes(
    write="add add_all delete merge flush commit bulk_save_objects bulk_insert_mappings "
    "bulk_update_mappings",
    read="get query scalar scalars exec refresh get_one stream stream_scalars",
    query="execute",
)
_CONN = _modes(query="execute exec_driver_sql", write="commit")
_MANAGER = _modes(
    write="create update delete bulk_create bulk_update get_or_create update_or_create",
    read="get filter all first last count exists values values_list in_bulk latest earliest "
    "exclude order_by aggregate annotate select_related prefetch_related iterator",
    query="raw",
)
_SEQ_STATIC = _modes(
    read="findAll findByPk findOne findAndCountAll count max min sum findOrCreate",
    write="create update destroy bulkCreate upsert increment decrement restore truncate",
)
_SEQ_INSTANCE = _modes(write="save destroy update increment decrement restore", read="reload")
_REPO = _modes(
    read="find findOne findOneBy findBy findAndCount findAndCountBy count countBy exist "
    "exists findOneOrFail findOneByOrFail findOneById sum average minimum maximum",
    write="save insert update delete remove softDelete softRemove restore upsert clear "
    "increment decrement",
    query="query createQueryBuilder",
)
_PRISMA_ACTIONS = _modes(
    read="findMany findFirst findUnique findFirstOrThrow findUniqueOrThrow count aggregate groupBy",
    write="create createMany update updateMany upsert delete deleteMany",
)
_SQL_RUN = _modes(
    query="Exec ExecContext Query QueryContext QueryRow QueryRowContext Prepare PrepareContext"
)
_GORM = _modes(
    write="Create Save Delete Update Updates UpdateColumn UpdateColumns CreateInBatches",
    read="First Find Take Last Scan Count Pluck FirstOrCreate FindInBatches Rows Row",
    query="Exec Raw",
)
_SQLX = _modes(
    query="Exec ExecContext Query Queryx QueryContext QueryRow QueryRowx NamedExec "
    "NamedExecContext Prepare",
    read="Get GetContext Select SelectContext",
)
_XORM = _modes(
    write="Insert Update Delete InsertOne",
    read="Find FindAndCount Get Count Exist Rows Iterate Sum",
    query="Exec Query QueryString SQL",
)

PY: dict[str, str] = {
    **_family(
        "sqlalchemy.orm.Session sqlalchemy.orm.session.Session sqlmodel.Session "
        "sqlmodel.orm.session.Session sqlalchemy.ext.asyncio.AsyncSession "
        "sqlmodel.ext.asyncio.session.AsyncSession sqlalchemy.orm.scoped_session "
        "sqlalchemy.ext.asyncio.async_scoped_session",
        _SESSION,
    ),
    **_family(
        "sqlalchemy.Connection sqlalchemy.engine.Connection "
        "sqlalchemy.ext.asyncio.AsyncConnection",
        _CONN,
    ),
    **_family("django.db.models.Manager", _MANAGER),
    **_family(
        "django.db.models.Model",
        _modes(write="save delete", read="refresh_from_db"),
    ),
}
# A class every one of these names (flask_sqlalchemy's ``db``) holds this field of this type.
PY_FIELDS: dict[str, str] = {
    "pathlib.Path.parent": "pathlib.Path",
    "flask_sqlalchemy.SQLAlchemy.session": "sqlalchemy.orm.scoped_session",
}
# A method of these classes returns a type: ``sessionmaker[T]()`` and ``.begin()`` give T.
PY_FACTORIES = frozenset(
    "sqlalchemy.orm.sessionmaker sqlalchemy.ext.asyncio.async_sessionmaker "
    "sqlalchemy.orm.session.sessionmaker".split()
)
PY_FACTORY_CALLS = frozenset(("", "begin"))  # ``factory()`` and ``factory.begin()``
# What an external call RETURNS (2026-12-18, plan C3), one catalogue for every language:
# ``<module>.<function>`` (a function's result), ``<class>.<method>`` (a method's or a
# property's), ``<class>.__call__`` (calling an instance: ``sessionmaker(...)()``).
# Python half here; the TS and Go entries join the same dict. A value made by such a call
# is typed by it; the sinks above then apply. Never matched on the method name alone.
_PY_ENGINES = "sqlalchemy.create_engine sqlalchemy.engine.create_engine sqlmodel.create_engine"
RETURNS: dict[str, str] = {
    **{f: "sqlalchemy.engine.Engine" for f in _PY_ENGINES.split()},
    "sqlalchemy.ext.asyncio.create_async_engine": "sqlalchemy.ext.asyncio.AsyncEngine",
    **{
        f"{e}.{m}": "sqlalchemy.engine.Connection"
        for e in ("sqlalchemy.Engine", "sqlalchemy.engine.Engine")
        for m in ("connect", "begin")
    },
    **{
        f"sqlalchemy.ext.asyncio.AsyncEngine.{m}": "sqlalchemy.ext.asyncio.AsyncConnection"
        for m in ("connect", "begin")
    },
    "sqlalchemy.orm.sessionmaker.__call__": "sqlalchemy.orm.Session",
    "sqlalchemy.orm.session.sessionmaker.__call__": "sqlalchemy.orm.Session",
    "sqlalchemy.orm.sessionmaker.begin": "sqlalchemy.orm.Session",  # typing only, not a sink
    "sqlalchemy.orm.scoped_session.__call__": "sqlalchemy.orm.Session",
    "sqlalchemy.ext.asyncio.async_sessionmaker.__call__": "sqlalchemy.ext.asyncio.AsyncSession",
}
PATH = "pathlib.Path"  # not an ORM: its writes are ``fs`` sinks, typed the same way
# Methods that act on the file system (``open`` included), and the ones that give a Path back.
PATH_ACTS = frozenset(
    "write_text write_bytes unlink rmdir rename replace touch chmod symlink_to hardlink_to "
    "open mkdir read_text read_bytes".split()
)
PATH_READS = frozenset({f"{PATH}.read_text", f"{PATH}.read_bytes"})
PATH_RETURNS = frozenset(
    "with_suffix with_name with_stem resolve absolute expanduser joinpath".split()
)
PATH_PROPERTIES = frozenset({"parent"})
PY_MODEL_BASES = frozenset({"django.db.models.Model", "django.db.models.base.Model"})
DJANGO_MANAGER = "django.db.models.Manager"
DJANGO_MODEL = "django.db.models.Model"
# ``Model.objects.<m>()`` that returns an instance (a tuple, first element, for the _or_ ones).
PY_GETTERS = frozenset("get create first last latest earliest".split())
PY_PAIR_GETTERS = frozenset(("get_or_create", "update_or_create"))
GENERATORS = frozenset(
    "Generator AsyncGenerator Iterator AsyncIterator Iterable AsyncIterable ContextManager "
    "AsyncContextManager AbstractContextManager AbstractAsyncContextManager".split()
)

_SEQ = ("sequelize.Model", "sequelize-typescript.Model")
TS: dict[str, str] = {
    **_family("sequelize.Model sequelize-typescript.Model", {**_SEQ_STATIC, **_SEQ_INSTANCE}),
    **_family("sequelize.Sequelize sequelize-typescript.Sequelize", _modes(query="query")),
    **_family("typeorm.Repository typeorm.EntityManager typeorm.BaseEntity", _REPO),
    **_family("typeorm.BaseEntity", _modes(write="save remove softRemove", read="reload")),
    **_family("typeorm.DataSource typeorm.QueryRunner", _modes(query="query createQueryBuilder")),
    **{f"@prisma/client.PrismaClient.*.{m}": mode for m, mode in _PRISMA_ACTIONS.items()},
    **_family(
        "@prisma/client.PrismaClient",
        _modes(query="$queryRaw $executeRaw $queryRawUnsafe $executeRawUnsafe"),
    ),
    **_family("knex.Knex", _modes(query="raw", read="select first", write="insert update del")),
}
for _name in [n for n in TS if n.startswith("typeorm.Repository.")]:
    TS[_name + PATTERN] = TS[_name]
TS_BASES = {
    "sequelize.Model": "sequelize.Model",
    "sequelize-typescript.Model": "sequelize-typescript.Model",
    "typeorm.BaseEntity": "typeorm.BaseEntity",
}
TS_FIELDS = {
    "typeorm.DataSource.manager": "typeorm.EntityManager",
    "typeorm.QueryRunner.manager": "typeorm.EntityManager",
}
TS_STATIC_GETTERS = frozenset(
    "findByPk findOne create findOrCreate findOneBy findOneOrFail".split()
)
TS_INSTANCE_CLASSES = frozenset(_SEQ + ("typeorm.BaseEntity",))
TS_CLIENTS = frozenset(
    "typeorm.Repository typeorm.EntityManager typeorm.DataSource @prisma/client.PrismaClient "
    "knex.Knex sequelize.Sequelize sequelize-typescript.Sequelize".split()
)
PRISMA = "@prisma/client.PrismaClient"

GO: dict[str, str] = {
    **_family("database/sql.DB database/sql.Tx database/sql.Conn database/sql.Stmt", _SQL_RUN),
    **_family("gorm.io/gorm.DB", _GORM),
    **_family("github.com/jmoiron/sqlx.DB github.com/jmoiron/sqlx.Tx", _SQLX),
    **_family("xorm.io/xorm.Engine xorm.io/xorm.Session", _XORM),
}
# A gRPC client stub ends in ``c.cc.Invoke(...)``: a network call, typed by the receiver
# (``cc grpc.ClientConnInterface``) and never by the method name. Category ``net``.
GO_NET: dict[str, str] = _family(
    "google.golang.org/grpc.ClientConnInterface google.golang.org/grpc.ClientConn",
    {"Invoke": "query", "NewStream": "query"},
)
GO_TYPES = frozenset(n.rsplit(".", 1)[0] for n in (*GO, *GO_NET))

# What a library call RETURNS (the first result), so a client made by a call is typed:
# ``<import path>.<Class>.<method or property>`` (a package function: ``<import path>.<func>``)
# -> the dotted class it gives back. Typed only, never by method name. Other languages' entries
# share this table; a Go entry's class must be one of ``GO_TYPES``.
RETURNS.update(
    {
        **{
            f"database/sql.{c}.{m}": f"database/sql.{r}"
            for c, m, r in (
                ("DB", "BeginTx", "Tx"),
                ("DB", "Begin", "Tx"),
                ("DB", "Conn", "Conn"),
                ("DB", "PrepareContext", "Stmt"),
                ("DB", "Prepare", "Stmt"),
                ("Tx", "PrepareContext", "Stmt"),
                ("Tx", "Prepare", "Stmt"),
                ("Conn", "BeginTx", "Tx"),
                ("Conn", "PrepareContext", "Stmt"),
            )
        },
        "database/sql.Open": "database/sql.DB",
        "xorm.io/xorm.Engine.Context": "xorm.io/xorm.Session",
    }
)

# TypeScript: ``<import path>.<Class>.<method>``; the value ``this`` means the method gives back
# the receiver (Sequelize ``scope``, a Prisma ``$extends``). A property goes in ``TS_FIELDS``.
RETURNS.update(
    {
        "typeorm.DataSource.createQueryRunner": "typeorm.QueryRunner",
        **{
            f"typeorm.{c}.getRepository": "typeorm.Repository"
            for c in ("DataSource", "EntityManager")
        },
        **{
            f"typeorm.{c}.getCustomRepository": "typeorm.Repository"
            for c in ("DataSource", "EntityManager")
        },
        "typeorm.QueryRunner.connect": "typeorm.QueryRunner",
        **{
            f"{b}.{m}": "this"
            for b in ("sequelize.Model", "sequelize-typescript.Model")
            for m in ("scope", "unscoped", "schema")
        },
        "@prisma/client.PrismaClient.$extends": "this",
    }
)


def mode(name: str) -> str:
    """The mode of a catalogued db or secret sink, else ``""``."""
    if name in SECRET_MODES:
        return SECRET_MODES[name]
    if name in PATH_READS:
        return "read"
    name = name.removesuffix(PATTERN)
    return PY.get(name) or TS.get(name) or GO.get(name) or ""


def by_pattern(name: str) -> bool:
    return name.endswith(PATTERN)
