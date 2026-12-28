"""Gingugu hosts X-ray: the ``gingugu-xray`` package asks, ``xray_host`` answers.

X-ray lives in its own repository and never imports gingugu except through its
``host`` module. These tests hold gingugu's side of that door: every question has
an answer here, the answers are gingugu's, and no copy of X-ray grows back.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from gingugu_xray import host, util

import gingugu
from gingugu import xray_host


def test_gingugu_keeps_no_copy_of_xray():
    # by source file: a stale ``__pycache__`` folder is not a copy
    assert not list((Path(gingugu.__file__).parent / "xray").rglob("*.py"))


@pytest.mark.parametrize("name", host.__all__)
def test_the_gingugu_side_answers_every_question_the_door_asks(name):
    assert callable(getattr(xray_host, name))


def test_xray_finds_gingugu_as_its_host():
    assert host._load() is xray_host


def test_the_host_supplies_gingugu_state_beside_the_memory_db(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "memories.db"))
    assert host.state_dir() == tmp_path / "hook-sessions"


def test_the_host_names_the_running_gingugu():
    assert host.version() == gingugu.__version__


def test_a_gingugu_that_cannot_supply_its_host_fails_closed(monkeypatch):
    """A broken install must not read as "nobody to refuse": the fence stays shut."""

    def broken():
        raise ModuleNotFoundError("No module named 'gingugu.xray_host'", name="gingugu.xray_host")

    monkeypatch.setattr(host, "_import", broken)
    with pytest.raises(ImportError):
        host.can_read("any")
    with pytest.raises(ImportError):
        host.require_write("any", "this namespace's X-ray")


@pytest.mark.parametrize("session_id", ["", "abc-123", "../../etc/passwd", "x" * 200, "a b"])
def test_xray_names_a_session_exactly_as_gingugu_does(session_id):
    from gingugu.subagent_hook import safe_session

    assert util.safe_session(session_id) == safe_session(session_id)
