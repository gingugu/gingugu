"""A long-lived server says so when the gingugu installed on disk is newer than the one it runs.

Field report (Vesper, 0.59.0): ``uv tool install --force`` replaced the install, but
the stdio servers started the day before kept the old code in memory, so code_xray
answered with 0.57 behaviour and memory_promote failed importing the new install's
libraries - and nothing in any answer said why.
"""

from __future__ import annotations

import json
import sys

import pytest
from mcp import Client
from mcp.types import CallToolResult, TextContent

from gingugu import stale


def _dist(root, version: str) -> None:
    for old in root.glob("gingugu-*.dist-info"):
        for f in old.iterdir():
            f.unlink()
        old.rmdir()
    info = root / f"gingugu-{version}.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: gingugu\nVersion: {version}\n")


def test_the_installed_version_is_re_read_from_disk(tmp_path, monkeypatch):
    # The assumption everything rests on: a running process sees a replaced install.
    monkeypatch.setattr(sys, "path", [str(tmp_path), *sys.path])
    _dist(tmp_path, "9.9.9")
    assert stale.installed_version() == "9.9.9"
    _dist(tmp_path, "9.9.10")
    assert stale.installed_version() == "9.9.10"


@pytest.fixture
def fresh(monkeypatch):
    monkeypatch.setattr(stale, "CHECK_EVERY_S", 0.0)
    monkeypatch.setattr(stale, "RUNNING", "0.57.0")
    stale.reset()
    yield
    stale.reset()


def test_no_notice_when_the_install_matches(fresh, monkeypatch):
    monkeypatch.setattr(stale, "installed_version", lambda: "0.57.0")
    assert stale.notice() is None


def test_no_notice_when_the_install_cannot_be_read(fresh, monkeypatch):
    monkeypatch.setattr(stale, "installed_version", lambda: None)
    assert stale.notice() is None


def test_a_newer_install_gets_a_notice_naming_both_versions(fresh, monkeypatch):
    monkeypatch.setattr(stale, "installed_version", lambda: "0.59.0")
    text = stale.notice()
    assert "0.57.0" in text and "0.59.0" in text and "restart" in text


def test_the_disk_is_read_at_most_once_per_interval(monkeypatch):
    reads = []
    monkeypatch.setattr(stale, "installed_version", lambda: reads.append(1) or "0.59.0")
    monkeypatch.setattr(stale, "RUNNING", "0.57.0")
    monkeypatch.setattr(stale, "CHECK_EVERY_S", 3600.0)
    stale.reset()
    for _ in range(5):
        assert stale.notice()
    assert len(reads) == 1
    stale.reset()


def test_stamp_appends_without_touching_the_json_reply(fresh, monkeypatch):
    monkeypatch.setattr(stale, "installed_version", lambda: "0.59.0")
    body = TextContent(type="text", text='{"ok": true}')
    out = stale.stamp(CallToolResult(content=[body]))
    assert out.content[0] is body
    assert "0.59.0" in out.content[1].text


async def test_every_tool_answer_carries_the_notice(fresh, tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "s.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "alpha")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    monkeypatch.setattr(stale, "installed_version", lambda: "0.59.0")
    from gingugu.server import build_server

    async with Client(build_server()) as client:
        result = await client.call_tool("memory_stats", {})
    assert json.loads(result.content[0].text)["ok"] is True  # the reply itself is untouched
    assert "0.59.0" in result.content[1].text

    monkeypatch.setattr(stale, "installed_version", lambda: "0.57.0")
    async with Client(build_server()) as client:
        result = await client.call_tool("memory_stats", {})
    assert len(result.content) == 1


def test_a_notice_failure_never_breaks_an_answer(fresh, monkeypatch):
    def boom():
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(stale, "installed_version", boom)
    assert stale.notice() is None
