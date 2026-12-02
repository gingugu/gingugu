"""The proxy over its real stdio: ``serve`` and the ``serve_stdio`` entry point.

Split from `proxy` to keep each file small. An MCP client stops a stdio server
by closing its stdin, then by SIGTERM if it lingers. Both end ``proxy.run``
through its own shutdown, which hands the session token back to the brain; an
unhandled SIGTERM would kill the process first, and the token would hold a
slot on the brain until its TTL ran out.

After a signal the process still has to die by it: the SDK's stdin reader is
a thread blocked on a pipe the client never closed, and anyio cannot cancel a
thread, so ``stdio_server`` would never exit. With the token handed back, the
signal goes to whatever handler was installed before ``serve`` took it -
``client_grants.release_on_signal``, which withdraws this server's hook grant
and then dies of the signal - or, with none, the default disposition is
restored and the signal re-raised.
"""

from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

import anyio

from .proxy_session import fatal_in

# SIGTERM only: a client that dies closes stdin, which ends the proxy anyway,
# and catching SIGHUP would override a launcher's nohup. Windows has no SIGTERM
# to catch: there the process is simply ended.
_SIGNALS = () if sys.platform == "win32" else (signal.SIGTERM,)


async def _cancel_on_signal(scope: anyio.CancelScope, caught: list[int]) -> None:
    with anyio.open_signal_receiver(*_SIGNALS) as signals:
        async for signum in signals:
            caught.append(signum)
            scope.cancel()
            return


def _die_by(signum: int, before) -> None:
    """End the process the way ``signum`` would have, had ``serve`` not caught it:
    through ``before`` (the handler installed earlier), else by the default."""
    if callable(before):
        before(signum, None)  # client_grants' handler: withdraws, then re-raises
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)


async def serve(
    url: str,
    token: str,
    *,
    grant: str | None,
    home: str | None,
    vault_db: Path | None = None,
    stdin=None,
    stdout=None,
) -> None:
    """``run`` over the process's stdio (or the given text files, for tests).

    Returns when the client closes stdin or sends SIGTERM; raises a bare
    ProxyLost, never one wrapped in a task group, so the caller's exit 1 sees it.
    """
    from mcp.server.stdio import stdio_server

    from .proxy import run

    run_scope, caught = anyio.CancelScope(), []
    before = {sig: signal.getsignal(sig) for sig in _SIGNALS}  # anyio replaces them
    try:
        async with anyio.create_task_group() as tg:
            if _SIGNALS:
                tg.start_soon(_cancel_on_signal, run_scope, caught)
            async with stdio_server(stdin, stdout) as (read, write):
                # The SDK's stdout writer runs until this stream closes; left open,
                # the process outlives its client.
                async with write:
                    with run_scope:  # run's own shutdown releases the token
                        await run(
                            url, token, read, write, grant=grant, home=home, vault_db=vault_db
                        )
                    if caught:
                        _die_by(caught[0], before[caught[0]])
            tg.cancel_scope.cancel()  # the client left: stop listening for signals
    except BaseExceptionGroup as group:
        fatal = fatal_in(group)
        if fatal is None:
            raise
        raise fatal from None


def serve_stdio(
    url: str, token: str, *, grant: str | None, home: str | None, vault_db: Path | None = None
) -> int:
    anyio.run(lambda: serve(url, token, grant=grant, home=home, vault_db=vault_db))
    return 0
