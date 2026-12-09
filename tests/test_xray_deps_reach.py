"""X8c: compromise reach - ``code_xray deps`` with ``symbol=<package>``.

"Package P is compromised: what can it reach here?" Answered on the graph, file
by file, because the symbol graph records no call INTO a package:

- carriers: P itself when the code imports or declares it, plus every declared
  package whose lockfile closure pulls P in, with its depth;
- importers: the files importing P or any carrier, tests kept apart;
- exposed: the entry points whose call-graph reach touches an importer file,
  nearest first, with the shortest path;
- in hand: the sinks, env-var reads and table uses inside the importer files.

Without ``symbol`` every package row gains ``exposed_entries``. Import-time code
runs with the whole process's power, so all of this is graph position, never a
bound on what P can do - the caveat says so.
"""

from __future__ import annotations

import pytest

from gingugu.xray import dep_tool
from tests.test_xray_deps_locks import UV_LOCK
from tests.test_xray_edit_hook import _repo

CLIENT = (
    "import os\n"  # 1
    "import subprocess\n"  # 2
    "import requests\n"  # 3
    "\n"  # 4
    'TOKEN = os.environ["API_TOKEN"]\n'  # 5
    "\n"  # 6
    "def fetch(url):\n"  # 7
    '    subprocess.run(["true"])\n'  # 8
    '    return requests.get(url, headers={"t": TOKEN})\n'  # 9
    "\n"  # 10
    "def save(db):\n"  # 11
    '    db.execute("INSERT INTO users VALUES (1)")\n'  # 12
    "\n"  # 13
    "@app.get('/health')\n"  # 14
    "def health():\n"  # 15
    '    return "ok"\n'  # 16
)

FILES = {
    "pyproject.toml": ('[project]\nname = "app"\ndependencies = ["requests>=2", "typer"]\n'),
    "uv.lock": UV_LOCK,
    "app/__init__.py": "",
    "app/client.py": CLIENT,
    "app/server.py": (
        "from app.client import fetch\n"  # 1
        "from app.store import Store\n"  # 2
        "\n"  # 3
        "@app.get('/pull')\n"  # 4
        "def pull(url):\n"  # 5
        "    return fetch(url)\n"  # 6
        "\n"  # 7
        "@app.get('/items')\n"  # 8
        "def items(db):\n"  # 9
        "    return Store(db).all()\n"  # 10
    ),
    "app/store.py": (
        "class Store:\n"
        "    def __init__(self, db):\n"
        "        self.db = db\n"
        "    def all(self):\n"
        "        return self.db.execute('SELECT * FROM users')\n"
    ),
    "app/cli.py": "import typer\n\ndef main():\n    return typer.Typer()\n",
    "db/schema.sql": "CREATE TABLE users (id INTEGER);\n",
    "tests/test_client.py": "import requests\n\ndef test_x():\n    assert requests\n",
}


@pytest.fixture
def repo(tmp_path):
    return _repo(tmp_path, FILES)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    for name in ("MEMORY_XRAY_DEPS", "MEMORY_XRAY_ENV", "MEMORY_XRAY_TABLES"):
        monkeypatch.delenv(name, raising=False)


def _reach(repo, name):
    out = dep_tool.answer(str(repo), symbol=name)
    assert out["ok"] is True, out
    return out


# --- carriers and importers --------------------------------------------------------


def test_a_direct_package_carries_itself(repo, env):
    out = _reach(repo, "requests")
    assert out["package"] == {"ecosystem": "python", "name": "requests"}
    assert out["found"] is True
    assert out["carriers"] == [
        {"name": "requests", "depth": 0, "declared_in": [{"path": "pyproject.toml", "line": 3}]}
    ]


def test_importers_split_source_from_tests(repo, env):
    out = _reach(repo, "requests")
    assert out["importers"] == ["app/client.py"]
    assert out["test_importers"] == ["tests/test_client.py"]


def test_a_transitive_package_is_carried_by_whoever_pulls_it_in(repo, env):
    out = _reach(repo, "urllib3")  # nobody imports it: requests brings it
    assert out["found"] is True
    assert [(c["name"], c["depth"]) for c in out["carriers"]] == [("requests", 1)]
    assert out["importers"] == ["app/client.py"]  # through its carrier


def test_a_transitive_package_two_hops_down(repo, env):
    out = _reach(repo, "rich")  # typer -> rich
    assert [(c["name"], c["depth"]) for c in out["carriers"]] == [("typer", 1)]
    assert out["importers"] == ["app/cli.py"]


def test_the_name_is_matched_by_pep_503_spelling(repo, env):
    assert _reach(repo, "URLLib3")["package"] == {"ecosystem": "python", "name": "urllib3"}


def test_a_package_the_repo_never_mentions_is_not_found(repo, env):
    out = _reach(repo, "left-pad")
    assert out["found"] is False
    assert (out["carriers"], out["importers"], out["exposed"]) == ([], [], [])
    assert "left-pad" in out["text"]


# --- exposure: entry points reaching an importer -----------------------------------


def test_entries_reaching_an_importer_are_exposed_nearest_first(repo, env):
    exposed = _reach(repo, "requests")["exposed"]
    assert [(e["name"], e["path"], e["line"], e["hops"], e["via"]) for e in exposed] == [
        ("GET /health", "app/client.py", 14, 0, ["health"]),  # the handler lives there
        ("GET /pull", "app/server.py", 4, 1, ["pull", "fetch"]),
    ]
    assert {e["file"] for e in exposed} == {"app/client.py"}  # the importer reached
    assert all(e["kind"] == "http" for e in exposed)


def test_an_entry_that_never_reaches_an_importer_is_not_exposed(repo, env):
    names = [e["name"] for e in _reach(repo, "requests")["exposed"]]
    assert "GET /items" not in names


def test_a_carrier_no_entry_reaches_exposes_nothing(repo, env):
    assert _reach(repo, "rich")["exposed"] == []


# --- in hand: what the importer files already touch --------------------------------


def test_in_hand_lists_sinks_env_and_tables_in_the_importers(repo, env):
    hand = _reach(repo, "requests")["in_hand"]
    assert {"sink": "subprocess.run", "category": "exec", "path": "app/client.py"} | {
        "line": 8
    } in [{k: s[k] for k in ("sink", "category", "path", "line")} for s in hand["sinks"]]
    assert {"name": "API_TOKEN", "path": "app/client.py", "line": 5} in hand["env"]
    assert {"table": "users", "path": "app/client.py", "line": 12} in hand["tables"]
    assert all(s["path"] == "app/client.py" for s in hand["sinks"])  # test files left out


def test_the_env_and_table_switches_empty_their_part(repo, env, monkeypatch):
    monkeypatch.setenv("MEMORY_XRAY_ENV", "off")
    monkeypatch.setenv("MEMORY_XRAY_TABLES", "off")
    hand = _reach(repo, "requests")["in_hand"]
    assert hand["env"] == [] and hand["tables"] == []


def test_totals_count_every_part(repo, env):
    t = _reach(repo, "requests")["totals"]
    assert t["carriers"] == 1
    assert (t["importers"], t["test_importers"], t["exposed"]) == (1, 1, 2)
    assert t["env"] >= 1 and t["tables"] >= 1 and t["sinks"] >= 1


def test_text_names_the_package_and_the_exposed_entries(repo, env):
    out = _reach(repo, "requests")
    assert out["text"].startswith("GINGUGU X-RAY DEPS REACH:")
    assert "requests" in out["text"] and "GET /pull" in out["text"]
    assert "import" in out["caveat"]  # import-time code: graph position, not a bound


# --- naming the package ------------------------------------------------------------


def _with_npm_twin(tmp_path):
    files = FILES | {"ui/package.json": '{"dependencies": {"requests": "^1"}}\n'}
    return _repo(tmp_path, files)


def test_a_name_in_two_ecosystems_must_say_which(tmp_path, env):
    repo = _with_npm_twin(tmp_path)
    with pytest.raises(ValueError, match="python:requests"):
        dep_tool.answer(str(repo), symbol="requests")
    out = dep_tool.answer(str(repo), symbol="python:requests")
    assert out["package"] == {"ecosystem": "python", "name": "requests"}
    assert dep_tool.answer(str(repo), symbol="npm:requests")["importers"] == []


@pytest.mark.parametrize(
    "bad", ["a\nb", "x" * 300, "../etc", "req uests", "cobol:requests", "python:", ""]
)
def test_a_name_that_is_no_package_name_is_refused(repo, env, bad):
    with pytest.raises(ValueError):
        dep_tool.answer(str(repo), symbol=bad)


def test_scoped_npm_names_are_allowed(repo, env):
    out = dep_tool.answer(str(repo), symbol="@scope/pkg")
    assert out["ok"] is True and out["found"] is False


# --- the package list gains exposed_entries -----------------------------------------


def _rows(out):
    return {(r["ecosystem"], r["name"]): r for r in out["packages"]}


def test_every_row_counts_its_exposed_entries(repo, env):
    rows = _rows(dep_tool.answer(str(repo)))
    assert rows[("python", "requests")]["exposed_entries"] == 2
    assert rows[("python", "typer")]["exposed_entries"] == 0


def test_named_files_rows_carry_the_count_too(repo, env):
    out = dep_tool.answer(str(repo), files="app/client.py")
    (row,) = out["files"][0]["packages"]
    assert (row["name"], row["exposed_entries"]) == ("requests", 2)


def test_the_switch_still_turns_reach_off(repo, env, monkeypatch):
    monkeypatch.setenv("MEMORY_XRAY_DEPS", "off")
    with pytest.raises(ValueError, match="MEMORY_XRAY_DEPS"):
        dep_tool.answer(str(repo), symbol="requests")


def test_symbol_and_files_together_are_refused(repo, env):
    with pytest.raises(ValueError, match="not both"):
        dep_tool.answer(str(repo), files="app/client.py", symbol="requests")


@pytest.mark.parametrize("exc", ["xray", "oserror"])
def test_a_symbol_graph_that_cannot_build_leaves_the_list_standing(repo, env, monkeypatch, exc):
    from gingugu.xray import dep_reach_tool
    from gingugu.xray.scan import XrayError

    def boom(repo, session_id):
        if exc == "oserror":
            raise OSError("cannot write the hook-sessions cache")
        raise XrayError("a graph build for this checkout did not finish this session")

    monkeypatch.setattr(dep_reach_tool, "symbols_of", boom)
    rows = _rows(dep_tool.answer(str(repo)))  # X8a/X8b still answer
    assert rows[("python", "requests")]["exposed_entries"] is None
