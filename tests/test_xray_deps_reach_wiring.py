"""X8c: compromise reach through every door - stdio, the brain, the proxy, the CLI.

``code_xray deps`` with ``symbol`` is answered where the checkout is, like every
other local action; ``gingugu serve`` refuses it.
"""

from __future__ import annotations

import json

import pytest

from tests.proxy_fixtures import make_brain, payload, serving, through_proxy
from tests.xray_helpers_deps_reach import FILES
from tests.xray_helpers_hooks import _repo


@pytest.fixture
def repo(tmp_path):
    return _repo(tmp_path, FILES)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.delenv("MEMORY_XRAY_DEPS", raising=False)


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "repo")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    from gingugu.server import build_server

    return build_server()


async def test_reach_on_stdio(server, repo):
    args = {"action": "deps", "path": str(repo), "symbol": "requests"}
    out = json.loads((await server.call_tool("code_xray", args)).content[0].text)
    assert out["ok"] is True, out
    assert [e["name"] for e in out["exposed"]] == ["GET /health", "GET /pull"]


async def test_a_bad_name_on_stdio_is_an_error_not_a_crash(server, repo):
    args = {"action": "deps", "path": str(repo), "symbol": "a\nb"}
    out = json.loads((await server.call_tool("code_xray", args)).content[0].text)
    assert out["ok"] is False


async def test_deps_without_symbol_on_stdio_is_unchanged_plus_the_count(server, repo):
    args = {"action": "deps", "path": str(repo)}
    out = json.loads((await server.call_tool("code_xray", args)).content[0].text)
    assert out["ok"] is True, out
    assert all("exposed_entries" in r for r in out["packages"])


@pytest.fixture
def brain(tmp_path, monkeypatch):
    return make_brain(tmp_path, monkeypatch, credentials=False)


async def test_the_brain_refuses_reach(brain, repo):
    from tests.test_board_twins_http import _call, _derive

    async with serving(brain.app()) as served:
        token = await _derive(served, brain.machine)
        out = await _call(served, token, "code_xray", action="deps", symbol="requests")
    assert out["ok"] is False
    assert "gingugu serve" in out["error"]


async def test_the_proxy_answers_reach_locally(brain, repo, monkeypatch):
    from gingugu import proxy_xray

    async def boom(self, args):
        raise AssertionError(f"brain was called: {args}")

    monkeypatch.setattr(proxy_xray.XrayRelay, "_call", boom)
    args = {"action": "deps", "path": str(repo), "symbol": "requests"}
    async with serving(brain.app()) as served:
        async with through_proxy(served.url, brain.machine, home="proj") as (session, _):
            await session.initialize()
            out = payload(await session.call_tool("code_xray", args))
    assert out["ok"], out
    assert out["package"]["name"] == "requests"


def test_cli_reach(repo, env, capsys):
    from gingugu_xray import cli as xray_cli

    assert xray_cli.main(["deps", "--package", "requests", "--path", str(repo)]) == 0
    assert capsys.readouterr().out.startswith("GINGUGU X-RAY DEPS REACH:")
    argv = ["deps", "--package", "urllib3", "--path", str(repo), "--json"]
    assert xray_cli.main(argv) == 0
    assert json.loads(capsys.readouterr().out)["carriers"][0]["name"] == "requests"


def test_cli_a_bad_package_name_exits_1(repo, env, capsys):
    from gingugu_xray import cli as xray_cli

    assert xray_cli.main(["deps", "--package", "../etc", "--path", str(repo)]) == 1
    assert "gingugu xray deps" in capsys.readouterr().err


def test_cli_package_and_files_together_is_a_usage_error(repo, env):
    from gingugu_xray import cli as xray_cli

    argv = ["deps", "--package", "requests", "--files", "app/client.py", "--path", str(repo)]
    assert xray_cli.main(argv) == 2
