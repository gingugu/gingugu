"""Precision round 2, zero_reach (Python): sessions made from a factory the walk cannot type.

dify opens nearly every DB session from a ``sessionmaker`` held on ``self``: in api/,
``with self._session_factory(`` 498 times, ``with self._session_factory.begin(`` 192,
``with self._session_maker(`` 111, ``with self._sessions(`` 178. Isolated by fixtures
that vary one thing (scratchpad forkD/f2, f3): a ``sessionmaker[Session]`` PARAMETER
already types ``sf()`` and ``sf.begin()``, assigned or under ``with``; the same factory
on ``self`` types neither.

3. **Calling a typed ``self`` field.** ``self._sf = sf`` with ``sf: sessionmaker[Session]``
   gives the field a type, but ``self._sf()`` is a call on an ATTRIBUTE: ``Chains._callee``
   (symbols_call.py:51-58) refuses ``self.x``, and ``ext.with_item`` / ``ext.made``
   (symbols_ext_walk.py:93-114) record only ``f()`` / ``mod.f()``. So ``session`` is
   untyped and every ``session.execute`` below it is no sink. Rows:
   - 35774e8576d2 ``POST /console/api/init`` -> InitValidationService.validate_password
     -> InstallationStateRepository.has_tenants
     (api/repositories/installation_state_repository.py:29)
   - 8553ae235649 ``POST /openapi/v1/oauth/device/token`` -> token_is_live ->
     DeviceTokenRepository.is_live (api/repositories/oauth/device_token_repository.py:182)
   - f2f213385402 ``POST /email-code-login`` and b1a919b38fb9
     ``POST /api/email-code-login/validity`` -> WebAuthenticationService ->
     SQLAlchemyAccountRepository.find_for_authentication
     (api/repositories/account/repository.py:301)
   - 81dc11371bdd (with the constructor chain of the chains spec)
     FileScanProviderService.create (api/services/file_scan/provider_service.py:107):
     ``self._session_maker = session_maker or session_factory.get_session_maker()`` with
     ``session_maker: sessionmaker[Session] | None``.
4. **``with f() as s`` for a repo function declared ``-> Session``.** ``s = f()`` links
   (a ``made`` record, typed by ``rtypes``); ``with f() as s`` writes a ``derived`` record
   (symbols_ext_walk.py:93-101), which never reads ``rtypes``. dify ``with
   session_factory.create_session() as session:`` (104 in api/; core/db/session_factory.py:19).

Guards: an unannotated factory field stays untyped; calling a field typed as a repo class
with no ``__call__`` is no session; ``with self._lock:`` binds nothing; the parameter forms
that work today keep working.
"""

from __future__ import annotations

import pytest

from gingugu.xray import surface_tool
from tests.test_xray_edit_hook import _repo


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def _reach(tmp_path, files) -> dict[str, list[tuple[str, str]]]:
    """route -> [(sink, path:line)] over every entry."""
    out = surface_tool.answer(str(_repo(tmp_path, files)), None, 200)
    return {
        e["route"]: [(r["sink"], f"{r['path']}:{r['line']}") for r in e["reach"]]
        for e in out["entries"]
    }


EXEC = "sqlalchemy.orm.Session.execute"

REPO = (
    "from threading import Lock\n"  # 1
    "from sqlalchemy.orm import Session, sessionmaker\n"
    "from app.db import session_factory\n"
    "class Repo:\n"
    "    def __init__(self, session_factory: sessionmaker[Session]) -> None:\n"  # 5
    "        self._session_factory = session_factory\n"
    "    def with_call(self, e):\n"
    "        with self._session_factory() as session:\n"
    "            return session.execute(e)\n"  # 9
    "    def assigned(self, e):\n"
    "        session = self._session_factory()\n"
    "        return session.execute(e)\n"  # 12
    "    def with_begin(self, e):\n"
    "        with self._session_factory.begin() as session:\n"
    "            return session.execute(e)\n"  # 15
    "class Annotated:\n"
    "    _sessions: sessionmaker[Session]\n"
    "    def read(self, e):\n"
    "        with self._sessions() as session:\n"
    "            return session.execute(e)\n"  # 20
    "class Optional:\n"
    "    def __init__(self, session_maker: sessionmaker[Session] | None = None) -> None:\n"
    "        self._session_maker = session_maker or session_factory.get_session_maker()\n"
    "    def create(self, e):\n"
    "        with self._session_maker() as session:\n"
    "            return session.execute(e)\n"  # 26
    "def module_with(e):\n"
    "    with session_factory.create_session() as session:\n"
    "        return session.execute(e)\n"  # 29
    "class Builder:\n"
    "    def build(self) -> 'Builder':\n"
    "        return self\n"
    "class Guards:\n"
    "    def __init__(self, factory, builder: Builder) -> None:\n"  # 34
    "        self._factory = factory\n"
    "        self._builder = builder\n"
    "        self._lock = Lock()\n"
    "    def untyped(self, e):\n"
    "        with self._factory() as session:\n"
    "            return session.execute(e)\n"
    "    def not_callable(self, e):\n"
    "        with self._builder() as session:\n"
    "            return session.execute(e)\n"
    "    def lock(self, e):\n"
    "        with self._lock:\n"
    "            return e.execute(1)\n"
    "def param_with(sf: sessionmaker[Session], e):\n"
    "    with sf() as session:\n"
    "        return session.execute(e)\n"  # 49
    "def param_begin(sf: sessionmaker[Session], e):\n"
    "    with sf.begin() as session:\n"
    "        return session.execute(e)\n"  # 52
)
DB = (
    "from sqlalchemy.orm import Session, sessionmaker\n"
    "def get_session_maker() -> sessionmaker[Session]:\n"
    "    return sessionmaker()\n"
    "def create_session() -> Session:\n"
    "    return get_session_maker()()\n"
)
H = (
    "from flask import Flask\n"
    "from app.repo import Annotated, Guards, Optional, Repo, module_with, param_begin, param_with\n"
    "app = Flask(__name__)\n"
    "@app.post('/with-call')\n"
    "def a(r: Repo):\n    return r.with_call(1)\n"
    "@app.post('/assigned')\n"
    "def b(r: Repo):\n    return r.assigned(1)\n"
    "@app.post('/with-begin')\n"
    "def c(r: Repo):\n    return r.with_begin(1)\n"
    "@app.post('/class-annotated')\n"
    "def d(r: Annotated):\n    return r.read(1)\n"
    "@app.post('/optional-or')\n"
    "def e(r: Optional):\n    return r.create(1)\n"
    "@app.post('/module-with')\n"
    "def f():\n    return module_with(1)\n"
    "@app.post('/untyped')\n"
    "def g(r: Guards):\n    return r.untyped(1)\n"
    "@app.post('/not-callable')\n"
    "def h(r: Guards):\n    return r.not_callable(1)\n"
    "@app.post('/lock')\n"
    "def i(r: Guards):\n    return r.lock(1)\n"
    "@app.post('/param-with')\n"
    "def j():\n    return param_with(None, 1)\n"
    "@app.post('/param-begin')\n"
    "def k():\n    return param_begin(None, 1)\n"
)
FILES = {
    "app/__init__.py": "",
    "app/db/__init__.py": "",
    "app/db/session_factory.py": DB,
    "app/repo.py": REPO,
    "app/h.py": H,
}

REAL = {
    "/with-call": 9,
    "/assigned": 12,
    "/with-begin": 15,
    "/class-annotated": 20,
    "/optional-or": 26,
    "/module-with": 29,
}


@pytest.mark.parametrize("route", sorted(REAL))
def test_a_session_from_a_typed_factory_is_a_session(tmp_path, env, route):
    assert _reach(tmp_path, FILES)[route] == [(EXEC, f"app/repo.py:{REAL[route]}")]


@pytest.mark.parametrize("route,line", [("/param-with", 49), ("/param-begin", 52)])
def test_guard_the_parameter_forms_keep_working(tmp_path, env, route, line):
    assert _reach(tmp_path, FILES)[route] == [(EXEC, f"app/repo.py:{line}")]


@pytest.mark.parametrize("route", ["/untyped", "/not-callable", "/lock"])
def test_guard_no_session_is_invented(tmp_path, env, route):
    assert _reach(tmp_path, FILES)[route] == []
