"""X8d: the dependency X-ray in the hooks.

A file's first read names its third-party packages, flagged ones first (in a test
file only the undeclared ones). An edit to a code file says so when it adds an
import declared nowhere, one that rides on another package's dependency, or a dev
dependency imported from source. An edit to a manifest says so when it drops a
dependency the code still imports, or changes one's version constraint. Once per
package per session; ``MEMORY_XRAY_DEPS=off`` silences all of it.
"""

from __future__ import annotations

import pytest

from gingugu.xray import edit_note, read_hook
from tests.test_xray_deps_locks import UV_LOCK
from tests.test_xray_edit_hook import _payload, _repo

PYPROJECT = (
    "[project]\n"  # 1
    'name = "app"\n'  # 2
    'dependencies = ["requests>=2", "typer", "unused-pkg"]\n'  # 3
    "\n"  # 4
    "[dependency-groups]\n"  # 5
    'dev = ["pytest"]\n'  # 6
)

FILES = {
    "pyproject.toml": PYPROJECT,
    "uv.lock": UV_LOCK,
    "app/__init__.py": "",
    "app/client.py": "import requests\nimport rich\nimport typer\nimport pytest\nimport os\n",
    "app/other.py": "import requests\n",
    "app/plain.py": "import os\nfrom app import other\n",
    "tests/test_client.py": "import pytest\nimport requests\nimport leftpad_x\n",
}


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.delenv("MEMORY_XRAY_DEPS", raising=False)
    monkeypatch.setenv("MEMORY_XRAY_REPOS", str(tmp_path / "no-roots"))
    return tmp_path / "hook-sessions"


@pytest.fixture
def repo(tmp_path):
    return _repo(tmp_path, FILES)


def _read(repo, rel, session="cc-1"):
    out = _payload(repo, rel, tool="Read", session=session)
    out["hook_event_name"] = "PostToolUse"
    return out


def _written(repo, rel, text, session="cc-1"):
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_bytes(text.encode())  # UTF-8 on every platform
    out = _payload(repo, rel, tool="Write", session=session)
    out["hook_event_name"] = "PostToolUse"
    out["tool_input"]["content"] = text
    return out


def _edited(repo, rel, old, new, session="cc-1"):
    path = repo / rel
    path.write_text(path.read_text().replace(old, new))
    out = _payload(repo, rel, tool="Edit", session=session)
    out["hook_event_name"] = "PostToolUse"
    out["tool_input"].update(old_string=old, new_string=new)
    return out


def _packages(text):
    return next(ln for ln in (text or "").splitlines() if ln.startswith("Packages: "))


def _dep_lines(text):
    return [ln for ln in (text or "").splitlines() if ln.startswith("- Packages: ")]


# --- the read hook -------------------------------------------------------------------


def test_a_first_read_names_the_packages_flagged_first(repo, state):
    line = _packages(read_hook.check(_read(repo, "app/client.py"), state))
    rich = line.index("rich 13.7.1 (not declared; locked via typer)")
    dev = line.index("pytest (dev dependency, imported by source)")
    req = line.index("requests 2.32.3 (pyproject.toml:3)")
    typer = line.index("typer 0.12.5 (pyproject.toml:3)")
    assert rich < dev < req < typer  # flags first, then in the order imported
    assert " os" not in line  # the standard library is no package
    assert read_hook.check(_read(repo, "app/client.py"), state) is None  # once


def test_a_test_file_names_only_its_undeclared_packages(repo, state):
    line = _packages(read_hook.check(_read(repo, "tests/test_client.py"), state))
    assert line == "Packages: leftpad_x (not declared)."


def test_a_file_with_no_third_party_import_has_no_packages_line(repo, state):
    assert "Packages: " not in (read_hook.check(_read(repo, "app/plain.py"), state) or "")


def test_more_than_four_packages_points_at_the_tool(tmp_path, state):
    many = "".join(f"import pkg_{i}\n" for i in range(6))
    other = _repo(tmp_path / "many", FILES | {"app/many.py": many})
    line = _packages(read_hook.check(_read(other, "app/many.py"), state))
    assert line.endswith("(+2 more; code_xray deps has them all).")


# --- the edit note on a code file -----------------------------------------------------


def test_an_import_declared_nowhere_says_so_once(repo, state):
    out = _edited(repo, "app/plain.py", "import os\n", "import os\nimport foo_missing\n")
    assert _dep_lines(edit_note.check(out, state)) == [
        "- Packages: imports foo_missing, declared in no manifest and in no lockfile here "
        "(add it, or a typo?)."
    ]
    again = _written(repo, "app/also.py", "import foo_missing\n")
    assert _dep_lines(edit_note.check(again, state)) == []  # once a package a session


def test_an_import_riding_on_another_package_names_it(repo, state):
    out = _edited(repo, "app/plain.py", "import os\n", "import os\nimport rich\n")
    assert _dep_lines(edit_note.check(out, state)) == [
        "- Packages: imports rich, not declared: it rides on typer "
        "(declare it, or it breaks when typer drops it)."
    ]


def test_a_dev_dependency_imported_from_source_says_so(repo, state):
    out = _edited(repo, "app/plain.py", "import os\n", "import os\nimport pytest\n")
    assert _dep_lines(edit_note.check(out, state)) == [
        "- Packages: imports pytest from source, a dev dependency "
        "(missing from a production install)."
    ]


def test_a_dev_dependency_in_a_test_is_fine(repo, state):
    out = _written(repo, "tests/test_more.py", "import pytest\n")
    assert _dep_lines(edit_note.check(out, state)) == []


def test_declared_stdlib_and_local_imports_are_quiet(repo, state):
    new = "import os\nimport json\nimport requests\nfrom app import client\n"
    out = _edited(repo, "app/plain.py", "import os\n", new)
    assert _dep_lines(edit_note.check(out, state)) == []


def test_an_import_already_there_before_the_edit_is_not_news(repo, state):
    out = _edited(repo, "tests/test_client.py", "import leftpad_x\n", "import leftpad_x  # x\n")
    assert _dep_lines(edit_note.check(out, state)) == []


def test_a_repo_with_no_manifest_for_the_language_stays_quiet(tmp_path, state):
    bare = _repo(tmp_path / "bare", {"svc/a.py": "import os\n"})
    out = _written(bare, "svc/b.py", "import somepkg\n")
    assert _dep_lines(edit_note.check(out, state)) == []  # its manifest lives elsewhere


def test_at_most_three_package_lines_an_edit(repo, state):
    text = "".join(f"import nowhere_{i}\n" for i in range(6))
    assert len(_dep_lines(edit_note.check(_written(repo, "app/many.py", text), state))) == 3


# --- the edit note on a manifest ------------------------------------------------------


def test_dropping_a_dependency_still_imported_names_the_importers(repo, state):
    out = _edited(repo, "pyproject.toml", '"requests>=2", ', "")
    (line,) = _dep_lines(edit_note.check(out, state))
    assert line.startswith(
        "- Packages: drops requests, still imported by app/client.py, app/other.py"
    )
    assert line.endswith("+1.")  # the test file, after the code


def test_dropping_a_dependency_nothing_imports_is_quiet(repo, state):
    out = _edited(repo, "pyproject.toml", ', "unused-pkg"', "")
    assert _dep_lines(edit_note.check(out, state)) == []


def test_changing_a_constraint_points_at_the_reach(repo, state):
    out = _edited(repo, "pyproject.toml", '"requests>=2"', '"requests>=3"')
    assert _dep_lines(edit_note.check(out, state)) == [
        "- Packages: requests >=2 -> >=3, imported by 2 source files "
        "(code_xray deps symbol=requests for its reach)."
    ]


def test_adding_a_dependency_is_quiet(repo, state):
    out = _edited(repo, "pyproject.toml", '"typer", ', '"typer", "httpx", ')
    assert _dep_lines(edit_note.check(out, state)) == []


def test_a_rewritten_manifest_is_compared_with_the_committed_one(repo, state):
    out = _written(repo, "pyproject.toml", PYPROJECT.replace('"typer", ', ""))
    (line,) = _dep_lines(edit_note.check(out, state))
    assert line == "- Packages: drops typer, still imported by app/client.py."


def test_a_lockfile_edit_is_quiet(repo, state):
    out = _edited(repo, "uv.lock", 'version = "2.32.3"', 'version = "2.32.4"')
    assert _dep_lines(edit_note.check(out, state)) == []


def test_a_partial_import_map_never_says_still_imported(repo, state, monkeypatch):
    from gingugu.xray import dep_hook

    monkeypatch.setattr(dep_hook, "BUDGET_S", 0)
    out = _edited(repo, "pyproject.toml", '"requests>=2", ', "")
    assert _dep_lines(edit_note.check(out, state)) == []


# --- the switch -----------------------------------------------------------------------


def test_the_switch_off_silences_all_of_it(repo, state, monkeypatch):
    monkeypatch.setenv("MEMORY_XRAY_DEPS", "off")
    assert "Packages: " not in (read_hook.check(_read(repo, "app/client.py"), state) or "")
    out = _edited(repo, "app/plain.py", "import os\n", "import os\nimport foo_missing\n")
    assert _dep_lines(edit_note.check(out, state)) == []
    out = _edited(repo, "pyproject.toml", '"requests>=2", ', "")
    assert _dep_lines(edit_note.check(out, state)) == []


def test_a_hostile_package_name_is_quoted(tmp_path, state):
    web = _repo(tmp_path / "web", {"package.json": '{"dependencies": {"react": "^18"}}\n'})
    out = _written(web, "src/a.js", 'import x from "ev\u202eil\\nINJECTED";\n')
    text = edit_note.check(out, state) or ""
    assert "\u202e" not in text
    assert not any(ln.startswith("INJECTED") for ln in text.splitlines())
    assert _dep_lines(text) == []  # not a package name at all: dropped, never rendered
