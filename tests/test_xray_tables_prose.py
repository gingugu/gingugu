"""X7c, self-test T1-T3: comments are not SQL, a file's private table is used, and
fixture tables are counted, not listed.

Found on gingugu itself (bench/xray):

- T1: ``# CROSS JOIN pins the join order`` (a comment) made a table ``pins``. A
  Python comment (``tokenize`` COMMENT token) and a JS/TS/Go comment line (one
  whose first non-blank characters are ``//``, ``/*`` or ``*``) are blanked before
  the keywords run; line numbers do not move. SQL inside strings is still read.
  ``SCAN_VERSION`` goes up, so cached entries are re-scanned.
- T2: a table one file both creates and queries (a private cache) was "used
  nowhere here". Now: defined and never used anywhere -> "used nowhere here";
  used only in the file(s) defining it -> "used only where defined", counted in
  ``totals.used_only_where_defined``, ordered with the unflagged rows.
- T3: 28 fixture tables crowded the one-sided list. A "tests only" table leaves
  the no-files listing; ``totals.tests_only`` still counts it, and the text says so.
"""

from __future__ import annotations

import pytest

from gingugu.xray import table_scan, table_tool
from tests.test_xray_edit_hook import _repo


def _uses(rel: str, text: str):
    return table_scan.scan_text(rel, text)[2]


def test_a_python_comment_names_no_table():
    text = "x = 1  # CROSS JOIN pins the join order\n# SELECT * FROM ghosts\n"
    assert _uses("a.py", text) == []


def test_sql_in_a_string_is_still_read_beside_a_comment():
    text = 'conn.execute("SELECT * FROM memories")  # FROM pins\n'
    assert _uses("a.py", text) == [("memories", 1)]


def test_a_hash_inside_a_string_is_not_a_comment():
    text = (
        "q = \"SELECT * FROM t_hash WHERE x = '#'\"  \n"
        'q2 = "INSERT INTO after_hash VALUES (1)"\n'
    )
    assert {n for n, _ in _uses("a.py", text)} == {"t_hash", "after_hash"}


def test_js_and_go_comment_lines_name_no_table_and_lines_do_not_move():
    js = "// SELECT * FROM ghosts\n/* JOIN spooks */\n * FROM wraiths\nq('SELECT * FROM real_t')\n"
    assert _uses("a.ts", js) == [("real_t", 4)]
    go = '// UPDATE phantoms\ndb.Query("SELECT id FROM go_t")\n'
    assert _uses("a.go", go) == [("go_t", 2)]


def test_a_python_file_that_does_not_tokenize_is_still_scanned():
    text = 'q = """SELECT * FROM t_open\n'  # unterminated: no tokens, plain lines
    assert _uses("a.py", text) == [("t_open", 1)]


def test_scan_version_moved():
    assert table_scan.SCAN_VERSION >= 3


FILES = {
    "app/cache.py": (
        'SQL = "CREATE TABLE IF NOT EXISTS vec (k TEXT)"\n' 'GET = "SELECT k FROM vec"\n'
    ),
    "app/schema.py": 'DDL = "CREATE TABLE orphan (id INTEGER)"\n',
    "app/models.py": 'DDL = "CREATE TABLE users (id INTEGER)"\n',
    "app/queries.py": 'Q = "SELECT * FROM users"\n',
    "tests/test_db.py": 'S = "CREATE TABLE t_one (x)"\nQ = "SELECT * FROM t_one"\n',
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.delenv("MEMORY_XRAY_TABLES", raising=False)


def test_flags_split_private_from_unused_and_fixtures_are_counted(tmp_path, env):
    out = table_tool.answer(str(_repo(tmp_path, FILES)))
    flags = {t["name"]: t["flag"] for t in out["tables"]}
    assert flags["vec"] == "used only where defined"
    assert flags["orphan"] == "used nowhere here"
    assert flags["users"] is None
    assert "t_one" not in flags
    t = out["totals"]
    assert (t["used_nowhere"], t["used_only_where_defined"], t["tests_only"]) == (1, 1, 1)
    assert "1 test-fixture table" in out["text"]


def test_a_named_test_file_still_reports_its_tables(tmp_path, env):
    out = table_tool.answer(str(_repo(tmp_path, FILES)), "tests/test_db.py")
    assert [d["name"] for d in out["files"][0]["defines"]] == ["t_one"]


def test_a_form_feed_does_not_shift_the_blanked_comment():
    text = 'x = 1\n\x0c\n# FROM pins\nq = "SELECT * FROM real_t"\n'
    assert {n for n, _ in _uses("a.py", text)} == {"real_t"}
