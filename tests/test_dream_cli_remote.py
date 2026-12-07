"""``gingugu dream`` on a machine whose brain is remote.

The CLI must act on the brain this machine actually uses, exactly as the MCP
server does. Before this, it opened the local database unconditionally: on a
client in remote mode that file is a stale leftover, so a hand-run "succeeded"
against nothing and a scheduled ``--if-idle`` tick dreamed over it forever.

These run end to end: a real ``gingugu serve`` app on loopback, the CLI's own
``main`` in a worker thread (it calls ``anyio.run`` itself), and assertions on
what reached the brain, what came back, and what was left behind - a derived
session token still live on the brain, or a local database file created.
"""

from __future__ import annotations

import json

import anyio
import pytest

from gingugu import remote
from gingugu.dream_cli import main as dream_main
from tests.proxy_fixtures import free_port, make_brain, serving


@pytest.fixture
def client_db(tmp_path):
    """Where this client's local brain would live; it must never appear."""
    return tmp_path / "client" / "memories.db"


def _point_client_at(monkeypatch, url: str, token: str | None, client_db) -> None:
    """Make this process a client of ``url``. Called after ``brain.app()`` so the
    brain keeps its own DB path and the CLI sees the client's."""
    monkeypatch.setenv("MEMORY_DB_PATH", str(client_db))
    monkeypatch.setenv("MEMORY_REMOTE_URL", url)
    monkeypatch.setattr(remote, "token_for", lambda _url: token)


async def _cli(*argv: str) -> int:
    return await anyio.to_thread.run_sync(dream_main, list(argv))


def _paths(brain) -> list[str]:
    return [path for path, _ in brain.seen]


# --- the pass runs on the brain -------------------------------------------------


async def test_a_remote_brain_runs_the_pass_there(tmp_path, monkeypatch, capsys, client_db):
    brain = make_brain(tmp_path, monkeypatch)
    async with serving(brain.app()) as served:
        _point_client_at(monkeypatch, served.url, brain.machine, client_db)
        code = await _cli()

    out = capsys.readouterr().out
    assert code == 0
    assert "graph:" in out and "queue:" in out  # the same summary a local run prints
    assert "/token/derive" in _paths(brain)
    assert any(p.startswith("/mcp") for p in _paths(brain))
    assert not client_db.exists(), "a remote run must never open the local database"


async def test_the_session_token_is_handed_back(tmp_path, monkeypatch, capsys, client_db):
    brain = make_brain(tmp_path, monkeypatch)
    async with serving(brain.app()) as served:
        _point_client_at(monkeypatch, served.url, brain.machine, client_db)
        assert await _cli() == 0
        assert "/token/derive" in _paths(brain), "a token was derived, so there is one to release"
        assert brain.derived.live() == 0, "a finished CLI must not hold a slot on the brain"


async def test_a_brain_side_error_fails_and_still_hands_the_token_back(
    tmp_path, monkeypatch, capsys, client_db
):
    brain = make_brain(tmp_path, monkeypatch)
    async with serving(brain.app()) as served:
        _point_client_at(monkeypatch, served.url, brain.machine, client_db)
        code = await _cli("no-such-namespace")
        live = brain.derived.live()

    err = capsys.readouterr().err
    assert code == 1
    assert "no-such-namespace" in err  # the brain's own refusal, passed through
    assert live == 0
    assert not client_db.exists()


async def test_json_over_a_remote_brain_is_the_run_report(tmp_path, monkeypatch, capsys, client_db):
    brain = make_brain(tmp_path, monkeypatch)
    async with serving(brain.app()) as served:
        _point_client_at(monkeypatch, served.url, brain.machine, client_db)
        assert await _cli("--json") == 0

    report = json.loads(capsys.readouterr().out)
    assert report["outcome"] == "ran"
    assert {"graph", "passes", "queue"} <= report.keys()
    assert any(p.startswith("/mcp") for p in _paths(brain))
    assert not client_db.exists()


# --- never a silent local fallback ----------------------------------------------


async def test_an_unreachable_brain_fails_and_never_falls_back(monkeypatch, capsys, client_db):
    url = f"http://127.0.0.1:{free_port()}"
    _point_client_at(monkeypatch, url, "owner-token-" + "x" * 30, client_db)

    code = await _cli()

    err = capsys.readouterr().err
    assert code == 1
    assert url in err, "say which brain could not be reached"
    assert not client_db.exists(), "an unreachable brain must not fall back to the local DB"


async def test_no_token_says_how_to_log_in(monkeypatch, capsys, client_db):
    url = f"http://127.0.0.1:{free_port()}"
    _point_client_at(monkeypatch, url, None, client_db)

    code = await _cli()

    err = capsys.readouterr().err
    assert code == 1
    assert f"gingugu remote login {url}" in err
    assert not client_db.exists()


async def test_a_bad_remote_setting_fails_loudly(monkeypatch, capsys, client_db):
    monkeypatch.setenv("MEMORY_DB_PATH", str(client_db))
    monkeypatch.setenv("MEMORY_REMOTE_URL", "not-a-url")

    code = await _cli()

    assert code == 1
    assert "not an http(s) URL" in capsys.readouterr().err
    assert not client_db.exists()


# --- scheduling belongs to the brain host ---------------------------------------


@pytest.mark.parametrize("flag", ["--if-idle", "--if-idle=5"])
async def test_if_idle_is_refused_on_a_client(tmp_path, monkeypatch, capsys, client_db, flag):
    brain = make_brain(tmp_path, monkeypatch)
    async with serving(brain.app()) as served:
        _point_client_at(monkeypatch, served.url, brain.machine, client_db)
        code = await _cli(flag)

    err = capsys.readouterr().err
    assert code == 2
    assert "brain host" in err
    assert "/token/derive" not in _paths(brain), "refused before anything reaches the brain"
    assert not client_db.exists()


async def test_remote_off_keeps_the_local_brain(tmp_path, monkeypatch, capsys):
    """``MEMORY_REMOTE_URL=off`` is the documented way to use the local brain on a
    client machine; it must still work exactly as before."""
    local_db = tmp_path / "local.db"
    monkeypatch.setenv("MEMORY_DB_PATH", str(local_db))
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    monkeypatch.setenv("MEMORY_REMOTE_URL", "off")

    assert await _cli() == 0
    assert "graph:" in capsys.readouterr().out
    assert local_db.exists()


# --- what the brain says reaches the terminal cleaned ----------------------------


async def test_brain_text_reaches_the_terminal_without_escapes(
    tmp_path, monkeypatch, capsys, client_db
):
    """The brain's error echoes the namespace it was given; a terminal escape in
    it (or in anything a compromised brain sends) must not reach the terminal."""
    brain = make_brain(tmp_path, monkeypatch)
    async with serving(brain.app()) as served:
        _point_client_at(monkeypatch, served.url, brain.machine, client_db)
        code = await _cli("evil\x1b]0;pwned\x07\x1b[31mns")

    err = capsys.readouterr().err
    assert code == 1
    assert "\x1b" not in err and "\x07" not in err
    assert "evil" in err


async def test_a_long_brain_error_is_capped(tmp_path, monkeypatch, capsys, client_db):
    brain = make_brain(tmp_path, monkeypatch)
    async with serving(brain.app()) as served:
        _point_client_at(monkeypatch, served.url, brain.machine, client_db)
        code = await _cli("n" * 5000)

    # Only the CLI's own line: the in-process test brain logs to stderr too.
    err = capsys.readouterr().err
    mine = [ln for ln in err.splitlines() if ln.startswith("gingugu dream:")]
    assert code == 1
    assert len(mine) == 1
    assert len(mine[0]) < 700 and mine[0].endswith("…")


async def test_a_keychain_failure_is_reported_not_a_traceback(monkeypatch, capsys, client_db):
    url = f"http://127.0.0.1:{free_port()}"
    monkeypatch.setenv("MEMORY_DB_PATH", str(client_db))
    monkeypatch.setenv("MEMORY_REMOTE_URL", url)

    def locked(_url):
        raise RuntimeError("keychain is locked")

    monkeypatch.setattr(remote, "token_for", locked)

    code = await _cli()

    err = capsys.readouterr().err
    assert code == 1
    assert "keychain is locked" in err
    assert "Traceback" not in err
    assert not client_db.exists()


def test_the_derived_token_lives_minutes_not_an_hour():
    """serve authenticates each request as it starts, so the token only has to
    outlive derive -> initialize -> call; a lost derive reply then pins a brain
    slot for minutes, not an hour (security review, 2026-12-07)."""
    from gingugu import dream_remote

    assert 60 <= dream_remote.DERIVE_TTL <= 600


@pytest.mark.parametrize(
    "raw",
    [
        "bad \x1b[31mred\x1b[0m",
        "title \x1b]0;pwned\x07 set",
        "bidi ‮esrever‬",
        "multi\nline\rtext",
        "x" * 5000,
    ],
)
def test_told_makes_brain_text_terminal_safe(raw):
    """What a brain - possibly a compromised one - sends is shown on one line,
    with no escape, control or bidi character, and capped."""
    from gingugu.dream_remote import TOLD_LIMIT, told

    out = told(raw)
    assert out.isprintable()
    assert "‮" not in out
    assert len(out) <= TOLD_LIMIT
