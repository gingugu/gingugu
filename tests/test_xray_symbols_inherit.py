"""Self-test C1/S1: calls through base classes and typed fields resolve.

Found on gingugu itself (bench/xray):

- C1: ``MemoryStore(DerivedTables, ...)`` calls ``self._prune_orphan_tags()``, defined
  on ``DerivedTables`` in another file; the edge was missing, so the method looked
  uncalled. The walk now records each class's bases (``bases``:
  ``[class_qual, form, x, y]``, form "n"/"a" as type records); ``self.m()``/``cls.m()``
  and ``x.m()`` on a typed ``x`` look ``m`` up the MRO: the class, then its bases
  depth-first, left to right, across files, cycle-safe and at most 16 classes deep.
  An override in the class itself wins.
- S1: every MCP tool body calls ``ctx.store.delete(...)`` with ``ctx: ServerContext``
  and ``ServerContext`` a dataclass whose field ``store: MemoryStore`` is annotated;
  calls on an attribute of an attribute were only counted as "other", so
  ``memory_forget`` reached no sink. Two new call forms: "f" is ``x.f.m()`` on a bare
  name ``x`` (record ``[scope, "f", x, "f.m", line]``) and "t" is ``self.f.m()``/
  ``cls.f.m()`` in a method (``[scope, "t", class, "f.m", line]``). A field's class
  comes from a class-body annotation (``f: T``, ``f: T = ...``) or, in a method,
  ``self.f = T(...)`` / ``self.f: T = ...`` - looked up along the MRO too.
  An untyped field stays unresolved: never guessed.
- ``EXTRACTOR_VERSION`` goes up: the walk's shape changed, cached parses are stale.
"""

from __future__ import annotations

import ast
import json

from gingugu.xray import extract, surface_tool, symbols, symbols_walk
from gingugu.xray.resolve import ModuleIndex
from tests.test_xray_edit_hook import _repo


def _link(files: dict[str, str]):
    raws = {rel: symbols_walk.walk(ast.parse(src)) for rel, src in files.items()}
    for raw in raws.values():
        assert symbols_walk.valid(json.loads(json.dumps(raw)))
    return set(symbols.link(raws, ModuleIndex(list(files))).edges)


BASE = {
    "pkg/__init__.py": "",
    "pkg/derived.py": (
        "class Derived:\n"
        "    def _prune(self):\n        pass\n"
        "    def shared(self):\n        pass\n"
    ),
}


def test_self_call_into_a_base_class_in_another_file():
    e = _link(
        {
            **BASE,
            "pkg/store.py": (
                "from .derived import Derived\n"
                "class Store(Derived):\n"
                "    def save(self):\n        self._prune()\n"
            ),
        }
    )
    assert ("pkg/store.py", "Store.save", "pkg/derived.py", "Derived._prune") in e


def test_an_override_wins_and_grandparents_and_attribute_bases_resolve():
    e = _link(
        {
            **BASE,
            "pkg/mid.py": "from pkg import derived\nclass Mid(derived.Derived):\n    pass\n",
            "pkg/leaf.py": (
                "from .mid import Mid\n"
                "class Leaf(Mid):\n"
                "    def shared(self):\n        pass\n"
                "    def go(self):\n        self.shared()\n        self._prune()\n"
            ),
        }
    )
    assert ("pkg/leaf.py", "Leaf.go", "pkg/leaf.py", "Leaf.shared") in e
    assert ("pkg/leaf.py", "Leaf.go", "pkg/derived.py", "Derived.shared") not in e
    assert ("pkg/leaf.py", "Leaf.go", "pkg/derived.py", "Derived._prune") in e


def test_a_typed_variable_reaches_an_inherited_method():
    e = _link(
        {
            **BASE,
            "pkg/store.py": "from .derived import Derived\nclass Store(Derived):\n    pass\n",
            "app.py": "from pkg.store import Store\n\ndef run(s: Store):\n    s.shared()\n",
        }
    )
    assert ("app.py", "run", "pkg/derived.py", "Derived.shared") in e


def test_a_base_cycle_does_not_hang():
    e = _link(
        {"a.py": "class A(B):\n    def go(self):\n        self.nope()\nclass B(A):\n    pass\n"}
    )
    assert e == set()


CTX = {
    "pkg/__init__.py": "",
    "pkg/store.py": (
        "import os\n"
        "class Base:\n    def get(self):\n        pass\n"
        "class Store(Base):\n    def delete(self, p):\n        os.remove(p)\n"
    ),
    "pkg/ctx.py": (
        "from dataclasses import dataclass\n"
        "from .store import Store\n"
        "@dataclass\nclass Ctx:\n    store: Store\n    name: str = ''\n"
    ),
}


def test_a_typed_field_of_a_typed_parameter_resolves_through_a_nested_function():
    e = _link(
        {
            **CTX,
            "pkg/tools.py": (
                "from .ctx import Ctx\n"
                "def register(mcp, ctx: Ctx):\n"
                "    def forget(p):\n        ctx.store.delete(p)\n        ctx.store.get()\n"
                "    return forget\n"
            ),
        }
    )
    assert ("pkg/tools.py", "register.forget", "pkg/store.py", "Store.delete") in e
    assert ("pkg/tools.py", "register.forget", "pkg/store.py", "Base.get") in e


def test_self_fields_set_in_init_and_inherited_fields_resolve():
    e = _link(
        {
            **CTX,
            "pkg/svc.py": (
                "from .store import Store\n"
                "class Svc:\n"
                "    def __init__(self):\n        self.db = Store()\n"
                "    def go(self, p):\n        self.db.delete(p)\n"
                "class Sub(Svc):\n"
                "    def again(self, p):\n        self.db.delete(p)\n"
            ),
        }
    )
    assert ("pkg/svc.py", "Svc.go", "pkg/store.py", "Store.delete") in e
    assert ("pkg/svc.py", "Sub.again", "pkg/store.py", "Store.delete") in e


def test_an_untyped_field_is_never_guessed():
    e = _link(
        {
            **CTX,
            "pkg/loose.py": (
                "class Loose:\n"
                "    def __init__(self, s):\n        self.s = s\n"
                "    def go(self):\n        self.s.delete(1)\n"
            ),
        }
    )
    assert not any(k[0] == "pkg/loose.py" and k[2] == "pkg/store.py" for k in e)


def test_an_mcp_tool_calling_through_ctx_reaches_its_sink(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    files = {
        **CTX,
        "pkg/tools.py": (
            "from .ctx import Ctx\n"
            "def register(mcp, ctx: Ctx):\n"
            "    @mcp.tool()\n"
            "    def memory_forget(p: str) -> dict:\n"
            "        ctx.store.delete(p)\n"
            "        return {}\n"
        ),
    }
    out = surface_tool.answer(str(_repo(tmp_path, files)), None, 50)
    tool = next(e for e in out["entries"] if e["name"] == "memory_forget")
    assert any(r["sink"] == "os.remove" for r in tool["reach"])


def test_extractor_version_moved_for_the_walk():
    assert extract.EXTRACTOR_VERSION >= 12
