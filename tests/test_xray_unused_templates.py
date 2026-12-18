"""Precision round (2026-12-18 blind sample): ``unused`` is blind to non-code text.

``unused_refs.count`` reads only the files X-ray parses (``lang.extensions()``:
.py .go .ts/.js .tf), so a name used from an Angular template, a Vue SFC, an MDX
page or a packaging manifest reads as never mentioned. Wrong rows this pins:

- paperless-ngx: ``ConfirmButtonComponent.onConfirm`` (``(click)=`` in
  confirm-button.component.html:21), ``OcrTemplateEditorComponent.ocrLanguageArray``
  (``[ngModel]``), ``SelectComponent.filterButtonTitle`` (``{{ }}``),
  ``onVersionFileSelected`` / ``submitEditedVersionLabel`` / ``onNavChange`` /
  ``openCustomFieldsDropdown`` / ``onDrop`` (``(event)=`` bindings);
- mealie: ``useRegistration``, ``useCookbook``, ``useShoppingListItemEditor``
  (imported and called in .vue ``<script setup>``), ``EmailAPI.sendForgotPassword``
  (``api.email.sendForgotPassword`` in pages/forgot-password.vue:103);
- gitea: ``trN`` (WorkflowGraph.vue:7,126);
- dify: ``InfotipLinkDemo`` (imported in infotip/index.mdx:8), ``MilvusVectorFactory``
  and ``AnalyticdbVectorFactory`` (``[project.entry-points]`` in pyproject.toml).

Rule: a word-bounded mention in a tracked template or manifest (.html next to a
component, .vue, .svelte, .mdx, pyproject.toml / setup.cfg entry points) is a
code reference, as a mention in .ts is. A mention in prose (README.md) is not:
the guard below keeps a name only a README names flagged.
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


PKG = '{"name": "x", "dependencies": {"@angular/core": "1", "vue": "3"}}\n'

ANGULAR = {
    "package.json": PKG,
    "src/app/confirm.component.ts": (
        "import { Component } from '@angular/core';\n"
        "@Component({ selector: 'c', templateUrl: './confirm.component.html' })\n"
        "export class ConfirmComponent {\n"
        "  onConfirm(event: Event) { return event; }\n"
        "  ocrLanguageArray(zone: string) { return [zone]; }\n"
        "  get filterButtonTitle() { return 'x'; }\n"
        "  onDrop(event: Event) { return event; }\n"
        "  neverBound() { return 1; }\n"
        "}\n"
    ),
    "src/app/confirm.component.html": (
        '<button (click)="onConfirm($event)" title="{{ filterButtonTitle }}">ok</button>\n'
        '<select [ngModel]="ocrLanguageArray(zone)"></select>\n'
        '<div cdkDropList (cdkDropListDropped)="onDrop($event)"></div>\n'
    ),
    "src/app/confirm.component.spec.ts": (
        "import { ConfirmComponent } from './confirm.component';\n"
        "it('x', () => { const c = new ConfirmComponent(); c.onDrop(null as any); });\n"
    ),
}


def test_angular_template_bindings_are_references(env, tmp_path):
    rows = _rows(tmp_path, ANGULAR)
    for name in ("onConfirm", "ocrLanguageArray", "filterButtonTitle", "onDrop"):
        assert f"ConfirmComponent.{name}" not in rows, rows.get(f"ConfirmComponent.{name}")
    # guard: a public method no template or code names is still listed
    assert rows["ConfirmComponent.neverBound"]["label"] == "maybe external"


VUE = {
    "package.json": PKG,
    "app/composables/use-cookbook.ts": (
        "export function useCookbook() { return 1; }\n"
        "export function useNothing() { return 2; }\n"
    ),
    "app/lib/api/email.ts": (
        "export class EmailAPI {\n"
        "  sendForgotPassword(email: string) { return email; }\n"
        "  neverSent() { return 0; }\n"
        "}\n"
        "export const api = { email: new EmailAPI() };\n"
    ),
    "app/pages/CookbookPage.vue": (
        "<template><div>{{ book }}</div></template>\n"
        '<script setup lang="ts">\n'
        "import { useCookbook } from '~/composables/use-cookbook';\n"
        "import { api } from '~/lib/api/email';\n"
        "const book = useCookbook();\n"
        "api.email.sendForgotPassword('a@b');\n"
        "</script>\n"
    ),
    "app/composables/use-cookbook.test.ts": (
        "import { useCookbook } from './use-cookbook';\nuseCookbook();\n"
    ),
}


def test_vue_sfc_script_uses_are_references(env, tmp_path):
    rows = _rows(tmp_path, VUE)
    assert "useCookbook" not in rows, rows.get("useCookbook")
    assert "EmailAPI.sendForgotPassword" not in rows, rows.get("EmailAPI.sendForgotPassword")
    # guards: nothing names these, in .vue or anywhere
    assert rows["useNothing"]["label"] == "dead"
    assert rows["EmailAPI.neverSent"]["label"] == "maybe external"


MDX = {
    "package.json": PKG,
    "docs/components/infotip/demos/link.tsx": (
        "export default function InfotipLinkDemo() { return null; }\n"
        "export function OrphanDemo() { return null; }\n"
    ),
    "docs/components/infotip/index.mdx": (
        "import InfotipLinkDemo from './demos/link'\n\n# Infotip\n\n<InfotipLinkDemo />\n"
    ),
}


def test_mdx_imports_are_references(env, tmp_path):
    rows = _rows(tmp_path, MDX)
    assert "InfotipLinkDemo" not in rows, rows.get("InfotipLinkDemo")
    assert rows["OrphanDemo"]["label"] == "dead"


ENTRY_POINTS = {
    "providers/vdb-milvus/pyproject.toml": (
        '[project]\nname = "vdb-milvus"\n\n'
        '[project.entry-points."dify.vector_backends"]\n'
        'milvus = "dify_vdb_milvus.milvus_vector:MilvusVectorFactory"\n'
    ),
    "providers/vdb-milvus/src/dify_vdb_milvus/__init__.py": "",
    "providers/vdb-milvus/src/dify_vdb_milvus/milvus_vector.py": (
        "class MilvusVectorFactory:\n    pass\n\nclass OrphanFactory:\n    pass\n"
    ),
    "providers/vdb-milvus/tests/test_milvus.py": (
        "from dify_vdb_milvus.milvus_vector import MilvusVectorFactory\n\n"
        "def test_it():\n    MilvusVectorFactory()\n"
    ),
}


def test_pyproject_entry_point_is_a_reference(env, tmp_path):
    rows = _rows(tmp_path, ENTRY_POINTS)
    assert "MilvusVectorFactory" not in rows, rows.get("MilvusVectorFactory")
    assert rows["OrphanFactory"]["label"] == "dead"


def test_ts_private_method_with_no_reference_is_dead(env, tmp_path):
    """``_label`` reads visibility from the leading ``_`` only, so a TS ``private``
    method nothing names fell to the public-method fallback, "maybe external".
    ``_public`` already knows ``private`` / ``#x``; ``_label`` must use it too."""
    files = {
        "package.json": PKG,
        "src/api.ts": (
            "export class Api {\n"
            "  private neverSent() { return 0; }\n"
            "  #alsoNever() { return 0; }\n"
            "  openToAll() { return 0; }\n"
            "}\n"
            "export const api = new Api();\n"
        ),
        "src/main.ts": "import { api } from './api';\nconsole.log(api);\n",
    }
    rows = _rows(tmp_path, files)
    assert rows["Api.neverSent"]["label"] == "dead", rows["Api.neverSent"]
    # guard: a public method stays "maybe external"
    assert rows["Api.openToAll"]["label"] == "maybe external"


def test_readme_prose_is_not_a_reference(env, tmp_path):
    """Guard against over-suppression: prose naming a function does not make it live."""
    files = {
        "app/__init__.py": "",
        "app/x.py": "def forgotten():\n    pass\n",
        "README.md": "Call `forgotten()` to reset.\n",
    }
    assert _rows(tmp_path, files)["forgotten"]["label"] == "dead"
