"""Precision round 2 follow-up (main-thread spec from the per-unit blind check).

A function named only as an operand of a comparison is read, never run. paperless-ngx
``has_document_operation_permissions`` (src/documents/permissions.py:759-852) tests
``method == bulk_edit.delete`` and ``method in [bulk_edit.delete, bulk_edit.run_workflow,
...]`` (lines 801, 807, 836); every bulk-edit view calls it, and X-ray walked those
operands as value flow into ``bulk_edit.delete`` -> search index ``shutil.rmtree``
(_schema.py:345) and ``run_workflow`` -> ``Path.open`` (workflows/actions.py:267). Graded
wrong 4/4 (pre-existing at base; more entries reach it after round 2).

Rule: a name that is a direct operand of a comparison (``==``, ``!=``, ``in``, ``not in``,
``is``, ``is not``), or an element of a list/tuple/set display that is such an operand,
is not a value use. Guards: a list of functions that is iterated and called still
reaches them; a function passed as an argument still flows.
"""

from __future__ import annotations

from tests.test_xray_precision_escape_py import _reach

RMTREE = "shutil.rmtree"
RUN = "subprocess.run"

FILES = {
    "app/__init__.py": "",
    "app/bulk.py": (
        "import shutil\n"
        "import subprocess\n"
        "def delete(ids):\n"
        "    return shutil.rmtree('/idx')\n"
        "def rotate(ids):\n"
        "    return subprocess.run(['rotate'])\n"
    ),
    "app/perm.py": (
        "from app import bulk\n"
        "def allowed(method):\n"
        "    if method == bulk.delete:\n"
        "        return False\n"
        "    return method in [bulk.delete, bulk.rotate]\n"
        "def run_all(ids):\n"
        "    for fn in [bulk.delete, bulk.rotate]:\n"
        "        fn(ids)\n"
    ),
    "app/api.py": (
        "from flask import Flask\n"
        "from app import bulk\n"
        "from app.perm import allowed, run_all\n"
        "app = Flask(__name__)\n"
        "def apply(fn, ids):\n"
        "    return fn(ids)\n"
        "@app.post('/check')\n"
        "def check():\n"
        "    return allowed(bulk.rotate)\n"
        "@app.post('/all')\n"
        "def all_():\n"
        "    return run_all([1])\n"
        "@app.post('/apply')\n"
        "def apply_():\n"
        "    return apply(bulk.delete, [1])\n"
    ),
}


def _sinks(rows) -> set[str]:
    return {s for s, _ in rows}


def test_a_function_only_compared_against_is_not_reached():
    r = _reach(FILES)
    assert not {RMTREE, RUN} & _sinks(r["/check"]), r["/check"]


def test_guard_a_list_of_functions_that_is_called_still_reaches():
    r = _reach(FILES)
    assert {RMTREE, RUN} <= _sinks(r["/all"]), r["/all"]


def test_guard_a_function_passed_as_an_argument_still_flows():
    r = _reach(FILES)
    assert RMTREE in _sinks(r["/apply"]), r["/apply"]
