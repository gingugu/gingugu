"""Precision round (2026-12-18 blind sample): definitions a framework calls by
convention, with no mention of their name anywhere, are not ``dead`` / ``tests only``.

Wrong rows this pins, one test each (mechanism, then the guard that keeps a
genuinely unused sibling listed):

- dify ``AgentDetailPageSidebarSlot`` / ``AgentConfigureDetailSidebarSlot``: the
  default export of a Next.js app-router ``page.tsx`` (under ``(group)`` and
  ``@slot`` segments) is rendered by the router. Same for ``layout``, ``loading``,
  ``error``, ``not-found``, ``template``, ``default``.
- gitea ``Window`` (web_src/js/globals.d.ts:24): ``interface Window`` in a .d.ts
  merges into the lib global; it is never "used" by name.
- outline ``DocumentStateProcessor``: queues/processors/index.ts calls
  ``requireDirectory(__dirname)`` and takes every sibling's default export.
- gitea ``swaggerResponseUserHeatmapData`` / ``swaggerResponseLicenseTemplateInfo``:
  a ``// swagger:response`` comment directive above the type is go-swagger's use.
- linkding ``UserProfileSerializer.Meta``: a nested class of a class with a
  library base (DRF ``ModelSerializer``) is read by the library's metaclass.
- full-stack-fastapi-template ``downgrade``: Alembic calls a revision module's
  ``upgrade`` / ``downgrade`` (a module with ``revision`` / ``down_revision``).
- dify ``TimezoneConversionTool``: its base is handed to a loader as a value
  (``load_single_subclass_from_source(..., parent_type=BuiltinTool)``), which
  imports the file by path and instantiates the subclass.

"Not dead" means absent from the listing or "maybe external"; either is right.
"""

from __future__ import annotations

import pytest

from gingugu.xray import unused_tool
from tests.test_xray_edit_hook import _repo

OK = (None, "maybe external")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))


def _labels(tmp_path, files) -> dict[str, str]:
    out = unused_tool.answer(str(_repo(tmp_path, files)), None, 200)
    return {r["symbol"]: r["label"] for r in out["unused"]}


PKG = '{"name": "x", "dependencies": {"next": "15", "react": "19"}}\n'


def test_next_app_router_default_exports(env, tmp_path):
    base = "web/app/(console)/@detailSidebar/agents/[agentId]"
    files = {
        "package.json": PKG,
        f"{base}/page.tsx": (
            "export default function AgentDetailPageSidebarSlot() { return null }\n"
            "export function strandedHelper() { return 1 }\n"
        ),
        f"{base}/layout.tsx": "export default function SlotLayout() { return null }\n",
        "web/components/orphan.tsx": "export default function OrphanWidget() { return null }\n",
    }
    got = _labels(tmp_path, files)
    assert got.get("AgentDetailPageSidebarSlot") in OK, got
    assert got.get("SlotLayout") in OK, got
    # guards: a named export Next never calls, and a default export outside app/
    assert got["strandedHelper"] == "dead"
    assert got["OrphanWidget"] == "dead"


def test_dts_global_interface_augmentation(env, tmp_path):
    files = {
        "package.json": PKG,
        "web_src/js/globals.d.ts": "interface Window {\n  config: { appUrl: string };\n}\n",
        "web_src/js/shapes.ts": "export interface OrphanShape {\n  a: number;\n}\n",
    }
    got = _labels(tmp_path, files)
    assert got.get("Window") in OK, got
    assert got["OrphanShape"] == "dead"


def test_require_directory_loader(env, tmp_path):
    files = {
        "package.json": PKG,
        "server/utils/fs.ts": (
            "export function requireDirectory<T>(dir: string): [T, string][] { return [] }\n"
        ),
        "server/queues/processors/index.ts": (
            "import { requireDirectory } from '../../utils/fs';\n"
            "const processors: Record<string, unknown> = {};\n"
            "requireDirectory<{ default: unknown }>(__dirname).forEach(([m, id]) => {\n"
            "  processors[id] = m.default;\n"
            "});\n"
            "export default processors;\n"
        ),
        "server/queues/processors/DocumentStateProcessor.ts": (
            "export default class DocumentStateProcessor {}\n"
        ),
        "server/queues/other/Stray.ts": "export default class StrayProcessor {}\n",
        "server/worker.ts": (
            "import processors from './queues/processors';\nconsole.log(processors);\n"
        ),
    }
    got = _labels(tmp_path, files)
    assert got.get("DocumentStateProcessor") in OK, got
    # guard: a default-export class in a directory no loader walks
    assert got["StrayProcessor"] == "dead"


def test_go_swagger_comment_directive(env, tmp_path):
    files = {
        "go.mod": "module example.com/x\n\ngo 1.22\n",
        "swagger/user.go": (
            "package swagger\n\n"
            "// UserHeatmapData\n"
            "// swagger:response UserHeatmapData\n"
            'type swaggerResponseUserHeatmapData struct {\n\tBody []int `json:"body"`\n}\n\n'
            "// just a comment\n"
            "type strandedShape struct {\n\tA int\n}\n"
        ),
    }
    got = _labels(tmp_path, files)
    assert got.get("swaggerResponseUserHeatmapData") in OK, got
    assert got["strandedShape"] == "dead"


def test_nested_meta_of_library_based_class(env, tmp_path):
    files = {
        "bookmarks/__init__.py": "",
        "bookmarks/serializers.py": (
            "from rest_framework import serializers\n\n"
            "class UserProfileSerializer(serializers.ModelSerializer):\n"
            "    class Meta:\n"
            "        fields = ['theme']\n\n"
            "class Plain:\n"
            "    class Inner:\n"
            "        pass\n\n"
            "def use():\n    return UserProfileSerializer, Plain\n"
        ),
        "bookmarks/app.py": "from bookmarks.serializers import use\nuse()\n",
    }
    got = _labels(tmp_path, files)
    assert got.get("UserProfileSerializer.Meta") in OK, got
    # guard: a nested class of a plain in-repo class nothing names
    assert got["Plain.Inner"] == "dead"


def test_alembic_revision_functions(env, tmp_path):
    files = {
        "backend/app/__init__.py": "",
        "backend/app/alembic/versions/d98dd8ec85a3_edit.py": (
            'revision = "d98dd8ec85a3"\n'
            'down_revision = "9c0a54914c78"\n\n'
            "def upgrade():\n    pass\n\n"
            "def downgrade():\n    pass\n\n"
            "def stranded_helper():\n    pass\n"
        ),
    }
    got = _labels(tmp_path, files)
    assert got.get("upgrade") in OK, got
    assert got.get("downgrade") in OK, got
    assert got["stranded_helper"] == "dead"


def test_subclass_loaded_through_base_passed_as_value(env, tmp_path):
    files = {
        "core/__init__.py": "",
        "core/tool.py": "class BuiltinTool:\n    pass\n\nclass OtherBase:\n    pass\n",
        "core/loader.py": (
            "import importlib.util\n\n"
            "def load_single_subclass_from_source(*, module_name, script_path, parent_type):\n"
            "    spec = importlib.util.spec_from_file_location(module_name, script_path)\n"
            "    return spec\n"
        ),
        "core/provider.py": (
            "from core.loader import load_single_subclass_from_source\n"
            "from core.tool import BuiltinTool\n\n"
            "def load(name):\n"
            "    return load_single_subclass_from_source(\n"
            "        module_name=name, script_path=name + '.py', parent_type=BuiltinTool\n"
            "    )\n"
        ),
        "core/providers/__init__.py": "",
        "core/providers/time/__init__.py": "",
        "core/providers/time/timezone_conversion.py": (
            "from core.tool import BuiltinTool, OtherBase\n\n"
            "class TimezoneConversionTool(BuiltinTool):\n    pass\n\n"
            "class StrayTool(OtherBase):\n    pass\n"
        ),
        "core/app.py": "from core.provider import load\nload('x')\n",
    }
    got = _labels(tmp_path, files)
    assert got.get("TimezoneConversionTool") in OK, got
    # guard: a subclass of a base nothing hands to a loader
    assert got["StrayTool"] == "dead"
