"""Precision round 2 (blind sample 2, 2026-12-18): labels a framework or a base decides.

Wrong rows this pins:

- linkding@<corpus> ``Command`` (bookmarks/management/commands/ensure_superuser.py:5,
  "tests only"): Django runs ``manage.py ensure_superuser`` by the module's path; a
  ``Command`` class in ``<app>/management/commands/<name>.py`` is called by convention
  (like an Alembic ``upgrade``): not listed. The "tests only" came from another
  command's ``Command`` named in a test (test_create_initial_superuser_command.py:6).
- dify@acbaeb20c7 ``TraceContext`` (api/core/telemetry/events.py:17, "maybe external"):
  a ``TypedDict`` with zero references. ``unused_conventions.foreign_bases`` treats any
  base not defined in the repo as a library that instantiates the subclass, but
  ``typing``/``enum``/``abc`` and the builtin exceptions never call back into a
  subclass: dead.
- mealie ``BaseCRUDAPIReadOnly.baseRouteValue`` (frontend/app/lib/api/base/
  base-clients.ts:40, "maybe external"): a getter nothing names, on a class whose base
  (``BaseAPI``) and interface (``CrudAPIInterface``) are both in the repo, in a package
  whose package.json says ``"private": true`` (an app no other package imports). No
  library can call it: dead.
"""

from __future__ import annotations

import pytest

from gingugu.xray import unused_tool
from tests.test_xray_edit_hook import _repo


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def _rows(tmp_path, files) -> dict[str, dict]:
    out = unused_tool.answer(str(_repo(tmp_path, files)), None, 200)
    return {f"{r['path']}::{r['symbol']}": r for r in out["unused"]}


_CMD = (
    "from django.core.management.base import BaseCommand\n\n"
    "class Command(BaseCommand):\n"
    "    def handle(self, *args, **opts):\n"
    "        return 1\n"
)

DJANGO = {
    "app/__init__.py": "",
    "app/management/__init__.py": "",
    "app/management/commands/__init__.py": "",
    "app/management/commands/ensure_superuser.py": _CMD,
    "app/management/commands/backup.py": _CMD,
    "app/other.py": _CMD,  # not under management/commands: no convention
    "app/tests/__init__.py": "",
    "app/tests/test_backup.py": (
        "from app.management.commands.backup import Command\n\n"
        "def test_it():\n"
        "    assert Command().handle() == 1\n"
    ),
}


def test_a_django_management_command_is_called_by_convention(env, tmp_path):
    rows = _rows(tmp_path, DJANGO)
    for path in ("ensure_superuser.py", "backup.py"):
        key = f"app/management/commands/{path}::Command"
        assert key not in rows, rows.get(key)
    # guard: the same class outside management/commands is judged as before
    assert rows["app/other.py::Command"]["label"] in ("maybe external", "tests only")


STDLIB_BASES = {
    "pkg/__init__.py": "",
    "pkg/events.py": (
        "from enum import Enum\n"
        "from typing import NamedTuple, TypedDict\n\n"
        "class TraceContext(TypedDict):\n"
        "    trace_id: str\n\n"
        "class Point(NamedTuple):\n"
        "    x: int\n\n"
        "class Color(Enum):\n"
        "    RED = 1\n\n"
        "class QuotaError(Exception):\n"
        "    pass\n"
    ),
    "pkg/hooks.py": (
        "from somelib import BuildHookInterface\n\n"
        "class CustomHook(BuildHookInterface):\n"
        "    pass\n"
    ),
}


def test_a_typing_enum_or_exception_base_does_not_make_a_class_external(env, tmp_path):
    rows = _rows(tmp_path, STDLIB_BASES)
    for name in ("TraceContext", "Point", "Color", "QuotaError"):
        assert rows[f"pkg/events.py::{name}"]["label"] == "dead", rows[f"pkg/events.py::{name}"]
    # guard: a base from a third-party library still reads as a library hook
    assert rows["pkg/hooks.py::CustomHook"]["label"] == "maybe external"


def _ts(private: bool, base: str) -> dict[str, str]:
    pkg = '{"name": "app"%s}\n' % (', "private": true' if private else "")
    head = "import { Model } from 'somelib';\n" if base == "Model" else ""
    return {
        "frontend/package.json": pkg,
        "frontend/lib/base.ts": (
            head + "export interface CrudAPI { baseRoute: string; }\n"
            "export abstract class BaseAPI { constructor(public requests: number) {} }\n"
            f"export abstract class ReadOnly extends {base} implements CrudAPI {{\n"
            "  public baseRoute = '';\n"
            "  get baseRouteValue() { return this.baseRoute; }\n"
            "}\n"
        ),
        "frontend/lib/use.ts": (
            "import { ReadOnly } from './base';\n"
            "export class Users extends ReadOnly {}\n"
            "export const users = (r: number) => new Users(r);\n"
        ),
        "frontend/main.ts": "import { users } from './lib/use';\nconsole.log(users(1));\n",
    }


def test_a_public_method_in_a_private_app_with_repo_bases_is_dead(env, tmp_path):
    rows = _rows(tmp_path, _ts(private=True, base="BaseAPI"))
    row = rows["frontend/lib/base.ts::ReadOnly.baseRouteValue"]
    assert row["label"] == "dead", row


def test_a_published_package_keeps_maybe_external(env, tmp_path):
    """Guard: without ``"private": true`` another package may import the class."""
    rows = _rows(tmp_path, _ts(private=False, base="BaseAPI"))
    assert rows["frontend/lib/base.ts::ReadOnly.baseRouteValue"]["label"] == "maybe external"


def test_a_library_base_keeps_maybe_external_in_a_private_app(env, tmp_path):
    """Guard: a class extending a library class may have its methods called by it."""
    rows = _rows(tmp_path, _ts(private=True, base="Model"))
    assert rows["frontend/lib/base.ts::ReadOnly.baseRouteValue"]["label"] == "maybe external"


def test_a_private_app_method_named_in_a_vue_template_is_not_dead(env, tmp_path):
    """Guard: the private-app rule must not override a template mention (mealie is Vue)."""
    files = _ts(private=True, base="BaseAPI")
    files["frontend/pages/users.vue"] = "<template><div>{{ api.baseRouteValue }}</div></template>\n"
    rows = _rows(tmp_path, files)
    row = rows.get("frontend/lib/base.ts::ReadOnly.baseRouteValue")
    assert row is None or row["label"] != "dead", row
