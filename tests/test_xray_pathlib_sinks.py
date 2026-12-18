"""pathlib writes are ``fs`` sinks, on a receiver known to be a ``Path``.

Found 2026-12-18 by bench check V5 on gingugu: ``bench/xray/heldout_sample.py``'s
main calls ``Path(args.sheet).write_text(...)`` and X-ray said it reaches nothing.
The catalogue named only module functions (``os.remove``, ``shutil.move``, builtin
``open``), and modern Python writes files through ``Path`` methods.

Rule, the same as the ORM sinks (never by method name alone): a call of one of
``WRITES`` (or ``open``, as the builtin ``open`` already counts) is an ``fs`` sink
named ``pathlib.Path.<method>`` when its receiver is known to be a ``Path``:

1. built inline: ``Path(x).write_text(...)`` (also ``pathlib.Path(x)``, ``PurePath``
   is not a Path that writes);
2. a variable or parameter annotated ``Path`` (``Path | None`` too) or assigned
   ``Path(...)``;
3. a ``/`` join whose left side is one of those: ``(out / name).write_text(...)``,
   ``p = out / name; p.unlink()``;
4. a method that returns a Path on one: ``p.with_suffix(".x").write_text(...)``,
   ``p.parent``, ``p.resolve()``.

An untyped ``x.write_text()``, or one on a repo class that happens to define
``write_text``, is no sink.
"""

from __future__ import annotations

import ast
import json

from gingugu.xray import symbols, symbols_walk
from gingugu.xray.resolve import ModuleIndex

WRITES = (
    "write_text write_bytes unlink rmdir rename replace touch chmod symlink_to hardlink_to"
).split()


def _sinks(files: dict[str, str]) -> set[tuple[str, str]]:
    raws = {rel: symbols_walk.walk(ast.parse(src)) for rel, src in files.items()}
    for raw in raws.values():
        assert symbols_walk.valid(json.loads(json.dumps(raw)))
    sym = symbols.link(raws, ModuleIndex(list(files)))
    return {(caller, name) for _, caller, name, _ in sym.sinks}


def test_an_inline_path_write_is_an_fs_sink():
    s = _sinks(
        {
            "tool.py": (
                "import pathlib\n"
                "from pathlib import Path\n"
                "def main(out):\n"
                "    Path(out).write_text('x')\n"
                "    pathlib.Path(out).unlink()\n"
            )
        }
    )
    assert ("main", "pathlib.Path.write_text") in s
    assert ("main", "pathlib.Path.unlink") in s


def test_typed_and_assigned_paths_and_open():
    s = _sinks(
        {
            "tool.py": (
                "from pathlib import Path\n"
                "def save(p: Path, data: bytes):\n    p.write_bytes(data)\n"
                "def maybe(p: Path | None):\n    p.touch()\n"
                "def local(name):\n"
                "    q = Path(name)\n"
                "    with q.open('w') as fh:\n        fh.write('x')\n"
            )
        }
    )
    assert ("save", "pathlib.Path.write_bytes") in s
    assert ("maybe", "pathlib.Path.touch") in s
    assert ("local", "pathlib.Path.open") in s


def test_a_join_and_a_path_returning_method_keep_the_type():
    s = _sinks(
        {
            "tool.py": (
                "from pathlib import Path\n"
                "def run(out: Path, name):\n"
                "    (out / name).write_text('x')\n"
                "    p = out / 'a' / name\n"
                "    p.rename(out / 'b')\n"
                "    out.with_suffix('.bak').replace(out)\n"
                "    out.parent.chmod(0o700)\n"
            )
        }
    )
    for m in ("write_text", "rename", "replace", "chmod"):
        assert ("run", f"pathlib.Path.{m}") in s, m


def test_an_untyped_or_repo_write_text_is_no_sink():
    s = _sinks(
        {
            "app/__init__.py": "",
            "app/doc.py": "class Doc:\n    def write_text(self, t):\n        self.t = t\n",
            "app/use.py": (
                "from app.doc import Doc\n"
                "def a(x):\n    x.write_text('y')\n"
                "def b():\n    Doc().write_text('y')\n"
                "def c(d: Doc):\n    d.unlink()\n"
            ),
        }
    )
    assert not {name for _, name in s if name.startswith("pathlib.")}
