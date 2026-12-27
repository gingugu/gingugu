"""Precision round, reach (Python): the typed hops a precise resolver must follow.

18 of 20 ``zero_reach`` rows were wrong in the blind sample of 2026-12-18. On 998bae1
the dify ones "reach" - but only through the class-escape edges the same sample
rejected (``... > application_services > ApplicationServices > App >
App.site_with_session``), which Fork A removes. These specs pin the REAL path each
row takes, so reach survives that cut. Each hop was isolated by a fixture that varies
one thing (constructors, parameter annotations, dataclass fields, ``self.f = T(...)``
fields, Protocol dispatch, ``TYPE_CHECKING`` and function-local imports, ``p / "a"``
on a parameter: all already work):

1. **A repo function's return annotation types its call.** dify
   ``application_services() -> ApplicationServices`` (``return cast(...)``), then
   ``application_services().consumer.set_favorite(...)``: a dataclass field typed
   ``ConsumerService``, whose method reaches ``session.execute`` through a Protocol.
   Chained (``f().a.m()``, ``f().m()``) and assigned (``s = f(); s.a.m()``) alike.
   (1a4b3dbf8819, ddad018c7406, 691bf277265d, 2710814119ab, a1ca0f637816, e9ffc07a2f5a)
2. **A property types ``self.<name>``.** mealie ``@cached_property def mixins(self):
   return HttpRepo[C, R, U](self.repo, ...)`` then ``self.mixins.get_one(item_id)``:
   a ``property``/``functools.cached_property`` method's return annotation, else its
   single returned constructor (a subscripted generic constructor included), is the
   type of ``self.<name>``. (15c286600a59)
3. **A Path derived from a typed field is a Path.** langflow ``path = options.target /
   relative; path.write_text(...)`` with ``options: InitOptions`` and ``target: Path``:
   ``/`` and the Path-returning methods (``surface_orm.PATH_RETURNS``) propagate from a
   typed attribute chain ``x.f`` exactly as they do from a bare name. (b6c6473c70b4)

Guards: an unannotated function returning a bare name stays untyped (nothing
invented); a typed call into a pure method reaches nothing; the reach row names the
real hop (``via``), never a type mentioned only in an annotation.
"""

from __future__ import annotations

import sys

import pytest

from gingugu.xray import surface_tool
from tests.test_xray_edit_hook import _repo


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def _reach(tmp_path, files) -> dict[str, list[tuple[str, str, tuple[str, ...]]]]:
    """route -> [(sink, path:line, via)] over every entry."""
    out = surface_tool.answer(str(_repo(tmp_path, files)), None, 200)
    return {
        e["route"]: [(r["sink"], f"{r['path']}:{r['line']}", tuple(r["via"])) for r in e["reach"]]
        for e in out["entries"]
    }


# --- 1. return annotations -----------------------------------------------------------

DIFY = {
    "api/__init__.py": "",
    "api/models.py": (
        "from sqlalchemy.orm import Session\n"
        "class App:\n"
        "    def site_with_session(self, session: Session):\n"
        "        return session.scalar(1)\n"
    ),
    "api/consumer.py": (
        "from typing import Protocol\n"
        "class ConsumerAppsStore(Protocol):\n"
        "    def favorite(self, app_id: str, enabled: bool) -> None: ...\n"
        "class ConsumerService:\n"
        "    def __init__(self, apps: ConsumerAppsStore) -> None:\n"
        "        self._apps = apps\n"
        "    def set_favorite(self, app_id: str, enabled: bool) -> None:\n"
        "        self._apps.favorite(app_id, enabled)\n"
        "    def label(self, app_id: str) -> str:\n"
        "        return app_id.upper()\n"
    ),
    "api/repo.py": (
        "from sqlalchemy import update\n"
        "from sqlalchemy.orm import Session\n"
        "class SqlConsumerAppsStore:\n"
        "    def __init__(self, session: Session) -> None:\n"
        "        self._session = session\n"
        "    def favorite(self, app_id: str, enabled: bool) -> None:\n"
        "        self._session.execute(update(app_id))\n"  # line 7: the real sink
    ),
    "api/services.py": (
        "from dataclasses import dataclass\n"
        "from typing import cast\n"
        "from flask import current_app\n"
        "from api.consumer import ConsumerService\n"
        "from api.models import App\n"
        "@dataclass(frozen=True, slots=True)\n"
        "class ApplicationServices:\n"
        "    consumer: ConsumerService\n"
        "    owner: App | None = None\n"  # a type only annotated: no hop to App
        "def application_services() -> ApplicationServices:\n"
        "    return cast(ApplicationServices, current_app.extensions['svc'])\n"
        "def consumer() -> ConsumerService:\n"
        "    return application_services().consumer\n"
        "def untyped():\n"
        "    return _S\n"
    ),
    "api/me.py": (
        "from flask import Flask\n"
        "from api.services import application_services, consumer, untyped\n"
        "app = Flask(__name__)\n"
        "@app.put('/chained/<app_id>')\n"
        "def chained(app_id):\n"
        "    application_services().consumer.set_favorite(app_id, True)\n"
        "@app.put('/direct/<app_id>')\n"
        "def direct(app_id):\n"
        "    consumer().set_favorite(app_id, True)\n"
        "@app.put('/assigned/<app_id>')\n"
        "def assigned(app_id):\n"
        "    svc = application_services()\n"
        "    svc.consumer.set_favorite(app_id, True)\n"
        "@app.get('/pure/<app_id>')\n"
        "def pure(app_id):\n"
        "    return application_services().consumer.label(app_id)\n"
        "@app.put('/untyped/<app_id>')\n"
        "def untyped_call(app_id):\n"
        "    untyped().consumer.set_favorite(app_id, True)\n"
    ),
}
REAL = ("sqlalchemy.orm.Session.execute", "api/repo.py:7")


@pytest.mark.parametrize("route", ["/chained/<app_id>", "/direct/<app_id>", "/assigned/<app_id>"])
def test_a_return_annotation_types_the_call(tmp_path, env, route):
    rows = _reach(tmp_path, DIFY)[route]
    assert [(s, at) for s, at, _ in rows] == [REAL]
    (via,) = [v for *_, v in rows]
    assert "ConsumerService.set_favorite" in via and "SqlConsumerAppsStore.favorite" in via
    assert not any("App" == hop or hop.startswith("App.") for hop in via)


def test_guard_a_typed_call_into_a_pure_method_reaches_nothing(tmp_path, env):
    assert _reach(tmp_path, DIFY)["/pure/<app_id>"] == []


def test_guard_an_unannotated_function_stays_untyped(tmp_path, env):
    assert _reach(tmp_path, DIFY)["/untyped/<app_id>"] == []


# --- 2. properties -------------------------------------------------------------------

# ``class C[T]:`` parses only on Python 3.12+, and X-ray reads a file with the interpreter
# it runs on. 3.11 gets the same generic class spelled the older way.
_GENERIC_CLASS = (
    "class HttpRepo[C, R]:\n"
    if sys.version_info >= (3, 12)
    else "from typing import Generic, TypeVar\nC = TypeVar('C')\nR = TypeVar('R')\n"
    "class HttpRepo(Generic[C, R]):\n"
)

MEALIE = {
    "app/__init__.py": "",
    "app/repo.py": (
        "from sqlalchemy.orm import Session\n"
        "class RepositoryGeneric:\n"
        "    session: Session\n"
        "    def get_one(self, item_id):\n"
        "        return self.session.execute(item_id)\n"  # line 5
    ),
    "app/mixins.py": (
        "from app.repo import RepositoryGeneric\n"
        + _GENERIC_CLASS
        + "    repo: RepositoryGeneric\n"
        "    def __init__(self, repo: RepositoryGeneric) -> None:\n"
        "        self.repo = repo\n"
        "    def get_one(self, item_id):\n"
        "        return self.repo.get_one(item_id)\n"
    ),
}


def _ctl(prop: str) -> str:
    return (
        "from functools import cached_property\n"
        "from fastapi import APIRouter\n"
        "from app.mixins import HttpRepo\n"
        "from app.repo import RepositoryGeneric\n"
        "router = APIRouter()\n"
        "class Controller:\n"
        "    repo: RepositoryGeneric\n" + prop + "    @router.get('/{item_id}')\n"
        "    def get_one(self, item_id: int):\n"
        "        return self.mixins.get_one(item_id)\n"
    )


PROPS = {
    "cached-generic-ctor": "    @cached_property\n    def mixins(self):\n"
    "        return HttpRepo[int, int](self.repo)\n",
    "cached-annotated": "    @cached_property\n    def mixins(self) -> HttpRepo:\n"
    "        return make(self.repo)\n",
    "property-ctor": "    @property\n    def mixins(self):\n        return HttpRepo(self.repo)\n",
}


@pytest.mark.parametrize("form", sorted(PROPS))
def test_a_property_types_self_attribute(tmp_path, env, form):
    rows = _reach(tmp_path, MEALIE | {"app/ctl.py": _ctl(PROPS[form])})["/{item_id}"]
    assert [(s, at) for s, at, _ in rows] == [("sqlalchemy.orm.Session.execute", "app/repo.py:5")]
    assert "HttpRepo.get_one" in rows[0][2]


def test_guard_a_property_returning_a_bare_name_stays_untyped(tmp_path, env):
    prop = "    @property\n    def mixins(self):\n        return self._m\n"
    assert _reach(tmp_path, MEALIE | {"app/ctl.py": _ctl(prop)})["/{item_id}"] == []


# --- 3. a Path derived from a typed field --------------------------------------------


def _lf(body: str) -> dict[str, str]:
    return {
        "lfx/__init__.py": "",
        "lfx/tpl.py": (
            "from __future__ import annotations\n"
            "from dataclasses import dataclass\n"
            "from typing import TYPE_CHECKING\n"
            "if TYPE_CHECKING:\n    from pathlib import Path\n"
            "@dataclass(frozen=True)\nclass InitOptions:\n    target: Path\n"
            "def init_extension(options: InitOptions, relative: str):\n" + body
        ),
        "lfx/cli.py": (
            "import typer\napp = typer.Typer()\n"
            "@app.command(name='init')\ndef init_command(target: str):\n"
            "    from lfx.tpl import InitOptions, init_extension\n"
            "    init_extension(InitOptions(target), 'a.txt')\n"
        ),
    }


@pytest.mark.parametrize(
    "body",
    [
        "    path = options.target / relative\n    path.write_text('x')\n",
        "    path = options.target.joinpath(relative)\n    path.write_text('x')\n",
        "    (options.target / relative).write_text('x')\n",
    ],
)
def test_a_path_derived_from_a_typed_field_is_a_path(tmp_path, env, body):
    rows = _reach(tmp_path, _lf(body))["init"]
    assert [s for s, *_ in rows] == ["pathlib.Path.write_text"]


def test_guard_a_derived_value_of_an_untyped_field_is_nothing(tmp_path, env):
    body = "    path = options.other / relative\n    path.write_text('x')\n"
    assert _reach(tmp_path, _lf(body))["init"] == []
