"""A proxy hands its session token back when it ends: closed sessions hold no slot.

Renewals already replace the old token (``test_derive_replaces``), so a live
proxy holds one token. But a proxy that ended left its token live until the
TTL ran out - up to an hour - and a crew mate who opens and closes sessions
through the day filled ``SCOPED_LIVE_MAX`` with tokens nobody was using.

``POST /token/release`` is authenticated by the derived token itself: whoever
holds a token can already use it, so letting them end it grants nothing new.
The proxy calls it on stdin EOF and on SIGTERM (how MCP clients stop a stdio
server), bounded and best-effort, so shutting down never waits on the brain.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time

import anyio
import httpx2
import pytest
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from gingugu.derived_tokens import DerivedTokens
from gingugu.grants import WRITE, Grant
from gingugu.proxy_auth import SessionTokens
from gingugu.serve_derive import RELEASE_PATH, SCOPED_LIVE_MAX
from tests.proxy_fixtures import free_port, make_brain, serving, through_proxy
from tests.test_derive_replaces import DERIVE, rig  # noqa: F401 - the route fixture

MATE = Grant("derived:polly", {"crew": WRITE}, home="crew", derived=True, parent="polly")


# --- the store ---------------------------------------------------------------


def test_release_drops_the_token():
    store = DerivedTokens()
    token = store.mint(MATE, 60, by="k1")
    assert store.release(token) is True
    assert store.resolve(token) is None
    assert store.live() == 0


@pytest.mark.parametrize("token", ["never-minted", ""])
def test_releasing_an_unknown_token_drops_nothing(token):
    store = DerivedTokens()
    kept = store.mint(MATE, 60, by="k1")
    assert store.release(token) is False
    assert store.resolve(kept) is not None


# --- the route ---------------------------------------------------------------


def _post(client, path, token) -> httpx2.Response:
    body = {"home": "crew"} if path == DERIVE else {}
    return client.post(path, headers={"Authorization": f"Bearer {token}"}, json=body)


def test_a_derived_token_releases_itself(rig):  # noqa: F811
    with TestClient(rig.app) as client:
        token = _post(client, DERIVE, rig.mate).json()["token"]
        assert _post(client, RELEASE_PATH, token).status_code == 204
        assert _post(client, "/mcp", token).status_code == 401
        assert _post(client, RELEASE_PATH, token).status_code == 401  # already gone
    assert rig.derived.live() == 0


def test_a_release_frees_a_slot_at_the_scoped_cap(rig):  # noqa: F811
    with TestClient(rig.app) as client:
        held = [_post(client, DERIVE, rig.mate).json()["token"] for _ in range(SCOPED_LIVE_MAX)]
        assert _post(client, DERIVE, rig.mate).status_code == 429
        assert _post(client, RELEASE_PATH, held[0]).status_code == 204
        assert _post(client, DERIVE, rig.mate).status_code == 200


@pytest.mark.parametrize("who", ["mate", "machine"])
def test_a_root_token_cannot_release_itself_or_anything(rig, who):  # noqa: F811
    with TestClient(rig.app) as client:
        token = _post(client, DERIVE, rig.mate).json()["token"]
        assert _post(client, RELEASE_PATH, getattr(rig, who)).status_code == 403
        assert _post(client, "/mcp", token).status_code != 401
        assert _post(client, "/mcp", getattr(rig, who)).status_code != 401
    assert rig.derived.live() == 1


def test_release_needs_a_token(rig):  # noqa: F811
    with TestClient(rig.app) as client:
        assert client.post(RELEASE_PATH).status_code == 401


# --- the client side ---------------------------------------------------------


async def _not_found(scope, receive, send):
    await PlainTextResponse("not found", status_code=404)(scope, receive, send)


async def test_release_against_an_old_brain_is_ignored():
    async with serving(_not_found) as served:
        tokens = SessionTokens(served.url, "owner", {})
        tokens.token = "a-derived-token"
        with anyio.fail_after(5):
            await tokens.release()
    assert tokens.token is None


async def test_release_against_an_unreachable_brain_is_bounded():
    tokens = SessionTokens(f"http://127.0.0.1:{free_port()}", "owner", {})
    tokens.token = "a-derived-token"
    with anyio.fail_after(5):
        await tokens.release()  # never raises: shutdown must not fail on the brain
    assert tokens.token is None


async def test_release_with_no_token_sends_nothing():
    tokens = SessionTokens("http://127.0.0.1:1", "owner", {})
    with anyio.fail_after(1):
        await tokens.release()


# --- end to end --------------------------------------------------------------


async def test_a_proxy_releases_its_token_when_the_client_closes(tmp_path, monkeypatch):
    brain = make_brain(tmp_path, monkeypatch, credentials=False)
    async with serving(brain.app()) as served:
        async with through_proxy(served.url, brain.machine, home="crew") as (s, _):
            await s.initialize()
            assert brain.derived.live() == 1
        assert brain.derived.live() == 0


async def test_a_board_watch_releases_its_token_when_it_ends(tmp_path, monkeypatch):
    from gingugu import board_watch
    from gingugu.board_watch_remote import watch_remote
    from tests.test_board_watch_refresh import _write_silently

    brain = make_brain(tmp_path, monkeypatch)
    async with serving(brain.app()) as served:
        _write_silently(tmp_path, "one post, so a --once watch returns")
        with anyio.fail_after(15):
            await watch_remote(
                served.url, brain.machine, "tyrone", board_watch.Emitter(_Sink()), once=True
            )
        assert brain.derived.live() == 0


class _Sink:
    def write(self, _text: str) -> int:
        return 0

    def flush(self) -> None:
        pass


# The handler server.main installs first (client_grants.release_on_signal):
# withdraw, then die of the signal. The proxy must still run it after releasing.
_PROXY = """
import os, pathlib, signal, sys, anyio
from gingugu import proxy

def withdraw(signum, _frame):
    pathlib.Path(sys.argv[3]).write_text("withdrawn")
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)

signal.signal(signal.SIGTERM, withdraw)
anyio.run(lambda: proxy.serve(sys.argv[1], sys.argv[2], grant=None, home="crew"))
"""


@pytest.mark.skipif(sys.platform == "win32", reason="SIGTERM is a POSIX signal")
async def test_a_proxy_releases_its_token_on_sigterm(tmp_path, monkeypatch):
    brain = make_brain(tmp_path, monkeypatch, credentials=False)
    marker = tmp_path / "grant-withdrawn"
    async with serving(brain.app()) as served:
        child = subprocess.Popen(  # noqa: S603 - our own interpreter and script
            [sys.executable, "-c", _PROXY, served.url, brain.machine, str(marker)],
            stdin=subprocess.PIPE,  # held open: only the signal may end it
            stdout=subprocess.DEVNULL,
            env={**os.environ},
        )
        try:
            deadline = time.monotonic() + 20
            while brain.derived.live() == 0:
                assert time.monotonic() < deadline, "proxy never derived"
                assert child.poll() is None, "proxy exited early"
                await anyio.sleep(0.1)
            child.send_signal(signal.SIGTERM)
            while child.poll() is None:
                assert time.monotonic() < deadline + 10, "proxy ignored SIGTERM"
                await anyio.sleep(0.1)
            assert brain.derived.live() == 0
            assert marker.read_text() == "withdrawn"  # the earlier handler still ran
            assert child.returncode == -signal.SIGTERM
        finally:
            if child.poll() is None:
                child.kill()
            child.stdin.close()
            child.wait()


async def test_a_derive_cut_short_by_shutdown_is_still_released(monkeypatch):
    # Cancelled after the brain minted the token but before the proxy recorded
    # it, the token would hold a slot for its whole TTL with nobody to release it.
    from gingugu import proxy_auth

    released: list[str] = []

    async def slow_derive(url, owner, *, replaces=None, **_):
        await anyio.sleep(0.2)  # the brain has minted it by now
        return "minted", 60

    async def fake_release(url, token):
        released.append(token)

    monkeypatch.setattr(proxy_auth, "derive", slow_derive)
    monkeypatch.setattr(proxy_auth, "release", fake_release)
    tokens = SessionTokens("https://brain", "owner", {})
    with anyio.move_on_after(0.05):
        await tokens.current()
    await tokens.release()
    assert released == ["minted"]
