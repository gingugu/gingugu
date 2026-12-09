"""``gingugu dream bands``: the governance-band table from a shell.

Slice 1 exists to show the captain the real table before anything acts on it,
so the command must show the brain this machine actually uses: the local DB
when it is local, the remote brain's ``memory_dream(action="bands")`` when it
is not - one renderer over one payload, so the CLI and the tool cannot
disagree. Read-only either way.

Seed: a B2 class (5 rejects then 10 accepts, plain edges), an S class (9
template-edge rejects: Wilson-90 upper 0.231 <= 0.25), a B0 class (2 accepted
clusters), and one pending plain edge.
"""

from __future__ import annotations

import json

import anyio
import pytest

from gingugu import bands, remote
from gingugu.dream_cli import main as dream_main
from tests.bands_fixtures import cluster, edge, many
from tests.proxy_fixtures import make_brain, serving

B2_CLASS = "edge:tpl=0:xns=0:sim=mid"
S_CLASS = "edge:tpl=1:xns=0:sim=mid"
B0_CLASS = "cluster:size=m:xns=0"


def _seed(namespace: str = "proj") -> None:
    """Seed the DB that ``MEMORY_DB_PATH`` names right now."""
    from gingugu.config import load_config
    from gingugu.database import Database
    from gingugu.namespaces import NamespaceManager
    from gingugu.storage import MemoryStore

    config = load_config()
    database = Database(config.db_path)
    conn = database.connect()
    store = MemoryStore(conn)
    ns = NamespaceManager(conn, config).get_or_create(namespace).id
    many(edge, 5, conn, store, ns, "rejected")
    many(edge, 10, conn, store, ns, "accepted")
    many(edge, 9, conn, store, ns, "rejected", template=True)
    many(cluster, 2, conn, store, ns, "accepted")
    edge(conn, store, ns, "pending")
    conn.commit()
    database.close()


def _conn():
    from gingugu.config import load_config
    from gingugu.database import Database

    return Database(load_config().db_path).connect()


def _counts(conn) -> tuple:
    return tuple(
        conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in ("memories", "relations", "proposals")
    )


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "bands.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "proj")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    return tmp_path / "bands.db"


def _row(out: str, klass: str) -> str:
    lines = [line for line in out.splitlines() if line.rstrip().endswith(klass)]
    assert len(lines) == 1, f"exactly one table row for {klass}:\n{out}"
    return lines[0]


# --- the table, locally ------------------------------------------------------


def test_the_table_shows_each_class_with_its_band_and_record(local, capsys) -> None:
    _seed()

    assert dream_main(["bands"]) == 0

    out = capsys.readouterr().out
    b2 = _row(out, B2_CLASS).split()
    # BAND DECIDED ACC REJ PEND STREAK RATE CLASS
    assert b2[:6] == ["B2", "15", "10", "5", "1", "10"]
    assert b2[6] == "0.46-0.83"  # Wilson 90% bounds of the accept rate, 2 dp
    assert _row(out, S_CLASS).split()[:6] == ["S", "9", "0", "9", "0", "0"]
    assert _row(out, B0_CLASS).split()[:6] == ["B0", "2", "2", "0", "0", "2"]


def test_the_header_totals_and_says_nothing_acts_yet(local, capsys) -> None:
    _seed()

    dream_main(["bands"])

    head = capsys.readouterr().out.splitlines()[0]
    assert "3 classes" in head
    assert "26 decided" in head
    assert "1 pending" in head
    assert "read-only" in head  # slice 1: nothing is suppressed, reordered or pre-filled


def test_the_legend_states_the_rules_from_the_live_params(local, capsys, monkeypatch) -> None:
    """The legend is generated from PARAMS, so a tuned threshold cannot leave a
    stale explanation behind."""
    _seed()
    monkeypatch.setitem(bands.PARAMS, "n_up", 7)

    dream_main(["bands"])

    out = capsys.readouterr().out
    assert "7 straight accepts" in out
    assert "14 straight accepts" in out
    assert f"{bands.PARAMS['n_min']} decided" in out
    assert f"{bands.PARAMS['suppress_upper']:.2f}" in out


def test_rows_that_a_later_slice_would_act_on_come_first(local, capsys) -> None:
    _seed()

    dream_main(["bands"])

    out = capsys.readouterr().out
    assert out.index(S_CLASS) < out.index(B2_CLASS) < out.index(B0_CLASS)


def test_json_is_exactly_the_tool_payload(local, capsys) -> None:
    _seed()

    assert dream_main(["bands", "--json"]) == 0

    conn = _conn()
    expected = {"ok": True, "classes": bands.compute(conn), "params": bands.PARAMS}
    assert json.loads(capsys.readouterr().out) == expected


def test_a_namespace_scopes_the_table(local, capsys) -> None:
    _seed("proj")
    _seed("other")

    assert dream_main(["bands", "other", "--json"]) == 0

    classes = json.loads(capsys.readouterr().out)["classes"]
    assert {c["class"]: c["decided"] for c in classes}[B2_CLASS] == 15  # not 30


def test_an_unknown_namespace_fails(local, capsys) -> None:
    _seed()

    assert dream_main(["bands", "nope"]) == 1
    assert "nope" in capsys.readouterr().err


def test_an_empty_queue_says_so(local, capsys) -> None:
    _conn()  # create + migrate

    assert dream_main(["bands"]) == 0
    assert "no proposals" in capsys.readouterr().out


def test_the_command_writes_nothing(local, capsys) -> None:
    _seed()
    before = _counts(_conn())

    dream_main(["bands"])
    dream_main(["bands", "--json"])

    assert _counts(_conn()) == before


@pytest.mark.parametrize(
    "argv", [["bands", "--if-idle"], ["bands", "a", "b"], ["bands", "--frobnicate"]]
)
def test_bad_arguments_exit_2(local, capsys, argv) -> None:
    assert dream_main(argv) == 2
    assert "bands" in capsys.readouterr().err


def test_help_names_the_subcommand(local, capsys) -> None:
    assert dream_main(["bands", "--help"]) == 0
    assert "gingugu dream bands" in capsys.readouterr().out
    assert dream_main(["--help"]) == 0
    assert "gingugu dream bands" in capsys.readouterr().out


# --- the table from the remote brain -------------------------------------------


async def test_a_remote_brain_answers_with_its_own_table(tmp_path, monkeypatch, capsys) -> None:
    brain = make_brain(tmp_path, monkeypatch)
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    _seed()  # into the brain's DB, before this process becomes a client
    async with serving(brain.app()) as served:
        client_db = tmp_path / "client" / "memories.db"
        monkeypatch.setenv("MEMORY_DB_PATH", str(client_db))
        monkeypatch.setenv("MEMORY_REMOTE_URL", served.url)
        monkeypatch.setattr(remote, "token_for", lambda _url: brain.machine)

        code = await anyio.to_thread.run_sync(dream_main, ["bands"])
        live = brain.derived.live()

    out = capsys.readouterr().out
    assert code == 0
    assert _row(out, B2_CLASS).split()[:2] == ["B2", "15"]
    assert any(p.startswith("/mcp") for p, _ in brain.seen)
    assert live == 0, "the session token is handed back"
    assert not client_db.exists(), "never the local file on a client"


async def test_remote_json_matches_the_local_shape(tmp_path, monkeypatch, capsys) -> None:
    brain = make_brain(tmp_path, monkeypatch)
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    _seed()
    expected = {"ok": True, "classes": bands.compute(_conn()), "params": bands.PARAMS}
    async with serving(brain.app()) as served:
        monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "client" / "memories.db"))
        monkeypatch.setenv("MEMORY_REMOTE_URL", served.url)
        monkeypatch.setattr(remote, "token_for", lambda _url: brain.machine)

        assert await anyio.to_thread.run_sync(dream_main, ["bands", "--json"]) == 0

    assert json.loads(capsys.readouterr().out) == expected
