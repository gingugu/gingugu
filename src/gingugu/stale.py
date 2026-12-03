"""Is this long-lived process still running the gingugu that is installed?

An MCP client starts a stdio server once and keeps it for the whole session.
``uv tool install --force`` (or ``gingugu`` upgrading itself) replaces the
files on disk, but the running process keeps the old code in memory until the
client restarts it: its answers come from the old version, and a lazy import
can pull the new install's libraries into the old code and fail. Nothing in
an answer said so (field report, Vesper on 0.59.0).

So every tool answer carries one extra text item when the version this
process loaded (``RUNNING``) differs from the one installed on disk now. The
JSON reply in ``content[0]`` is never touched: clients that parse it see the
same bytes. The disk is read at most once per ``CHECK_EVERY_S``, and a failed
read means no notice - this must never break an answer.
"""

from __future__ import annotations

import importlib
import logging
import time
from importlib import metadata

from . import __version__

logger = logging.getLogger(__name__)

RUNNING = __version__
CHECK_EVERY_S = 60.0

_checked_at: float | None = None
_text: str | None = None


def installed_version() -> str | None:
    """The gingugu version on disk right now (None when unreadable)."""
    importlib.invalidate_caches()
    try:
        return metadata.version("gingugu")
    except metadata.PackageNotFoundError:
        return None


def reset() -> None:
    """Forget the last check (tests; and nothing else needs it)."""
    global _checked_at, _text
    _checked_at, _text = None, None


def notice() -> str | None:
    """The stale-server notice, or None while the running version is the installed one."""
    global _checked_at, _text
    now = time.monotonic()
    if _checked_at is not None and now - _checked_at < CHECK_EVERY_S:
        return _text
    _checked_at = now
    try:
        installed = installed_version()
    except Exception:  # noqa: BLE001 - a notice must never break an answer
        logger.debug("stale check failed", exc_info=True)
        installed = None
    if not installed or installed == RUNNING:
        _text = None
    else:
        _text = (
            f"GINGUGU: this MCP server is still running gingugu {RUNNING}, but {installed} "
            "is installed. Answers come from the old code until the MCP client restarts "
            "it: tell the user to restart their client (in VS Code, reload the window)."
        )
        logger.warning("running gingugu %s, but %s is installed", RUNNING, installed)
    return _text


def stamp(result):
    """Append the notice to a ``CallToolResult``, if there is one to give."""
    from mcp.types import TextContent

    text = notice()
    if text:
        result.content.append(TextContent(type="text", text=text))
    return result


async def middleware(ctx, call_next):
    """``MCPServer(middleware=[...])`` entry: stamp every ``tools/call`` answer."""
    result = await call_next(ctx)
    if getattr(ctx, "method", None) == "tools/call" and isinstance(result, dict):
        content = result.get("content")
        text = notice() if isinstance(content, list) else None
        if text:
            content.append({"type": "text", "text": text})
    return result
