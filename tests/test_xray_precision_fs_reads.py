"""Precision round (2026-12-18): file reads are ``fs`` sinks in mode ``read``, and
``Path.mkdir`` is an ``fs`` sink.

Wrong rows this pins:

- langflow ``list_all_tags`` (row 28a3a36bd028, "reaches no catalogued sink"): it
  reaches ``get_all_tags``, which reads template files (``read_text`` then
  ``orjson.loads``). A db read is a sink with mode ``read``; a file read is the same
  kind of fact and is catalogued the same way (decided 2026-12-18).
- langflow ``init_command`` (row b6c6473c70b4): ``init_extension`` calls
  ``mkdir`` and ``write_text``; ``mkdir`` was missing from ``PATH_ACTS``.

Rules (same typing as test_xray_pathlib_sinks - never by method name alone):

1. ``read_text`` / ``read_bytes`` on a receiver known to be a ``Path`` is the sink
   ``pathlib.Path.<m>``, category ``fs``, mode ``read``.
2. ``mkdir`` on a known ``Path`` is the sink ``pathlib.Path.mkdir``, category ``fs``,
   and is not a read.
3. A write stays a non-read: ``pathlib.Path.write_text``'s mode is never ``read``.
4. Guards: an untyped ``x.read_text()`` or a repo class's own ``read_text`` is no sink.
"""

from __future__ import annotations

import ast
import json

from gingugu.xray import surface_catalog, symbols, symbols_walk
from gingugu.xray.resolve import ModuleIndex


def _sinks(files: dict[str, str]) -> set[tuple[str, str]]:
    raws = {rel: symbols_walk.walk(ast.parse(src)) for rel, src in files.items()}
    for raw in raws.values():
        assert symbols_walk.valid(json.loads(json.dumps(raw)))
    sym = symbols.link(raws, ModuleIndex(list(files)))
    return {(caller, name) for _, caller, name, _ in sym.sinks}


def test_a_path_read_is_an_fs_read_sink():
    s = _sinks(
        {
            "tags.py": (
                "from pathlib import Path\n"
                "import orjson\n"
                "def get_all_tags(root: Path):\n"
                "    out = []\n"
                "    for f in root.glob('*.json'):\n"
                "        out.append(orjson.loads(f.read_text()))\n"
                "    return out\n"
                "def raw(name):\n"
                "    return Path(name).read_bytes()\n"
            )
        }
    )
    assert ("raw", "pathlib.Path.read_bytes") in s, s
    for name in ("pathlib.Path.read_text", "pathlib.Path.read_bytes"):
        assert surface_catalog.sink("python", name) == "fs", name
        assert surface_catalog.mode(name) == "read", name


def test_a_typed_param_read_is_a_sink():
    s = _sinks(
        {
            "tags.py": (
                "from pathlib import Path\n" "def load(p: Path):\n" "    return p.read_text()\n"
            )
        }
    )
    assert ("load", "pathlib.Path.read_text") in s, s


def test_path_mkdir_is_an_fs_sink_and_not_a_read():
    s = _sinks(
        {
            "init.py": (
                "from pathlib import Path\n"
                "def init_extension(target: Path):\n"
                "    (target / 'src').mkdir(parents=True, exist_ok=True)\n"
                "    (target / 'src' / 'a.py').write_text('x')\n"
            )
        }
    )
    assert ("init_extension", "pathlib.Path.mkdir") in s, s
    assert surface_catalog.sink("python", "pathlib.Path.mkdir") == "fs"
    assert surface_catalog.mode("pathlib.Path.mkdir") != "read"
    # guard: a write is never a read
    assert ("init_extension", "pathlib.Path.write_text") in s
    assert surface_catalog.mode("pathlib.Path.write_text") != "read"


def test_an_untyped_or_repo_read_text_is_no_sink():
    s = _sinks(
        {
            "app/__init__.py": "",
            "app/doc.py": "class Doc:\n    def read_text(self):\n        return ''\n",
            "app/use.py": (
                "from app.doc import Doc\n"
                "def a(x):\n    return x.read_text()\n"
                "def b():\n    return Doc().read_text()\n"
            ),
        }
    )
    assert not {name for _, name in s if name.startswith("pathlib.")}, s
