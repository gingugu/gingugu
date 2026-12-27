"""Precision round 2, zero_reach (Python): call chains the walk stops at.

Blind sample 2 (2026-12-18, tip 14b3756) graded 16 of 20 ``zero_reach`` rows wrong.
Isolated with fixtures that vary one thing at a time (scratchpad forkD/f1):

1. **A service-locator chain deeper than ``f().a.m()``.** ``symbols_call.Chains._chain``
   (symbols_call.py:34-48) gives a call on a CALL a synthetic ``made`` variable for two
   shapes only: ``f().m()`` (form ``a``) and ``f().a.m()`` (form ``f``). dify reaches its
   services through ``application_services().<group>.<service>.<method>()`` - three
   attributes - so the call is dropped and the entry "reaches no catalogued sink":
   - e01a17deb61b ``POST /inner/api/agent-config/<agent_id>/push``
     (api/controllers/inner_api/plugin/agent_config.py:219,
     ``application_services().agent_apps.config_assets.push(...)``)
   - b4b3f9227b08 traces (console/knowledge_fs/quality.py:561, ``.knowledge_fs.quality``)
   - e38e587a8227 grant revoke (console/knowledge_fs/agent_access.py:170,
     ``.knowledge_agent.connections``)
   - 81bb449b7c99 external dataset (console/datasets/external.py:305, ``.knowledge.external``)
   - dcd2a6a70453 document patch (service_api/dataset/document.py:888,
     ``.knowledge.documents``)
   - 34e0023b204e enterprise app (inner_api/app/app.py:290, ``.apps.enterprise``)
   - f4a5baca498a app info patch (openapi/_app_settings.py:114, ``.apps.console``)
   The assigned form (``s = application_services(); s.a.b.m()``) fails the same way.
2. **A constructor call chained straight into a method.** ``v = C(); v.m()`` links,
   ``C().m()`` does not: the ``made`` record ``Chains`` writes is typed by
   ``symbols_ext.Ext._returned`` (symbols_ext.py:137-165), which for form ``n`` only reads a
   repo function's ``-> T`` (``rtypes``) - a class has none, so the call is unresolved.
   81dc11371bdd ``POST /console/api/file-scan/providers`` (console/file_scan.py:194,
   ``FileScanProviderService().create(...)``).

Guards (green now, must stay green): an unannotated locator stays untyped at any depth; a
chain through an attribute the type does not declare links nothing, even when some other
class defines a method of that name; an external class's constructor chained into a
method never lands on a repo method of the same name.
"""

from __future__ import annotations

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


REPO = (
    "from sqlalchemy.orm import Session\n"
    "class Store:\n"
    "    def __init__(self, session: Session) -> None:\n"
    "        self._s = session\n"
    "    def write(self, e):\n"
    "        self._s.execute(e)\n"  # line 6: the real sink
    "    def label(self, e):\n"
    "        return str(e)\n"
)
SVC = (
    "from dataclasses import dataclass\n"
    "from typing import cast\n"
    "from flask import current_app\n"
    "from api.repo import Store\n"
    "class ConfigAssets:\n"
    "    def __init__(self, store: Store) -> None:\n"
    "        self._store = store\n"
    "    def push(self, e):\n"
    "        self._store.write(e)\n"
    "    def show(self, e):\n"
    "        return self._store.label(e)\n"
    "@dataclass(frozen=True)\n"
    "class Leaf:\n"
    "    config_assets: ConfigAssets\n"
    "@dataclass(frozen=True)\n"
    "class AgentApps:\n"
    "    leaf: Leaf\n"
    "    config_assets: ConfigAssets\n"
    "    raw: dict\n"
    "@dataclass(frozen=True)\n"
    "class ApplicationServices:\n"
    "    agent_apps: AgentApps\n"
    "    config_assets: ConfigAssets\n"
    "def application_services() -> ApplicationServices:\n"
    "    return cast(ApplicationServices, current_app.extensions['svc'])\n"
    "def untyped():\n"
    "    return current_app.extensions['svc']\n"
    "class Other:\n"  # a method named like the real one, on a class no chain types
    "    def push(self, e):\n"
    "        import subprocess\n"
    "        subprocess.run(e)\n"
)
H = (
    "from flask import Flask\n"
    "from api import svc\n"
    "from api.svc import application_services, untyped\n"
    "app = Flask(__name__)\n"
    "@app.post('/three')\n"
    "def three(agent_id):\n"
    "    return application_services().agent_apps.config_assets.push(agent_id)\n"
    "@app.post('/two')\n"
    "def two(agent_id):\n"
    "    return application_services().config_assets.push(agent_id)\n"
    "@app.post('/four')\n"
    "def four(agent_id):\n"
    "    return application_services().agent_apps.leaf.config_assets.push(agent_id)\n"
    "@app.post('/module')\n"
    "def module(agent_id):\n"
    "    return svc.application_services().agent_apps.config_assets.push(agent_id)\n"
    "@app.post('/assigned')\n"
    "def assigned(agent_id):\n"
    "    s = application_services()\n"
    "    return s.agent_apps.config_assets.push(agent_id)\n"
    "@app.get('/pure')\n"
    "def pure(agent_id):\n"
    "    return application_services().agent_apps.config_assets.show(agent_id)\n"
    "@app.post('/untyped')\n"
    "def untyped_call(agent_id):\n"
    "    return untyped().agent_apps.config_assets.push(agent_id)\n"
    "@app.post('/undeclared')\n"
    "def undeclared(agent_id):\n"
    "    return application_services().agent_apps.raw.push(agent_id)\n"
    "@app.post('/missing')\n"
    "def missing(agent_id):\n"
    "    return application_services().agent_apps.nowhere.push(agent_id)\n"
)
FILES = {"api/__init__.py": "", "api/repo.py": REPO, "api/svc.py": SVC, "api/h.py": H}
REAL = ("sqlalchemy.orm.Session.execute", "api/repo.py:6")


@pytest.mark.parametrize("route", ["/three", "/four", "/module", "/assigned"])
def test_a_deep_service_locator_chain_is_followed(tmp_path, env, route):
    rows = _reach(tmp_path, FILES)[route]
    assert [(s, at) for s, at, _ in rows] == [REAL]
    (via,) = [v for *_, v in rows]
    assert "ConfigAssets.push" in via and "Store.write" in via
    assert "Other.push" not in via


def test_control_the_two_attribute_chain_on_the_same_types_reaches_today(tmp_path, env):
    """The fixture is sound: ``f().a.m()`` over the same types already reaches."""
    rows = _reach(tmp_path, FILES)["/two"]
    assert [(s, at) for s, at, _ in rows] == [REAL]


def test_guard_a_deep_chain_into_a_pure_method_reaches_nothing(tmp_path, env):
    assert _reach(tmp_path, FILES)["/pure"] == []


@pytest.mark.parametrize("route", ["/untyped", "/undeclared", "/missing"])
def test_guard_a_chain_the_types_do_not_carry_links_nothing(tmp_path, env, route):
    """No fan-out by method name: ``Other.push`` (which runs a command) is never reached."""
    assert _reach(tmp_path, FILES)[route] == []


# --- 2. constructor chained into a method --------------------------------------------

CTOR = {
    "api/__init__.py": "",
    "api/repo.py": REPO,
    "api/provider.py": (
        "from sqlalchemy.orm import Session\n"
        "from api.repo import Store\n"
        "class ProviderService:\n"
        "    def __init__(self, session: Session | None = None) -> None:\n"
        "        self._store = Store(session)\n"
        "    def create(self, e):\n"
        "        self._store.write(e)\n"
        "    def view(self, e):\n"
        "        return self._store.label(e)\n"
    ),
    "api/h.py": (
        "import json\n"
        "from flask import Flask\n"
        "from api import provider\n"
        "from api.provider import ProviderService\n"
        "app = Flask(__name__)\n"
        "@app.post('/providers')\n"
        "def create(name):\n"
        "    try:\n"
        "        view = ProviderService().create(name)\n"
        "    except ValueError:\n"
        "        raise\n"
        "    return view\n"
        "@app.post('/providers-mod')\n"
        "def create_mod(name):\n"
        "    return provider.ProviderService().create(name)\n"
        "@app.post('/providers-field')\n"
        "def create_field(name):\n"
        "    return ProviderService()._store.write(name)\n"
        "@app.get('/providers-view')\n"
        "def view(name):\n"
        "    return ProviderService().view(name)\n"
        "@app.post('/external')\n"
        "def external(name):\n"
        "    return json.JSONDecoder().decode(name)\n"
    ),
    "api/other.py": (
        "import subprocess\n"
        "class JSONDecoder:\n"
        "    def decode(self, e):\n"
        "        subprocess.run(e)\n"
    ),
}


@pytest.mark.parametrize("route", ["/providers", "/providers-mod", "/providers-field"])
def test_a_constructor_chained_into_a_method_types_the_call(tmp_path, env, route):
    rows = [r for r in _reach(tmp_path, CTOR)[route]]
    assert [(s, at) for s, at, _ in rows] == [REAL]
    assert "Store.write" in rows[0][2]


def test_guard_a_constructor_chain_into_a_pure_method_reaches_nothing(tmp_path, env):
    assert _reach(tmp_path, CTOR)["/providers-view"] == []


def test_guard_an_external_constructor_never_lands_on_a_repo_method_by_name(tmp_path, env):
    assert _reach(tmp_path, CTOR)["/external"] == []
