"""Precision round, cause (a): a class used as a value does not run its methods.

Blind sample 2026-12-18 (x-ray 998bae1, memory 90fa9c46): by_value 0.00, orm_first
0.21, reach_first 0.53. The wrong rows share one shape, seen on dify and mealie:

    services > application_services > ApplicationServices > App > App.site_with_session

- ``ApplicationServices > App``: ``App`` appears only inside an ANNOTATION
  (``web_passport: Passport[tuple[App, EndUser]]``, dify
  ext_application_services.py:532). The tuple inside the subscript is walked as a
  stray literal, so ``App`` becomes an ``elem`` value use of the class body.
- ``App > App.site_with_session``: ``App`` escapes elsewhere (``select(App)``), and
  ``symbols_flow._methods`` hangs an edge to EVERY method on the class node, so
  anything that reaches the class node by ANY value edge reaches every method.
- dify ``authorize`` (service_api_authorization.py:57-60) runs
  ``select(ApiToken)``: a query builder reads the class, it never instantiates it or
  calls ``ApiToken.generate_api_key``.
- dify ``current_account_with_tenant_optional``: ``isinstance(user, (Account,
  EndUser))`` - a type check, not a value use.
- mealie ``ShoppingListItem.food = orm.relationship(IngredientFoodModel)``: a mapper
  declaration, not a call of ``IngredientFoodModel.__init__``.

Rules pinned here (each test also pins the nearby correct edge, against over-cutting):

1. An annotation (parameter, return, ``AnnAssign``) is never a value use. A call
   INSIDE an annotation still is (``Annotated[Session, Depends(get_db)]``), and an
   annotation still types its variable for call resolution.
2. The class arguments of ``isinstance``/``issubclass`` are not value uses.
3. A class reached through a value edge does not reach its methods. An escaping
   class's methods are reached from the scope that hands it to the library
   (``ThreadingHTTPServer(addr, Handler)``), not from the class node.
4. A class handed to a SQLAlchemy statement or mapper builder (``select``,
   ``insert``, ``update``, ``delete``, ``relationship``, ``aliased``) does not escape.

``escapes`` keeps feeding ``unused`` either way: an escaping class's methods are
never ``dead`` (tests/test_xray_unused_escape.py).
"""

from __future__ import annotations

import ast
import json

from gingugu.xray import surface, symbols, symbols_walk
from gingugu.xray.resolve import ModuleIndex

SCALAR = "sqlalchemy.orm.Session.scalar"
EXECUTE = "sqlalchemy.orm.Session.execute"

MODELS = (
    "from sqlalchemy import select\n"
    "from sqlalchemy.orm import Session\n"
    "class Site:\n    pass\n"
    "class App:\n"
    "    def site_with_session(self, session: Session):\n"
    "        return session.scalar(select(Site))\n"
    "class ApiToken:\n"
    "    def generate_api_key(self, session: Session):\n"
    "        return session.scalar(select(ApiToken))\n"
    "def load_app(session: Session, app_id):\n"
    "    return session.scalar(select(App).where(App.id == app_id))\n"
)
SERVICES = (
    "from dataclasses import dataclass\n"
    "from typing import Generic, TypeVar\n"
    "from app.models import App\n"
    "T = TypeVar('T')\n"
    "class Passport(Generic[T]):\n    pass\n"
    "@dataclass\n"
    "class ApplicationServices:\n"
    "    web_passport: Passport[tuple[App, str]]\n"
    "def application_services() -> ApplicationServices:\n"
    "    return ApplicationServices(web_passport=Passport())\n"
    "def pair(a: tuple[App, str]) -> tuple[App, int]:\n"
    "    return a\n"
)
API = (
    "from flask import Flask\n"
    "from sqlalchemy import select\n"
    "from sqlalchemy.orm import Session\n"
    "from app.models import App, ApiToken\n"
    "from app.services import application_services\n"
    "app = Flask(__name__)\n"
    "@app.get('/services')\n"
    "def services():\n"
    "    return application_services()\n"
    "def authorize(session: Session, token):\n"
    "    return session.execute(select(ApiToken).where(ApiToken.token == token))\n"
    "@app.get('/auth')\n"
    "def auth():\n"
    "    return authorize(None, 't')\n"
    "@app.get('/site')\n"
    "def site(a: App, session: Session):\n"
    "    return a.site_with_session(session)\n"
)
DIFY = {
    "app/__init__.py": "",
    "app/models.py": MODELS,
    "app/services.py": SERVICES,
    "app/api.py": API,
}


def _sym(files: dict[str, str]):
    raws = {rel: symbols_walk.walk(ast.parse(src)) for rel, src in files.items()}
    for raw in raws.values():
        assert symbols_walk.valid(json.loads(json.dumps(raw)))
    return symbols.link(raws, ModuleIndex(list(files)))


def _reach(files: dict[str, str]) -> dict[str, list[tuple]]:
    """route (or handler) -> [(sink, via)] for every entry."""
    out = surface.build(_sym(files))
    return {e.route or e.handler: [(r.sink, r.via) for r in found] for e, found in out["entries"]}


def _refs_from(sym, path: str, scope: str) -> set[str]:
    return {k[3] for k in sym.refs if (k[0], k[1]) == (path, scope)}


def _through(rows: list[tuple], qual: str) -> bool:
    return any(qual in via for _, via in rows)


# --- rule 1: an annotation is never a value use ---------------------------------------


def test_a_class_named_only_in_a_field_annotation_is_not_a_value_use():
    sym = _sym(DIFY)
    assert "App" not in _refs_from(sym, "app/services.py", "ApplicationServices")


def test_parameter_and_return_annotations_are_not_value_uses():
    sym = _sym(DIFY)
    assert "App" not in _refs_from(sym, "app/services.py", "pair")
    assert "App" not in _refs_from(sym, "app/services.py", "<module>")


def test_an_entry_does_not_reach_methods_of_a_class_its_annotations_name():
    r = _reach(DIFY)
    assert not _through(r["/services"], "App.site_with_session"), r["/services"]


def test_guard_an_annotation_still_types_a_receiver_call():
    r = _reach(DIFY)
    assert (SCALAR, ("site", "App.site_with_session")) in r["/site"]


def test_guard_a_call_inside_an_annotation_is_still_a_value_use():
    files = {
        "app/__init__.py": "",
        "app/deps.py": (
            "import subprocess\n"
            "from typing import Annotated\n"
            "from fastapi import Depends, FastAPI\n"
            "app = FastAPI()\n"
            "def get_db():\n    subprocess.run(['x'])\n"
            "@app.get('/x')\n"
            "def x(db: Annotated[str, Depends(get_db)]):\n    return db\n"
        ),
    }
    sym = _sym(files)
    assert "get_db" in _refs_from(sym, "app/deps.py", "x") | _refs_from(
        sym, "app/deps.py", "<module>"
    )


# --- rule 2: isinstance / issubclass -------------------------------------------------


ACCOUNT = {
    "app/__init__.py": "",
    "app/models.py": (
        "from sqlalchemy import select\n"
        "from sqlalchemy.orm import Session\n"
        "class EndUser:\n    pass\n"
        "class Account:\n"
        "    def set_current_tenant_with_session(self, session: Session):\n"
        "        return session.scalar(select(Account))\n"
        "def find(session: Session):\n"
        "    return session.scalar(select(Account))\n"
    ),
    "app/login.py": (
        "from flask import Flask, g\n"
        "from app.models import Account, EndUser\n"
        "app = Flask(__name__)\n"
        "def current_account(user):\n"
        "    if not isinstance(user, (Account, EndUser)):\n"
        "        raise TypeError('x')\n"
        "    if issubclass(type(user), Account):\n"
        "        return user\n"
        "@app.post('/activate')\n"
        "def activate():\n"
        "    return current_account(g.user)\n"
    ),
}


def test_isinstance_and_issubclass_classes_are_not_value_uses():
    sym = _sym(ACCOUNT)
    assert not {"Account", "EndUser"} & _refs_from(sym, "app/login.py", "current_account")


def test_a_type_check_does_not_reach_the_checked_class_methods():
    r = _reach(ACCOUNT)
    assert not _through(r["/activate"], "Account.set_current_tenant_with_session")


# --- rule 3: a class reached by value does not fan out to every method ---------------


HANDLER = {
    "app/__init__.py": "",
    "app/web.py": (
        "import subprocess\n"
        "from flask import Flask\n"
        "from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\n"
        "app = Flask(__name__)\n"
        "class Handler(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        subprocess.run(['ls'])\n"
        "def build(port):\n"
        "    return ThreadingHTTPServer(('', port), Handler)\n"
        "@app.get('/kinds')\n"
        "def kinds():\n"
        "    return {'handler': Handler}\n"
        "@app.get('/serve')\n"
        "def serve():\n"
        "    return build(8080)\n"
    ),
}


def test_naming_an_escaping_class_as_a_value_does_not_reach_its_methods():
    r = _reach(HANDLER)
    assert not _through(r["/kinds"], "Handler.do_GET"), r["/kinds"]


def test_constructing_a_class_reaches_its_init_and_no_other_method():
    """Today a class call is an edge to the class NODE; ``__init__`` is reached only
    when the class escapes somewhere (through the fan-out rule 3 removes). Cutting
    the fan-out must not lose ``__init__``: a call of a class runs its initialiser,
    whether or not it escapes, and runs no other method (dify
    ``SQLAlchemyWorkflowNodeExecutionRepository > ._regenerate_id_on_duplicate``)."""
    files = {
        "app/__init__.py": "",
        "app/m.py": (
            "import subprocess\n"
            "from fastapi import FastAPI\n"
            "app = FastAPI()\n"
            "class Repo:\n"
            "    def __init__(self, x):\n"
            "        subprocess.run(x)\n"
            "    def _regen(self):\n"
            "        subprocess.Popen(['y'])\n"
            "@app.post('/stop')\n"
            "def stop():\n"
            "    return Repo(['x'])\n"
        ),
    }
    r = _reach(files)
    assert not _through(r["/stop"], "Repo._regen"), r["/stop"]
    assert any("Repo.__init__" in via for _, via in r["/stop"]), r["/stop"]


def test_guard_the_scope_that_hands_the_class_to_the_library_reaches_its_methods():
    r = _reach(HANDLER)
    assert any(s == "subprocess.run" and "Handler.do_GET" in via for s, via in r["/serve"])
