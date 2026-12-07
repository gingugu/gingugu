"""``gingugu dream`` against a remote brain: one tool call, never the local file.

On a client in remote mode the local database is a stale leftover, so the CLI
asks the brain instead - the same ``memory_dream`` tool a session calls, over
the same auth a proxy uses. The machine's owner token is traded for a session
token (named for the persona, like the proxy's), the call is made over
``/mcp`` with the brain's TLS pin, and the token is handed back as the command
ends, success or not: a CLI that exits leaving a token live holds one of the
brain's capped slots for an hour.

A failure is reported, never papered over. There is no local fallback here or
in the caller - ``remote.active()`` already refuses to guess.
"""

from __future__ import annotations

import json
import sys

import anyio

from . import remote
from .showable import clean

# serve authenticates each request as it starts, so the token only has to outlive
# derive -> initialize -> call, not the pass itself. Released at exit; this bounds
# the leak when it cannot be (a lost derive reply, a second Ctrl-C at teardown).
DERIVE_TTL = 300
TOLD_LIMIT = 500  # characters of brain-supplied text shown on the terminal


def told(text: object) -> str:
    """Brain-supplied text as the terminal may show it: one line, no escape,
    control or bidi character, capped. A compromised brain gets no say over
    the operator's terminal."""
    flat = " ".join(clean(text).split())
    return flat if len(flat) <= TOLD_LIMIT else flat[: TOLD_LIMIT - 1] + "\u2026"


def fetch(url: str, config, arguments: dict, *, prog: str = "gingugu dream") -> dict | None:
    """The brain's ``memory_dream`` payload for a CLI, or None once the reason
    is on stderr: no token, an unreachable or refusing brain, an ``ok: false``
    answer. Every ``gingugu dream`` subcommand reaches a remote brain here."""
    try:
        token = remote.token_for(url)
    except Exception as exc:  # a locked or missing keychain: report it, no traceback
        print(f"{prog}: could not read the token for {url}: {told(exc)}", file=sys.stderr)
        return None
    if not token:
        print(f"{prog}: no token for {url}. Run: gingugu remote login {url}", file=sys.stderr)
        return None
    home = config.resolved_namespace
    try:
        payload = anyio.run(
            lambda: call(url, token, arguments, grant=config.grant or None, home=home)
        )
    except RemoteDreamError as exc:
        print(f"{prog}: the brain at {url} failed: {exc}", file=sys.stderr)
        return None
    if not payload.get("ok"):
        error = told(payload.get("error", "unknown error"))
        print(f"{prog}: the brain at {url} refused: {error}", file=sys.stderr)
        return None
    return payload


class RemoteDreamError(Exception):
    """The brain could not be reached, refused this machine, or answered nonsense."""


async def call(
    url: str, owner_token: str, arguments: dict, *, grant: str | None, home: str | None
) -> dict:
    """Call ``memory_dream`` on the brain at ``url``; its JSON payload.

    A payload with ``ok: false`` is returned as it is - that is the brain's
    answer, for the caller to report. Everything else that goes wrong raises
    ``RemoteDreamError``.
    """
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    from .proxy_auth import SessionTokens, brain_client, derive_name

    tokens = SessionTokens(
        url,
        owner_token,
        {"grant": grant, "home": home, "ttl": DERIVE_TTL, "name": derive_name(home)},
    )
    try:
        await tokens.current()
        async with brain_client(url, tokens) as http:
            transport = streamable_http_client(f"{url}/mcp", http_client=http)
            async with Client(transport) as client:
                result = await client.call_tool("memory_dream", arguments)
    except RemoteDreamError:
        raise
    except Exception as exc:  # derive, TLS, transport: one shape for the CLI
        raise RemoteDreamError(_reason(exc)) from exc
    finally:
        await tokens.release()
    return _payload(result)


def _payload(result) -> dict:
    for block in getattr(result, "content", None) or []:
        text = getattr(block, "text", "") or ""
        if text.strip():
            try:
                data = json.loads(text)
            except ValueError:
                break
            if isinstance(data, dict):
                return data
            break
    raise RemoteDreamError("the brain's memory_dream reply was not a JSON object")


def _reason(exc: BaseException) -> str:
    """The innermost useful message: task groups wrap the real failure."""
    seen = 0
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions and seen < 10:
        exc, seen = exc.exceptions[0], seen + 1
    text = told(exc)
    return f"{type(exc).__name__}: {text}" if text else type(exc).__name__
