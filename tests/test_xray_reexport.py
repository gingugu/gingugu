"""Re-exports: a name a module imports and so re-exports resolves to its definition.

Found on gingugu (2026-12-18, memory 40cd3b69): ``board.py`` ends with
``from .board_inbox import count, inbox, unread_count`` so callers can write
``board.inbox(...)``; the linker looked ``inbox`` up only among ``board.py``'s own
definitions (``symbols_mro.Hierarchy.member`` for ``module.attr``,
``symbols._Linker._bound`` for ``from module import name``), found nothing, and
dropped the call - the board MCP resource reached no sink. Package ``__init__``
files re-export the same way everywhere.

Rule: when ``attr`` is not a definition of module ``M``, a from-import binding of
``attr`` in ``M`` (``from X import attr`` or ``from X import y as attr``) is
followed to where it is defined - through chains, at most ``MAX_REEXPORT`` (4)
modules deep, cycle-safe (a cycle resolves to nothing). A plain ``import X`` in
``M`` makes ``M.X`` the module ``X``. ``from X import *`` is not followed (the
names are not known without reading ``__all__``). A local definition always wins
over a re-export of the same name.
"""

from __future__ import annotations

import ast

from gingugu.xray import symbols, symbols_walk
from gingugu.xray.resolve import ModuleIndex


def _edges(files: dict[str, str]) -> set:
    raws = {rel: symbols_walk.walk(ast.parse(src)) for rel, src in files.items()}
    return set(symbols.link(raws, ModuleIndex(list(files))).edges)


BASE = {
    "pkg/__init__.py": "from .impl import work as do_work\nfrom .impl import helper\n",
    "pkg/impl.py": "def work():\n    pass\ndef helper():\n    pass\n",
    "pkg/board.py": "def own():\n    pass\nfrom .board_inbox import inbox  # noqa\n",
    "pkg/board_inbox.py": "def inbox():\n    pass\n",
}


def test_module_attribute_through_a_reexport():
    e = _edges({**BASE, "app.py": "from pkg import board\ndef f():\n    board.inbox()\n"})
    assert ("app.py", "f", "pkg/board_inbox.py", "inbox") in e


def test_from_import_through_a_package_init_with_an_alias():
    e = _edges(
        {
            **BASE,
            "app.py": "from pkg import do_work, helper\ndef f():\n    do_work()\n    helper()\n",
        }
    )
    assert ("app.py", "f", "pkg/impl.py", "work") in e
    assert ("app.py", "f", "pkg/impl.py", "helper") in e


def test_a_chain_of_two_reexports():
    files = {
        **BASE,
        "outer/__init__.py": "from pkg import helper\n",
        "app.py": "import outer\ndef f():\n    outer.helper()\n",
    }
    assert ("app.py", "f", "pkg/impl.py", "helper") in _edges(files)


def test_a_reexport_cycle_resolves_to_nothing_and_does_not_hang():
    files = {
        "a/__init__.py": "from b import x\n",
        "b/__init__.py": "from a import x\n",
        "app.py": "from a import x\ndef f():\n    x()\n",
    }
    assert not any(k[1] == "f" for k in _edges(files))


def test_a_local_definition_wins_over_a_reexport():
    files = {
        "pkg/__init__.py": "",
        "pkg/impl.py": "def run():\n    pass\n",
        "pkg/mod.py": "from .impl import run\ndef run():\n    pass\n",
        "app.py": "from pkg import mod\ndef f():\n    mod.run()\n",
    }
    e = _edges(files)
    assert ("app.py", "f", "pkg/mod.py", "run") in e
    assert ("app.py", "f", "pkg/impl.py", "run") not in e


def test_a_star_import_is_not_followed():
    files = {
        "pkg/__init__.py": "from .impl import *\n",
        "pkg/impl.py": "def work():\n    pass\n",
        "app.py": "import pkg\ndef f():\n    pkg.work()\n",
    }
    assert ("app.py", "f", "pkg/impl.py", "work") not in _edges(files)


def test_deeper_than_the_cap_is_not_followed():
    files = {f"m{i}/__init__.py": f"from m{i + 1} import x\n" for i in range(6)}
    files["m6/__init__.py"] = "def x():\n    pass\n"
    files["app.py"] = "from m0 import x\ndef f():\n    x()\n"
    assert ("app.py", "f", "m6/__init__.py", "x") not in _edges(files)
    files["app.py"] = "from m3 import x\ndef f():\n    x()\n"  # 3 hops: within the cap
    assert ("app.py", "f", "m6/__init__.py", "x") in _edges(files)
