"""SQL held in a module constant: its tables are sinks of the code that runs it.

Found on gingugu (bench/xray V1/V5 after unit 4, 2026-12-18): ``tripwire.py`` keeps
``_LOAD_SQL = \"\"\"SELECT ... FROM tripwires t JOIN memories m ...\"\"\"`` at module
level and runs ``conn.execute(_LOAD_SQL.format(placeholders=marks), ...)`` inside
``load_tripwires`` (tripwire.py:119); ``scar_query.py:78`` does the same with
``_SQL.format(types=",".join("?" * n), chars=_CONTENT_CHARS)``. The X7c table map
ties a table use to the definition enclosing its LINE, which for a module constant
is ``<module>`` - so ``/hook/tripwires`` and ``/hook/scars`` reached no db sink.

Rules (Python):

- A table use inside a module-level string constant ``C`` (an assignment of a string
  literal, or of ``+``/implicit concatenations of them) is a db sink of every
  definition that names ``C`` - as a value, or as the receiver of ``.format``,
  ``%``, ``+`` - in that module or in a module importing ``C`` by name
  (``from m import C``) or reading ``m.C``. Named nowhere: it stays at ``<module>``.
- ``C.format(...)``, ``C % (...)`` and ``C + x`` are built queries, judged like a
  literal's: an argument that is a literal, an int, ``len(...)``, a module constant,
  a placeholder run (``"?" * n``, ``",".join("?" * n)``, ``", ".join(["?"] * n)``), or
  a local every assignment of which is one of those, is known safe; any other part
  (a parameter, an attribute, a call) makes the call site ``sql.built``. Today a
  constant receiver is not judged at all (``surface_walk_py.built_parts`` only reads
  ``"...".format``), so a parameter there is silently missed.
- A constant with no SQL in it is not a sink, however it is formatted.
"""

from __future__ import annotations

import pytest

from gingugu.xray import surface_tool
from tests.test_xray_edit_hook import _repo

SQL_MOD = (
    '_LOAD_SQL = """\n'
    "SELECT t.id FROM tripwires t JOIN memories m ON m.id = t.memory_id\n"
    " WHERE m.namespace_id IN ({placeholders})\n"
    '"""\n'
    "_LIMIT = 50\n"
    '_PICK = "SELECT id FROM memories WHERE type IN ({types}) LIMIT {n}"\n'
    '_MSG = "hello {name}, welcome to {place}"\n'
    '_ORPHAN = "DELETE FROM sessions"\n'
)
FILES = {
    "app/__init__.py": "",
    "app/sqlconst.py": SQL_MOD,
    "app/store.py": (
        "from fastapi import FastAPI\n"  # 1
        "from app.sqlconst import _LOAD_SQL, _LIMIT, _PICK, _MSG\n"  # 2
        "from app import sqlconst\n"  # 3
        "app = FastAPI()\n"  # 4
        "@app.get('/load')\n"  # 5
        "def load(conn, ns: list):\n"  # 6
        "    marks = ','.join('?' * len(ns))\n"  # 7
        "    return conn.execute(_LOAD_SQL.format(placeholders=marks), ns)\n"  # 8
        "@app.get('/pick')\n"  # 9
        "def pick(conn, types: list):\n"  # 10
        "    sql = _PICK.format(types=', '.join(['?'] * len(types)), n=_LIMIT)\n"  # 11
        "    return conn.execute(sql, types)\n"  # 12
        "@app.get('/bad')\n"  # 13
        "def bad(conn, col):\n"  # 14
        "    return conn.execute(sqlconst._PICK.format(types=col, n=1))\n"  # 15
        "@app.get('/hello')\n"  # 16
        "def hello(name):\n"  # 17
        "    return _MSG.format(name=name, place='x')\n"  # 18
    ),
}


@pytest.fixture
def out(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.delenv("MEMORY_XRAY_TABLES", raising=False)
    return surface_tool.answer(str(_repo(tmp_path, FILES)), None, 200)


def _reach(out) -> dict[str, set[str]]:
    return {e["route"]: {r["sink"] for r in e["reach"]} for e in out["entries"]}


def test_a_constants_tables_are_sinks_of_the_code_that_runs_it(out):
    r = _reach(out)
    assert {"db:tripwires", "db:memories"} <= r["/load"]
    assert "db:memories" in r["/pick"]


def test_placeholder_runs_ints_and_constants_are_known_safe(out):
    r = _reach(out)
    assert "sql.built" not in r["/load"]
    assert "sql.built" not in r["/pick"]


def test_a_parameter_formatted_into_a_constant_is_built_sql(out):
    r = _reach(out)
    assert "sql.built" in r["/bad"]  # through m.C, from a parameter
    assert "db:memories" in r["/bad"]


def test_a_constant_without_sql_is_no_sink(out):
    assert _reach(out)["/hello"] == set()


def test_a_constant_nobody_names_stays_at_module_level(out):
    reached = {s for sinks in _reach(out).values() for s in sinks}
    assert "db:sessions" not in reached
    left = {(u["sink"], u["symbol"]) for u in out["unreached"]}
    assert ("db:sessions", "<module>") in left
