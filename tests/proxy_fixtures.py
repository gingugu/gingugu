"""Shared rig for the remote-mode proxy suites.

A real `gingugu serve` app (``serve.build_app``) on a loopback socket, with an
ASGI recorder of every request's path and Authorization header, and a
ClientSession whose transport is ``proxy.run`` in place of stdio.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import socket
from dataclasses import dataclass, field

import anyio
from mcp import ClientSession

from gingugu import proxy
from gingugu.derived_tokens import DerivedTokens
from gingugu.serve_tokens import TokenStore
from tests.test_embeddings import FakeEmbedder

SERVE_TOKEN = "proxy-serve-token-" + "x" * 30


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def payload(result) -> dict:
    return json.loads(result.content[0].text)


@dataclass
class Brain:
    tmp_path: object
    machine: str  # a TokenStore owner token, as `gingugu remote login` mints
    seen: list[tuple[str, str]] = field(default_factory=list)
    derived: DerivedTokens = field(default_factory=DerivedTokens)

    def app(self, *, fresh_derived: bool = False):
        """A new app over the same DB; ``fresh_derived`` simulates a restart."""
        from gingugu.serve import build_app
        from gingugu.server import build

        if fresh_derived:
            self.derived = DerivedTokens()
        mcp, ctx = build(transport="http")
        inner = build_app(
            mcp,
            SERVE_TOKEN,
            TokenStore(self.tmp_path / "serve_tokens.json"),
            self.derived,
            ctx=ctx,
        )
        seen = self.seen

        async def recording(scope, receive, send):
            if scope["type"] == "http":
                headers = dict(scope["headers"])
                seen.append((scope["path"], headers.get(b"authorization", b"").decode()))
            await inner(scope, receive, send)

        return recording

    def mcp_auth(self) -> list[str]:
        return [auth for path, auth in self.seen if path.startswith("/mcp")]


def make_brain(tmp_path, monkeypatch, *, credentials: bool = True) -> Brain:
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "brain.db"))
    monkeypatch.setenv("MEMORY_NAMESPACE", "server-default")
    monkeypatch.setenv("MEMORY_CREDENTIALS_ENABLED", "true" if credentials else "false")
    monkeypatch.setattr("gingugu.server.build_provider", lambda **_: FakeEmbedder())
    machine = TokenStore(tmp_path / "serve_tokens.json").add_owner("macbookpro")
    return Brain(tmp_path=tmp_path, machine=machine)


class Served:
    """A uvicorn server on loopback.

    With no ``port``, it binds one here and hands that open socket to uvicorn, so
    no other test can take the port between choosing it and serving on it (the
    close-then-rebind race in ``free_port`` failed CI under ``-n``). A restart
    (``start`` again after ``stop``) rebinds the same port number."""

    def __init__(self, port: int | None = None, tls: tuple[str, str] | None = None) -> None:
        self._sock: socket.socket | None = None
        if port is None:
            self._sock = socket.socket()
            if os.name != "nt":
                # As uvicorn's own bind does: on Linux a restart on this port is refused
                # while connections it accepted sit in TIME_WAIT, unless this socket
                # had SO_REUSEADDR too. (On Windows the flag means port stealing.)
                self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.bind(("127.0.0.1", 0))
            port = self._sock.getsockname()[1]
        self.port = port
        self.tls = tls  # (certfile, keyfile): serve https, as a network-bound brain does
        self.url = f"{'https' if tls else 'http'}://127.0.0.1:{port}"
        self._uv = None
        self._task = None

    async def start(self, app) -> None:
        import uvicorn

        certfile, keyfile = self.tls or (None, None)
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=self.port,
            log_level="warning",
            ssl_certfile=certfile,
            ssl_keyfile=keyfile,
        )
        self._uv = uvicorn.Server(config)
        sockets, self._sock = ([self._sock] if self._sock else None), None
        self._task = asyncio.create_task(self._uv.serve(sockets=sockets))
        while not self._uv.started:
            if self._task.done():
                self._task.result()  # surface a bind failure
            await asyncio.sleep(0.01)

    async def stop(self) -> None:
        if self._task is None or self._task.done():
            return
        self._uv.should_exit = True
        self._uv.force_exit = True
        await self._task
        # sse-starlette's exit watcher is a loop-level task holding the server it
        # started under, so it can outlive that server and set the process-global
        # exit flag again under the next one (seen on 3.11). Make it exit, wait
        # it out, then clear the flag.
        from sse_starlette.sse import AppStatus, _get_shutdown_state

        AppStatus.should_exit = True
        with anyio.fail_after(2):
            while _get_shutdown_state().watcher_started:
                await asyncio.sleep(0.05)
        AppStatus.should_exit = False


@contextlib.asynccontextmanager
async def serving(app, tls: tuple[str, str] | None = None):
    served = Served(tls=tls)
    await served.start(app)
    try:
        yield served
    finally:
        await served.stop()


@contextlib.asynccontextmanager
async def through_proxy(url: str, owner: str, *, session_kwargs: dict | None = None, **kwargs):
    """A ClientSession whose transport is ``proxy.run``; yields (session, outcome).

    ``outcome`` records what ``proxy.run`` returned or raised once it ends.
    ``session_kwargs`` go to the ClientSession (an ``elicitation_callback``, say).
    """
    c2p_send, c2p_recv = anyio.create_memory_object_stream(16)
    p2c_send, p2c_recv = anyio.create_memory_object_stream(16)
    outcome: dict = {}

    async def _run() -> None:
        try:
            outcome["returned"] = await proxy.run(url, owner, c2p_recv, p2c_send, **kwargs)
        except BaseException as exc:  # noqa: BLE001 - recorded for the assertion
            outcome["raised"] = exc
        finally:
            await p2c_send.aclose()

    async with anyio.create_task_group() as tg:
        tg.start_soon(_run)
        async with ClientSession(p2c_recv, c2p_send, **(session_kwargs or {})) as session:
            yield session, outcome
        await c2p_send.aclose()
