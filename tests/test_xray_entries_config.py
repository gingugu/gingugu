"""Self-test G2: files a tool loads by convention are roots, not dead-file candidates.

Found on gingugu itself (bench/xray): ``hatch_build.py``, ``ui/vite.config.ts``,
``ui/postcss.config.js`` and ``ui/src/vite-env.d.ts`` were all "unreachable".
Nothing imports them; their tool loads them.

- Python: ``setup.py`` and ``noxfile.py`` at the repo root are entries; so is the
  file every ``[tool.hatch.build.hooks.custom]`` or
  ``[tool.hatch.build.targets.<target>.hooks.custom]`` table names by ``path``
  (default ``hatch_build.py``), when pyproject has such a table.
- TS/JS: any file named ``<name>.config.<js|cjs|mjs|ts|cts|mts>`` and any ``.d.ts``
  file is an entry.
- ``EXTRACTOR_VERSION`` goes up (11+): roots changed, old graphs are stale.
"""

from __future__ import annotations

from gingugu.xray import extract
from tests.test_xray_edit_hook import _repo

HATCH = """[project]
name = "demo"

[tool.hatch.build.targets.wheel.hooks.custom]
path = "build/hook.py"
"""


def _entries(tmp_path, files):
    x = extract.extract(_repo(tmp_path, files))
    return {f.path for f in x.files if f.is_entry}


def test_hatch_hook_named_by_a_target_table_is_an_entry(tmp_path):
    found = _entries(
        tmp_path, {"pyproject.toml": HATCH, "build/hook.py": "x = 1\n", "hatch_build.py": ""}
    )
    assert "build/hook.py" in found
    assert "hatch_build.py" not in found  # only the path the table names


def test_default_hatch_hook_path_and_setup_and_noxfile(tmp_path):
    py = '[project]\nname = "d"\n\n[tool.hatch.build.hooks.custom]\n'
    found = _entries(
        tmp_path,
        {
            "pyproject.toml": py,
            "hatch_build.py": "",
            "setup.py": "",
            "noxfile.py": "",
            "pkg/setup.py": "",
        },
    )
    assert {"hatch_build.py", "setup.py", "noxfile.py"} <= found
    assert "pkg/setup.py" not in found


def test_no_hatch_table_no_hatch_entry(tmp_path):
    found = _entries(tmp_path, {"pyproject.toml": '[project]\nname = "d"\n', "hatch_build.py": ""})
    assert "hatch_build.py" not in found


def test_tool_configs_and_declaration_files_are_entries(tmp_path):
    found = _entries(
        tmp_path,
        {
            "ui/vite.config.ts": "export default {}\n",
            "ui/postcss.config.js": "export default {}\n",
            "ui/eslint.config.mjs": "export default []\n",
            "ui/src/vite-env.d.ts": "/// <reference types='vite/client' />\n",
            "ui/src/util.ts": "export const x = 1\n",
            "ui/src/config.ts": "export const y = 2\n",
        },
    )
    assert {
        "ui/vite.config.ts",
        "ui/postcss.config.js",
        "ui/eslint.config.mjs",
        "ui/src/vite-env.d.ts",
    } <= found
    assert "ui/src/util.ts" not in found and "ui/src/config.ts" not in found


def test_extractor_version_moved():
    assert extract.EXTRACTOR_VERSION >= 11
