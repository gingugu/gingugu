"""MCP tool handlers, split by domain to honor the 300-line file limit.

Each handler module exposes a ``register(mcp, ctx)`` function that attaches its
tools to the shared MCPServer instance. ``ServerContext`` carries the wired-up
dependencies (DB connection, stores, config) into those closures.
"""

from __future__ import annotations

import functools
import inspect
from dataclasses import dataclass

from ..config import Config
from ..grants import FULL, Grant
from ..namespaces import NamespaceManager
from ..storage import MemoryStore


@dataclass
class ServerContext:
    config: Config
    store: MemoryStore
    namespaces: NamespaceManager
    conn: object  # sqlite3.Connection — kept loose to avoid import churn
    # "stdio" for a local client, "http" under `gingugu serve`. Tools that touch
    # the local filesystem on the caller's behalf allow it only on an exact
    # "stdio", so the default fails closed: a context that never said what it
    # is gets no file writes.
    transport: str = "unknown"
    # What a stdio caller may touch: full, unless MEMORY_GRANT narrowed it for
    # a warm minion's own server. Ignored under any other transport.
    stdio_grant: Grant = FULL
    # The ``subscriptions/listen`` bus the server streams from (``board_events``);
    # None leaves writes silent, as in tests that build a context by hand.
    bus: object | None = None
    # Under `gingugu serve`: the live derived tokens and the token store, which
    # the board reads to say whether a post's recipient can see it. None on
    # stdio, where the board answers "unverified".
    derived: object | None = None
    tokens: object | None = None


class _HeartbeatMCP:
    """Proxy that fences every tool and stamps the activity heartbeat around it.

    Wrapping the ``tool`` decorator once here, rather than editing thirteen
    handler modules, is what makes both impossible to forget: a tool added next
    year is fenced and instrumented by the act of registering it. Nothing in a
    handler knows this exists, and nothing has to.

    The fence binds the caller's grant (see ``fence`` and ``grants``) for the
    duration of the call, so every store chokepoint the handler reaches is
    scoped to it. A refusal is a structured error, like any other.

    Only ``tool`` is intercepted; every other attribute passes straight through
    to the real MCPServer instance.
    """

    def __init__(self, mcp, ctx: ServerContext) -> None:
        self._mcp = mcp
        self._ctx = ctx

    def __getattr__(self, name):
        return getattr(self._mcp, name)

    def tool(self, *d_args, **d_kwargs):
        inner = self._mcp.tool(*d_args, **d_kwargs)
        ctx = self._ctx
        conn = ctx.conn

        def decorator(fn):
            # async on purpose: SDK 2.x runs a plain ``def`` tool on a worker
            # thread, and every handler shares one sqlite3 connection that is
            # bound to the thread that opened it. An async wrapper keeps the
            # (synchronous) body on the event loop, one call at a time, as
            # under 1.x. ``functools.wraps`` keeps the schema the SDK derives:
            # it reads the signature through ``__wrapped__``.
            @functools.wraps(fn)
            async def wrapper(*args, **kwargs):
                from .. import grants
                from ..activity import counts_as_use, stamp
                from .fence import refusal, request_grant

                try:
                    grant = request_grant(ctx.transport, ctx.stdio_grant)
                    if grant is None:
                        return {"ok": False, "error": "unauthorized"}
                    refused = refusal(fn.__name__, grant, kwargs)
                    if refused is not None:
                        return {"ok": False, "error": refused}
                    with grants.bind(grant, conn):
                        result = fn(*args, **kwargs)
                        # An async tool (one that calls another brain) is
                        # awaited inside the bind: the grant is a ContextVar,
                        # so it holds for this call's task across the await.
                        if inspect.isawaitable(result):
                            result = await result
                        return result
                except grants.AccessDenied as exc:
                    # Raised by a store chokepoint the handler did not catch;
                    # the message is safe to return by construction.
                    return {"ok": False, "error": str(exc)}
                finally:
                    # In a finally, so a tool that raised still counts as the
                    # user reaching for the brain. Stamping only on success
                    # would let a session of failing calls read as idle and
                    # invite a background pass into the middle of it. A board
                    # inbox read is the one call that is not use: a watch polls
                    # it on a timer, and the pass would never run.
                    if counts_as_use(fn.__name__, kwargs):
                        stamp(conn, fn.__name__)

            return inner(wrapper)

        return decorator


def register_all(mcp, ctx: ServerContext) -> None:
    """Register every handler module's tools onto the MCPServer instance.

    Handlers receive a ``_HeartbeatMCP`` proxy rather than the raw server, so
    every tool they attach records that the brain was used (a board inbox read
    excepted, ``activity.counts_as_use``). See ``activity``.
    """
    mcp = _HeartbeatMCP(mcp, ctx)
    from . import (
        admin,
        board,
        consolidate,
        context_tool,
        credentials,
        dream,
        excerpt,
        forget,
        memory,
        promote,
        recall,
        relations,
        search,
        stats,
        tripwires,
        update,
        xray,
    )

    memory.register(mcp, ctx)
    update.register(mcp, ctx)
    promote.register(mcp, ctx)
    forget.register(mcp, ctx)
    tripwires.register(mcp, ctx)
    board.register(mcp, ctx)
    recall.register(mcp, ctx)
    context_tool.register(mcp, ctx)
    search.register(mcp, ctx)
    stats.register(mcp, ctx)
    excerpt.register(mcp, ctx)
    relations.register(mcp, ctx)
    consolidate.register(mcp, ctx)
    dream.register(mcp, ctx)
    admin.register(mcp, ctx)
    xray.register(mcp, ctx)
    # Credential vault is opt-out: a shared/central instance runs with
    # MEMORY_CREDENTIALS_ENABLED=false so it never exposes secret tools.
    if ctx.config.credentials_enabled:
        credentials.register(mcp, ctx)
