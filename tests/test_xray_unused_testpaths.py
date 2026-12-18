"""Precision round (2026-12-18 blind sample): which file is a test, which reference
is a test's, and which label wins.

Wrong rows this pins:

- linkding ``SettingsGeneralE2ETestCase`` (bookmarks/tests_e2e/e2e_test_*.py): a
  ``tests_e2e`` directory is a test directory; its classes are never listed.
- dify ``ExternalInvocationService.logical_result``: called from
  services/external_agents/test_service.py, a production module ("Saved-configuration
  Overview tests" is a product feature) that production code imports. A
  ``test_*.py`` that a non-test module imports is not a test file.
- umami ``UmamiApiError.constructor``: ``new UmamiApiError(...)`` in
  packages/api-client/src/http.ts. A TS ``constructor`` is judged by its class (as a
  Python ``__init__`` is skipped as a dunder), never as the word "constructor".
- umami / paperless-ngx escapes recorded at a test site (``escapes_at``
  http.test.ts:192, dashboard.component.spec.ts:77): handing an instance to the
  test runner (``expect(...)``) is not an escape into a library. The first
  ``escapes_at`` is ``min(path, line)``, so ``x.test.ts`` sorts before ``x.ts``.
- memos ``InstanceSetting.GetKey`` (before-run "tests only"): its 7 test mentions are
  all ``GetS3Object().GetKey()``. When a short name is defined on more than one
  receiver, a test text hit does not make one of them "tests only"; a resolved
  test caller edge does.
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
    return {r["symbol"]: r for r in out["unused"]}


def test_tests_e2e_directory_is_a_test_directory(env, tmp_path):
    files = {
        "bookmarks/__init__.py": "",
        "bookmarks/tests_e2e/__init__.py": "",
        "bookmarks/tests_e2e/helpers.py": "class LinkdingE2ETestCase:\n    pass\n",
        "bookmarks/tests_e2e/e2e_test_settings_general.py": (
            "from bookmarks.tests_e2e.helpers import LinkdingE2ETestCase\n\n"
            "class SettingsGeneralE2ETestCase(LinkdingE2ETestCase):\n"
            "    def test_should_enable(self):\n        pass\n"
        ),
        "bookmarks/views.py": "def stranded_view():\n    pass\n",
    }
    rows = _rows(tmp_path, files)
    assert "SettingsGeneralE2ETestCase" not in rows, rows.get("SettingsGeneralE2ETestCase")
    assert "LinkdingE2ETestCase" not in rows, rows.get("LinkdingE2ETestCase")
    assert rows["stranded_view"]["label"] == "dead"


def test_imported_test_named_module_is_production(env, tmp_path):
    files = {
        "api/__init__.py": "",
        "api/services/__init__.py": "",
        "api/services/invocation_service.py": (
            "class ExternalInvocationService:\n"
            "    def logical_result(self):\n        return 1\n"
            "    def only_tested(self):\n        return 2\n"
        ),
        "api/services/test_service.py": (
            '"""Saved-configuration Overview tests: a product feature."""\n'
            "from api.services.invocation_service import ExternalInvocationService\n\n"
            "class TestRunService:\n"
            "    def run(self):\n"
            "        return ExternalInvocationService().logical_result()\n"
        ),
        "api/controllers.py": (
            "from api.services.test_service import TestRunService\n\n"
            "def handler():\n    return TestRunService().run()\n"
        ),
        "api/app.py": "from api.controllers import handler\nhandler()\n",
        "tests/test_invocation.py": (
            "from api.services.invocation_service import ExternalInvocationService\n\n"
            "def test_it():\n    ExternalInvocationService().only_tested()\n"
        ),
    }
    rows = _rows(tmp_path, files)
    hit = "ExternalInvocationService.logical_result"
    assert hit not in rows, rows.get(hit)
    # guard: a real tests/ caller still makes "tests only"
    assert rows["ExternalInvocationService.only_tested"]["label"] == "tests only"


PKG = '{"name": "x", "dependencies": {"vitest": "1"}}\n'


def test_ts_constructor_is_judged_by_its_class(env, tmp_path):
    files = {
        "package.json": PKG,
        "src/errors.ts": (
            "export class UmamiApiError extends Error {\n"
            "  constructor(options: { status: number }) { super(String(options.status)); }\n"
            "}\n"
            "export class Orphan {\n"
            "  constructor() {}\n"
            "}\n"
        ),
        "src/http.ts": (
            "import { UmamiApiError } from './errors';\n"
            "export function call() { throw new UmamiApiError({ status: 500 }); }\n"
        ),
        "src/http.test.ts": (
            "import { UmamiApiError } from './errors';\n" "new UmamiApiError({ status: 1 });\n"
        ),
        "src/main.ts": "import { call } from './http';\ncall();\n",
    }
    rows = _rows(tmp_path, files)
    assert "UmamiApiError.constructor" not in rows, rows.get("UmamiApiError.constructor")
    # guard: a class nothing constructs or names is still dead
    assert rows["Orphan"]["label"] == "dead"


def test_escape_at_a_test_site_is_not_an_escape(env, tmp_path):
    files = {
        "package.json": PKG,
        "src/widget.ts": (
            "export class Widget {\n"
            "  refresh() { return 1; }\n"
            "}\n"
            "export class Shipped {\n"
            "  hook() { return 1; }\n"
            "}\n"
        ),
        "src/widget.test.ts": (
            "import { expect, it } from 'vitest';\n"
            "import { Widget } from './widget';\n"
            "it('x', () => { const w = new Widget(); expect(w).toBeTruthy(); w.refresh(); });\n"
        ),
        "src/main.ts": (
            "import { register } from 'somelib';\n"
            "import { Shipped } from './widget';\n"
            "register(new Shipped());\n"
        ),
    }
    rows = _rows(tmp_path, files)
    w = rows["Widget.refresh"]
    assert "escapes_at" not in w, w
    assert w["label"] == "tests only", w
    # guard: a production escape still makes "maybe external"
    assert rows["Shipped.hook"]["escapes_at"].startswith("src/main.ts:")


def test_shared_method_name_test_hit_is_not_tests_only(env, tmp_path):
    files = {
        "go.mod": "module example.com/x\n\ngo 1.22\n",
        "store/setting.go": (
            "package store\n\n"
            "type InstanceSetting struct{ key string }\n\n"
            "func (x *InstanceSetting) GetKey() string { return x.key }\n\n"
            "type S3Object struct{ key string }\n\n"
            "func (x *S3Object) GetKey() string { return x.key }\n\n"
            "func (x *S3Object) unexportedOnlyTested() string { return x.key }\n"
        ),
        "store/setting_test.go": (
            'package store\n\nimport "testing"\n\n'
            "func TestKey(t *testing.T) {\n"
            "\to := &S3Object{}\n\t_ = o.GetKey()\n\t_ = o.unexportedOnlyTested()\n}\n"
        ),
    }
    rows = _rows(tmp_path, files)
    got = rows.get("InstanceSetting.GetKey")
    assert got is not None and got["label"] != "tests only", got
    # guard: the receiver the test really calls is "tests only"
    assert rows["S3Object.unexportedOnlyTested"]["label"] == "tests only"


def test_a_symbol_in_a_generated_file_is_never_listed(env, tmp_path):
    # memos ``SpacePayload_Icon.GetEmoji`` (row af7990be24e8, kept graded wrong): it is
    # defined in proto/gen/store/space.pb.go, and its "maybe external" came from the
    # generated file's own ``Reset()`` handing ``x`` to protoimpl. Generated code names
    # nothing a person wired (links/generated.py, X23), so unused does not list it.
    files = {
        "go.mod": "module example.com/x\n\ngo 1.22\n",
        "proto/gen/store/space.pb.go": (
            "// Code generated by protoc-gen-go. DO NOT EDIT.\n\n"
            "package store\n\n"
            'import "google.golang.org/protobuf/runtime/protoimpl"\n\n'
            "type SpacePayload_Icon struct{ emoji string }\n\n"
            "func (x *SpacePayload_Icon) Reset() {\n"
            "\t_ = protoimpl.X.MessageStateOf(protoimpl.Pointer(x))\n}\n\n"
            "func (x *SpacePayload_Icon) GetEmoji() string { return x.emoji }\n"
        ),
        "store/space.go": (
            "package store\n\n"
            "type Space struct{ name string }\n\n"
            "func (s *Space) strandedName() string { return s.name }\n"
        ),
    }
    rows = _rows(tmp_path, files)
    leaked = sorted(s for s, r in rows.items() if r.get("path", "").startswith("proto/gen/"))
    assert "SpacePayload_Icon.GetEmoji" not in rows, rows.get("SpacePayload_Icon.GetEmoji")
    assert not leaked, leaked
    # guard: a hand-written unused method is still listed
    assert "Space.strandedName" in rows
