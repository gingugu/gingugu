"""Compaction empties the "already shown" lists.

The prompt hook shows a memory once per session and a tripwire denies once per
session, both on the assumption that the memory is still in context. Compaction
breaks it: the session id stays, the text goes. Claude Code then fires
SessionStart with ``source: compact``, and the shipped hook hands that to
``gingugu hook compact``.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys

import pytest

from gingugu import compact_hook, prompt_hook, server, tool_hook
from gingugu.bootstrap import _read_template


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "data" / "memories.db"
    path.parent.mkdir()
    monkeypatch.setenv("MEMORY_DB_PATH", str(path))
    return path


def _fire(monkeypatch, payload) -> int:
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr("sys.stdin", io.StringIO(raw))
    return compact_hook.main()


def _seed(db, session):
    prompt_hook.save_suppressed(db, session, {"m1"})
    tool_hook.save_tripped(db, session, {"t1"})


def test_compaction_forgets_what_was_shown(db, monkeypatch, capsys):
    _seed(db, "s1")
    assert _fire(monkeypatch, {"session_id": "s1", "source": "compact"}) == 0
    assert prompt_hook.load_suppressed(db, "s1") == set()
    assert tool_hook.load_tripped(db, "s1") == set()
    assert capsys.readouterr().out == ""


def test_another_session_keeps_its_lists(db, monkeypatch):
    _seed(db, "s1")
    _seed(db, "s2")
    _fire(monkeypatch, {"session_id": "s1", "source": "compact"})
    assert prompt_hook.load_suppressed(db, "s2") == {"m1"}
    assert tool_hook.load_tripped(db, "s2") == {"t1"}


def test_board_mail_already_shown_stays_shown(db, monkeypatch):
    """A post is mail, still in the inbox: showing it again reads as new mail."""
    prompt_hook.save_suppressed(db, "board:s1", {"p1"})
    _fire(monkeypatch, {"session_id": "s1", "source": "compact"})
    assert prompt_hook.load_suppressed(db, "board:s1") == {"p1"}


@pytest.mark.parametrize("source", ["startup", "resume", "clear", None])
def test_any_other_start_clears_nothing(db, monkeypatch, source):
    _seed(db, "s1")
    _fire(monkeypatch, {"session_id": "s1", "source": source})
    assert prompt_hook.load_suppressed(db, "s1") == {"m1"}


@pytest.mark.parametrize("raw", ["", "[]", "not json", '{"source": "compact"}', '{"source": []}'])
def test_it_never_raises_or_speaks(db, monkeypatch, capsys, raw):
    assert _fire(monkeypatch, raw) == 0
    assert capsys.readouterr().out == ""


def test_a_hostile_session_id_stays_in_the_state_folder(db, monkeypatch):
    victim = db.parent / "victim.json"
    victim.write_text("{}")
    _fire(monkeypatch, {"session_id": "../victim", "source": "compact"})
    assert victim.exists()


def test_the_cli_routes_to_it(db, monkeypatch):
    _seed(db, "s1")
    monkeypatch.setattr("sys.argv", ["gingugu", "hook", "compact"])
    monkeypatch.setattr(
        "sys.stdin", io.StringIO(json.dumps({"session_id": "s1", "source": "compact"}))
    )
    with pytest.raises(SystemExit) as stop:
        server.main()
    assert stop.value.code == 0
    assert prompt_hook.load_suppressed(db, "s1") == set()


@pytest.mark.skipif(sys.platform == "win32", reason="a stand-in executable on PATH")
@pytest.mark.parametrize("source,calls", [("compact", True), ("startup", False)])
def test_the_shipped_session_start_hands_compaction_over(tmp_path, source, calls):
    script = tmp_path / "session_start.py"
    script.write_text(_read_template("session_start.py.tmpl"))
    log = tmp_path / "calls"
    fake = tmp_path / "bin" / "gingugu"
    fake.parent.mkdir()
    fake.write_text(f'#!/bin/sh\necho "$@" > "{log}"\ncat >> "{log}"\necho NOISE\nexit 2\n')
    fake.chmod(0o755)
    payload = json.dumps({"session_id": "s1", "source": source, "cwd": str(tmp_path)})
    done = subprocess.run(
        [sys.executable, str(script)],
        input=payload,
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}"},
    )
    assert done.returncode == 0 and "NOISE" not in done.stdout
    assert log.exists() is calls
    if calls:
        assert log.read_text() == f"hook compact\n{payload}"
