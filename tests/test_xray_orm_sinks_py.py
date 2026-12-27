"""ORM and DB-client sinks, Python: database work done through an ORM reaches a sink.

Measured 2026-12-18 on the held-out corpus (memory 842cc0c5): 89% of 5,293 entries
reached no sink, because the catalogue knew only module-level calls
(``subprocess.run``) and SQL literals. The forms that carry the corpus, by call
sites: SQLAlchemy/SQLModel sessions (dify ~15.6k, langflow ~2.9k, mealie, the FastAPI
template), the Django ORM (paperless ~3.2k ``Model.objects``, linkding).

**What is a sink: an ORM method on a receiver whose TYPE is known - never a name.**
``x.save()`` on anything else stays a plain unresolved call. The receiver's class
comes from (each pinned below):

1. an annotation on a parameter or variable (``session: Session``), through an
   ``Annotated[T, ...]`` alias (``SessionDep = Annotated[Session, Depends(...)]``);
2. a constructor (``Session(engine)``), also as a ``with`` item;
3. a call on a value typed ``sessionmaker[T]`` (``factory()``, ``factory.begin()``) -> ``T``;
4. a ``with`` on a repo function whose return annotation is
   ``(Async)Generator[T, ...]``/``(Async)Iterator[T]``/``(Async)ContextManager[T]`` -> ``T``;
5. a field set from a typed parameter (``self.session = session``);
6. a module-level variable another module imports (``from ext import db``, where
   ``db = SQLAlchemy()``), and the catalogue's field types for external classes
   (``flask_sqlalchemy.SQLAlchemy.session`` is a ``scoped_session``);
7. Django: a repo class whose bases reach ``django.db.models.Model`` (through repo
   classes too): ``Model.objects.<m>()`` is ``django.db.models.Manager.<m>``;
   ``instance.save()``/``.delete()``/``.refresh_from_db()`` on a value typed to such a
   class (a constructor, ``Model.objects.get/create/first/last/latest/earliest``,
   ``get_or_create``/``update_or_create`` unpacked first), and ``self.save()`` inside
   it, are ``django.db.models.Model.<m>``.

Sink names are the catalogue's dotted names as the code imports them
(``sqlmodel.Session.add``, ``sqlalchemy.orm.Session.execute``,
``django.db.models.Manager.filter``), category ``db``. Each carries a **mode** -
``write`` (add, add_all, delete, merge, flush, commit, bulk_*, create, update, save,
get_or_create, update_or_create, bulk_create), ``read`` (get, query, scalar, scalars,
exec, filter, all, first, count, exists, values...) or ``query`` (execute: any
statement). The tool's reach row carries ``"mode"`` only for these sinks (absent for
the X7c ``db:<table>`` ones), and the text reads ``db write sqlmodel.Session.add``.
"""

from __future__ import annotations

import ast
import json

from gingugu.xray import surface_tool, symbols, symbols_walk
from gingugu.xray.resolve import ModuleIndex
from tests.test_xray_edit_hook import _repo


def _sinks(files: dict[str, str]) -> set[tuple[str, str]]:
    raws = {rel: symbols_walk.walk(ast.parse(src)) for rel, src in files.items()}
    for raw in raws.values():
        assert symbols_walk.valid(json.loads(json.dumps(raw)))
    sym = symbols.link(raws, ModuleIndex(list(files)))
    return {(caller, name) for _, caller, name, _ in sym.sinks}


def test_an_annotated_session_and_an_annotated_alias():
    s = _sinks(
        {
            "app/__init__.py": "",
            "app/deps.py": (
                "from typing import Annotated\n"
                "from fastapi import Depends\n"
                "from sqlmodel import Session\n"
                "def get_db():\n    yield None\n"
                "SessionDep = Annotated[Session, Depends(get_db)]\n"
            ),
            "app/routes.py": (
                "from sqlmodel import Session, select\n"
                "from app.deps import SessionDep\n"
                "def create(session: Session, item):\n"
                "    session.add(item)\n    session.commit()\n"
                "def read(session: SessionDep):\n"
                "    return session.exec(select(1))\n"
            ),
        }
    )
    assert {
        ("create", "sqlmodel.Session.add"),
        ("create", "sqlmodel.Session.commit"),
        ("read", "sqlmodel.Session.exec"),
    } <= s


def test_a_session_from_a_constructor_a_factory_and_a_context_manager():
    s = _sinks(
        {
            "svc.py": (
                "from contextlib import asynccontextmanager\n"
                "from collections.abc import AsyncGenerator\n"
                "from sqlalchemy.orm import Session, sessionmaker\n"
                "from sqlalchemy.ext.asyncio import AsyncSession\n"
                "def a(engine, row):\n"
                "    with Session(engine) as s:\n        s.add(row)\n"
                "def b(factory: sessionmaker[Session], row):\n"
                "    with factory() as s:\n        s.delete(row)\n"
                "    with factory.begin() as t:\n        t.merge(row)\n"
                "@asynccontextmanager\n"
                "async def session_scope() -> AsyncGenerator[AsyncSession, None]:\n"
                "    yield None\n"
                "async def c(q):\n"
                "    async with session_scope() as s:\n        return await s.execute(q)\n"
            ),
        }
    )
    assert {
        ("a", "sqlalchemy.orm.Session.add"),
        ("b", "sqlalchemy.orm.Session.delete"),
        ("b", "sqlalchemy.orm.Session.merge"),
        ("c", "sqlalchemy.ext.asyncio.AsyncSession.execute"),
    } <= s


def test_a_field_set_from_a_typed_parameter():
    s = _sinks(
        {
            "repo.py": (
                "from sqlalchemy.orm import Session\n"
                "class Repo:\n"
                "    def __init__(self, session: Session):\n        self.session = session\n"
                "    def save(self, x):\n        self.session.add(x)\n"
            ),
        }
    )
    assert ("Repo.save", "sqlalchemy.orm.Session.add") in s


def test_flask_sqlalchemy_db_imported_from_another_module():
    s = _sinks(
        {
            "ext/__init__.py": "",
            "ext/database.py": "from flask_sqlalchemy import SQLAlchemy\ndb = SQLAlchemy()\n",
            "svc.py": (
                "from ext.database import db\n"
                "def put(x):\n    db.session.add(x)\n    db.session.commit()\n"
            ),
        }
    )
    assert {
        ("put", "sqlalchemy.orm.scoped_session.add"),
        ("put", "sqlalchemy.orm.scoped_session.commit"),
    } <= s


DJANGO = {
    "docs/__init__.py": "",
    "docs/models.py": (
        "from django.db import models\n"
        "class Base(models.Model):\n"
        "    class Meta:\n        abstract = True\n"
        "    def touch(self):\n        self.save()\n"
        "class Document(Base):\n    pass\n"
    ),
    "docs/views.py": (
        "from docs.models import Document\n"
        "def listing():\n    return Document.objects.filter(x=1)\n"
        "def make():\n    d = Document(title='a')\n    d.save()\n"
        "def fetch(pk):\n    d = Document.objects.get(pk=pk)\n    d.delete()\n"
        "def pair():\n    d, _ = Document.objects.get_or_create(x=1)\n    d.save()\n"
    ),
}


def test_django_managers_instances_and_self_save():
    s = _sinks(DJANGO)
    assert {
        ("listing", "django.db.models.Manager.filter"),
        ("make", "django.db.models.Model.save"),
        ("fetch", "django.db.models.Manager.get"),
        ("fetch", "django.db.models.Model.delete"),
        ("pair", "django.db.models.Manager.get_or_create"),
        ("pair", "django.db.models.Model.save"),
        ("Base.touch", "django.db.models.Model.save"),
    } <= s


# --- precision guards: these pass today and must keep passing -------------------------


def test_save_on_anything_not_an_orm_model_is_no_sink():
    s = _sinks(
        {
            "app.py": (
                "import requests\n"
                "class Draft:\n    def save(self):\n        pass\n"
                "class Plain:\n    def touch(self):\n        self.save()\n"
                "def a(obj, form):\n    obj.save()\n    form.save()\n"
                "def b():\n    Draft().save()\n"
                "def c(s: requests.Session):\n    s.get('x')\n"
                "def d(thing):\n    thing.objects.filter(x=1)\n"
                "def e(session):\n    session.add(1)\n"  # untyped: a name is not a type
            ),
        }
    )
    assert not {n for _, n in s if n.startswith(("django", "sqlalchemy", "sqlmodel"))}
    assert not any(n.startswith("requests.Session") and "db" in n for _, n in s)


def test_the_tool_row_carries_the_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    files = {
        "app/__init__.py": "",
        "app/main.py": (
            "from fastapi import FastAPI\nfrom sqlmodel import Session\n"
            "app = FastAPI()\n"
            "@app.post('/items')\n"
            "def create(session: Session, item: dict):\n    session.add(item)\n"
        ),
    }
    out = surface_tool.answer(str(_repo(tmp_path, files)))
    (entry,) = out["entries"]
    (reach,) = entry["reach"]
    assert (reach["sink"], reach["category"], reach["mode"]) == (
        "sqlmodel.Session.add",
        "db",
        "write",
    )
    assert "db write sqlmodel.Session.add at app/main.py:6 (in the handler)" in out["text"]
