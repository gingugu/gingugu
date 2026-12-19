"""Precision round 2 (blind sample 2, 2026-12-18): what counts as a mention.

Wrong rows this pins (corpus sha in the row id's repo):

- gitea@c74f35064b ``ActionRunner.StatusLocaleName`` (models/actions/runner.go:145,
  "maybe external"): called from templates/shared/actions/runner_edit.tmpl:11 and
  runner_list.tmpl:65. ``TemplateContext.SiteManifestURL`` (services/context/
  context_template.go:104): ``{{ctx.SiteManifestURL}}`` in templates/base/head.tmpl:7.
  Go ``html/template`` files (``.tmpl``) are not in ``unused_refs._TEMPLATE_EXT``.
- langflow@28adacade9 ``FileSystemToolComponent._user_binding_error`` (src/lfx/src/
  lfx/components/files_and_knowledge/filesystem.py:512, "tests only"): its only
  other mention is a test module's docstring (test_filesystem_l2_binding_atomicity.py:3).
  Nothing calls it: dead. ``unused_refs.count`` counts every word, prose included.
- langflow ``set_multiple_field_display`` (src/lfx/src/lfx/utils/component_utils.py:63,
  "tests only"): the backend copy (src/backend/base/langflow/utils/component_utils.py:73)
  is the one the tests import; the lfx copy has no caller at all: dead. A text hit
  on a name defined in more than one file cannot say which copy it names.
- langflow ``credential_json`` (docs/versioned_docs/version-1.13.0/Lfx/samples/
  connections/env_resolver_host.py:49, "tests only"): a Docusaurus frozen snapshot
  of docs/docs/..., which the tests load by file path. A ``versioned_docs/version-*``
  copy is a docs snapshot, not code anyone wires: not listed, and not an owner.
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


def _by_symbol(rows: dict[str, dict]) -> dict[str, dict]:
    return {k.split("::", 1)[1]: v for k, v in rows.items()}


GO_TMPL = {
    "go.mod": "module example.com/app\n\ngo 1.22\n",
    "models/runner.go": (
        "package models\n\n"
        "type Runner struct{ Online bool }\n\n"
        "func (r *Runner) StatusLocaleName(lang string) string { return lang }\n\n"
        'func (r *Runner) NeverNamed() string { return "" }\n'
    ),
    "templates/runner_edit.tmpl": (
        '<span class="label">{{.Runner.StatusLocaleName ctx.Locale}}</span>\n'
    ),
}


def test_a_go_template_mention_is_a_reference(env, tmp_path):
    rows = _by_symbol(_rows(tmp_path, GO_TMPL))
    assert "Runner.StatusLocaleName" not in rows, rows.get("Runner.StatusLocaleName")
    # guard: an exported method no template or code names is still listed
    assert rows["Runner.NeverNamed"]["label"] == "maybe external"


DOCSTRING = {
    "pkg/__init__.py": "",
    "pkg/fs.py": (
        "class Tool:\n"
        "    def run(self):\n"
        "        return 1\n\n"
        "    def _binding_error(self, uid):\n"
        "        return uid\n\n"
        "    def _patched(self):\n"
        "        return 2\n\n"
        "    def _called_in_test(self):\n"
        "        return 3\n"
    ),
    "tests/__init__.py": "",
    "tests/test_fs.py": (
        '"""The binding check (`_binding_error`) reads the pinned id."""\n'
        "from unittest import mock\n"
        "from pkg.fs import Tool\n\n"
        "def test_run():\n"
        "    # _binding_error is exercised through run()\n"
        "    assert Tool().run() == 1\n\n"
        "def test_patch():\n"
        '    with mock.patch("pkg.fs.Tool._patched"):\n'
        "        pass\n\n"
        "def test_call():\n"
        "    assert Tool()._called_in_test() == 3\n"
    ),
}


def test_a_docstring_or_comment_in_a_test_is_not_test_use(env, tmp_path):
    rows = _by_symbol(_rows(tmp_path, DOCSTRING))
    assert rows["Tool._binding_error"]["label"] == "dead", rows["Tool._binding_error"]
    assert rows["Tool._binding_error"]["text_refs"]["tests"] == 0


def test_a_string_target_or_a_call_in_a_test_is_still_test_use(env, tmp_path):
    """Guard: ``mock.patch("...Tool._patched")`` names it from a test on purpose."""
    rows = _by_symbol(_rows(tmp_path, DOCSTRING))
    assert rows["Tool._patched"]["label"] == "tests only"
    assert rows["Tool._called_in_test"]["label"] == "tests only"


COPIES = {
    "backend/__init__.py": "",
    "backend/utils.py": "def set_display(cfg):\n    return cfg\n",
    "lfx/__init__.py": "",
    "lfx/utils.py": "def set_display(cfg):\n    return cfg\n",
    "tests/__init__.py": "",
    "tests/test_utils.py": (
        "from backend.utils import set_display\n\n"
        "def test_it():\n"
        "    assert set_display({}) == {}\n"
    ),
}


def test_a_duplicate_copy_no_test_calls_is_dead(env, tmp_path):
    rows = _rows(tmp_path, COPIES)
    assert rows["lfx/utils.py::set_display"]["label"] == "dead", rows
    # guard: the copy the tests import and call stays tests only (its caller is an edge)
    assert rows["backend/utils.py::set_display"]["label"] == "tests only"


VERSIONED = {
    "docs/docs/samples/host.py": "def credential_json(token):\n    return token\n",
    "docs/versioned_docs/version-1.13.0/samples/host.py": (
        "def credential_json(token):\n    return token\n"
    ),
    "docs/versioned_docs/version-1.14.0/samples/host.py": (
        "def credential_json(token):\n    return token\n"
    ),
    "tests/__init__.py": "",
    "tests/test_samples.py": (
        "import importlib.util\n\n"
        "def _load():\n"
        '    spec = importlib.util.spec_from_file_location("h", "docs/docs/samples/host.py")\n'
        "    mod = importlib.util.module_from_spec(spec)\n"
        "    spec.loader.exec_module(mod)\n"
        "    return mod\n\n"
        "def test_it():\n"
        '    assert _load().credential_json("t") == "t"\n'
    ),
}


def test_a_versioned_docs_snapshot_is_not_listed(env, tmp_path):
    rows = _rows(tmp_path, VERSIONED)
    assert not [k for k in rows if "versioned_docs/" in k], sorted(rows)
    # guard: the live sample the tests load by path stays tests only
    assert rows["docs/docs/samples/host.py::credential_json"]["label"] == "tests only"
