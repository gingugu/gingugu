"""X4 drift on the MCP surface: ``code_xray`` action ``drift`` with ``range``.

On stdio the server reads the checkout and answers. Under ``gingugu serve`` the
brain refuses: the checkout is the caller's disk. The proxy answers ``drift``
entirely on this machine, the ``brief`` precedent, so the brain is never asked
and nothing is ingested.
"""

from __future__ import annotations

import json

import pytest

from tests.drift_fixtures import commit, git, make_repo, no_git_env  # noqa: F401
from tests.proxy_fixtures import make_brain, payload, serving, through_proxy

BASE = {"pkg/__init__.py": "", "pkg/a.py": "X = 1\n", "pkg/b.py": "from pkg import a\n"}


@pytest.fixture
def repo(tmp_path):
    repo = make_repo(tmp_path, BASE)
    commit(repo, {"pkg/a.py": "from pkg import b\n"}, "cycle")
    return repo


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "repo")
    monkeypatch.setenv("MEMORY_EMBEDDINGS_ENABLED", "false")
    from gingugu.server import build_server

    return build_server()


async def _x(server, **args) -> dict:
    return json.loads((await server.call_tool("code_xray", args)).content[0].text)


async def test_drift_on_stdio(server, repo):
    out = await _x(server, action="drift", range="HEAD~1..HEAD", path=str(repo))
    assert out["ok"] is True, out
    assert out["cycles"]["new"] == [["pkg/a.py", "pkg/b.py"]]


async def test_drift_needs_a_range(server, repo):
    out = await _x(server, action="drift", path=str(repo))
    assert out["ok"] is False
    assert "range" in out["error"]


@pytest.mark.parametrize("bad", ["--output=/tmp/x", "x" * 201, "main..no-such-branch"])
async def test_a_bad_range_is_a_structured_error(server, repo, bad):
    out = await _x(server, action="drift", range=bad, path=str(repo))
    assert out["ok"] is False
    assert out["error"] and "unknown action" not in out["error"]


async def test_drift_does_not_write_a_snapshot_to_the_brain(server, repo):
    out = await _x(server, action="drift", range="HEAD~1..HEAD", path=str(repo))
    assert out["ok"] is True, out
    over = await _x(server, action="overview", fingerprint="0" * 64)
    assert over.get("missing_snapshot") is True


@pytest.fixture
def brain(tmp_path, monkeypatch):
    return make_brain(tmp_path, monkeypatch, credentials=False)


async def test_the_brain_refuses_drift(brain, repo):
    from tests.test_board_twins_http import _call, _derive

    async with serving(brain.app()) as served:
        token = await _derive(served, brain.machine)
        out = await _call(served, token, "code_xray", action="drift", range="HEAD~1..HEAD")
    assert out["ok"] is False
    assert "gingugu serve" in out["error"]


async def test_the_proxy_answers_drift_locally(brain, repo, monkeypatch):
    from gingugu import proxy_xray

    async def boom(self, args):
        raise AssertionError(f"brain was called: {args}")

    monkeypatch.setattr(proxy_xray.XrayRelay, "_call", boom)
    async with serving(brain.app()) as served:
        async with through_proxy(served.url, brain.machine, home="proj") as (session, _):
            await session.initialize()
            out = payload(
                await session.call_tool(
                    "code_xray", {"action": "drift", "range": "HEAD~1..HEAD", "path": str(repo)}
                )
            )
    assert out["ok"], out
    assert out["cycles"]["new"] == [["pkg/a.py", "pkg/b.py"]]


def test_the_proxy_claims_drift_with_or_without_a_path():
    from mcp.types import JSONRPCRequest

    from gingugu.proxy_xray import claims

    def req(args):
        return JSONRPCRequest(
            jsonrpc="2.0",
            id=1,
            method="tools/call",
            params={"name": "code_xray", "arguments": args},
        )

    assert claims(req({"action": "drift", "range": "main..HEAD"}))
    assert claims(req({"action": "drift", "range": "HEAD", "path": "/x"}))
