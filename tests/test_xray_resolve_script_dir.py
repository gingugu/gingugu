"""Self-test G1: a bare import from a file in a non-package directory finds its sibling.

Found on gingugu itself (bench/xray): ``ui/demo_brain.py`` does ``from demo_corpus
import ...`` and ``from demo_activity import ...``; Python puts the script's own
directory first on ``sys.path`` (and pytest's default ``prepend`` import mode does
the same for a test directory with no ``__init__.py``), so both resolve - but X-ray
left no edge and called both files unreachable.

Rule: for a Python file whose directory is not the repo root, not ``src/``, and
holds no ``__init__.py``, ``ModuleIndex.view`` puts that directory FIRST among the
roots. Inside a regular package nothing changes: Python 3 has no implicit relative
import, so ``import b`` in ``pkg/a.py`` is never ``pkg/b.py``. The symbol graph uses
the same view, so calls into the sibling resolve too.
"""

from __future__ import annotations

from gingugu.xray import extract
from tests.test_xray_edit_hook import _repo


def _graph(tmp_path, files):
    x = extract.extract(_repo(tmp_path, files))
    return {(e.src, e.dst) for e in x.edges}, x


def test_a_script_finds_its_sibling_modules(tmp_path):
    edges, _ = _graph(
        tmp_path,
        {
            "ui/demo.py": (
                "import sys\nfrom corpus import ROWS\n\n"
                "def main():\n    from activity import add\n    add(ROWS)\n\n"
                "if __name__ == '__main__':\n    main()\n"
            ),
            "ui/corpus.py": "ROWS = []\n",
            "ui/activity.py": "def add(rows):\n    return rows\n",
        },
    )
    assert ("ui/demo.py", "ui/corpus.py") in edges
    assert ("ui/demo.py", "ui/activity.py") in edges


def test_hook_scripts_in_a_dot_dir_find_their_shared_module(tmp_path):
    edges, _ = _graph(
        tmp_path,
        {
            ".claude/hooks/stop.py": "import common\ncommon.go()\n",
            ".claude/hooks/common.py": "def go():\n    pass\n",
        },
    )
    assert (".claude/hooks/stop.py", ".claude/hooks/common.py") in edges


def test_the_sibling_wins_over_a_same_named_root_module(tmp_path):
    edges, _ = _graph(
        tmp_path,
        {"tools/run.py": "import util\n", "tools/util.py": "", "util.py": ""},
    )
    assert ("tools/run.py", "tools/util.py") in edges
    assert ("tools/run.py", "util.py") not in edges


def test_inside_a_package_a_bare_import_is_not_a_sibling(tmp_path):
    edges, _ = _graph(
        tmp_path,
        {"pkg/__init__.py": "", "pkg/a.py": "import b\n", "pkg/b.py": ""},
    )
    assert ("pkg/a.py", "pkg/b.py") not in edges


def test_root_and_src_files_resolve_as_before(tmp_path):
    edges, _ = _graph(
        tmp_path,
        {
            "app.py": "import helper\nfrom lib import core\n",
            "helper.py": "",
            "src/lib/__init__.py": "",
            "src/lib/core.py": "",
        },
    )
    assert ("app.py", "helper.py") in edges and ("app.py", "src/lib/core.py") in edges


def test_calls_into_the_sibling_resolve(tmp_path):
    _, x = _graph(
        tmp_path,
        {
            "ui/demo.py": "from corpus import build\n\ndef main():\n    build()\n",
            "ui/corpus.py": "def build():\n    return 1\n",
        },
    )
    assert ("ui/demo.py", "main", "ui/corpus.py", "build") in set(x.symbols.edges)
