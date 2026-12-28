"""The ``code_xray`` tool: a repository's import graph, ranked, and what a change reaches.

Storage and math live in ``xray.store``/``xray.rank``; reading the checkout in
``xray.local``/``xray.extract``. This is the MCP surface, and the one place
that decides where a snapshot comes from:

- a ``fingerprint`` names one (the proxy sends it, having read the disk itself);
- on stdio, the caller's checkout at ``path`` is fingerprinted and, when the
  brain has no snapshot of exactly that content, extracted and ingested first -
  the agent never has to ask for a refresh;
- otherwise the namespace's most recently used snapshot, marked
  ``freshness: unknown`` because nothing compared it with any working tree.

Under `gingugu serve` the tool never reads a path: that would be the host's disk.
"""

from __future__ import annotations

import logging

from gingugu_xray import (
    brief,
    callers_tool,
    dep_tool,
    docs_tool,
    drift_tool,
    env_tool,
    extract,
    history_tool,
    local,
    route_tool,
    store,
    surface_tool,
    table_tool,
    unused_tool,
    variants_tool,
)
from gingugu_xray import (
    summary as summary_mod,
)
from gingugu_xray.links import tool as links_tool

from .. import grants
from . import ServerContext
from .helpers import _err
from .xray_doc import DOC

logger = logging.getLogger(__name__)

_ACTIONS = (
    "blast",
    "overview",
    "refresh",
    "ingest",
    "brief",
    "callers",
    "importers",
    *unused_tool.ACTIONS,
    *history_tool.ACTIONS,
    *drift_tool.ACTIONS,
    *docs_tool.ACTIONS,
    *env_tool.ACTIONS,
    *table_tool.ACTIONS,
    *dep_tool.ACTIONS,
    *route_tool.ACTIONS,
    *surface_tool.ACTIONS,
    *links_tool.ACTIONS,
    *variants_tool.ACTIONS,
)
_FILE_TOOLS = (
    docs_tool,
    env_tool,
    table_tool,
    route_tool,
    surface_tool,
    links_tool,
    variants_tool,
)
_CAVEAT = brief.CAVEAT
_NO_DISK = (
    "under `gingugu serve` the brain cannot read your checkout; call through the "
    "gingugu proxy, pass a fingerprint, or send action='ingest' with a payload"
)


class _Missing(Exception):
    pass


def register(mcp, ctx: ServerContext) -> None:
    def _local(ns_id: str, path: str | None) -> tuple[dict, object]:
        repo = local.root(path)
        meta = store.find(ctx.conn, ns_id, extract.fingerprint(repo))
        if meta is None:
            x = extract.extract(repo)
            store.ingest(ctx.conn, ns_id, x.payload())
            meta = store.find(ctx.conn, ns_id, x.fingerprint)
        return meta, repo

    def _snapshot(ns_id: str, path, fingerprint) -> tuple[dict, object, str]:
        if path and ctx.transport != "stdio":
            raise ValueError(_NO_DISK)
        if fingerprint:
            meta = store.find(ctx.conn, ns_id, fingerprint)
            if meta is None:
                raise _Missing(fingerprint)
            # The snapshot of exactly that content; no working tree was looked at.
            return meta, None, "exact"
        if ctx.transport == "stdio":
            meta, repo = _local(ns_id, path)
            return meta, repo, "current"
        meta = store.find(ctx.conn, ns_id)
        if meta is None:
            raise _Missing(None)
        return meta, None, "unknown"

    @mcp.tool(description=DOC)
    def code_xray(
        action: str,
        namespace: str | None = None,
        files: str | list[str] | None = None,
        path: str | None = None,
        fingerprint: str | None = None,
        payload: dict | None = None,
        replace: bool = False,
        limit: int = 50,
        offset: int = 0,
        top: int = 20,
        range: str | None = None,
        symbol: str | None = None,
        summary: bool = False,
    ) -> dict:
        def run() -> dict:
            try:
                if action not in _ACTIONS:
                    return _err(f"unknown action {action!r}; valid actions: {', '.join(_ACTIONS)}")
                local_only = (
                    action in ("brief", "callers")
                    or action in unused_tool.ACTIONS
                    or any(
                        action in t.ACTIONS
                        for t in (history_tool, drift_tool, dep_tool, *_FILE_TOOLS)
                    )
                )
                if local_only and ctx.transport != "stdio":
                    return _err(_NO_DISK)
                if action == "brief":
                    return brief.answer(path, range, files, limit)
                if action == "callers":
                    return callers_tool.answer(path, files, symbol, limit, offset)
                if action in unused_tool.ACTIONS:
                    return unused_tool.answer(path, files, limit, offset)
                if action in history_tool.ACTIONS:
                    return history_tool.answer(path, action, files, limit)
                if action in drift_tool.ACTIONS:
                    return drift_tool.answer(path, range, limit)
                if action in dep_tool.ACTIONS:
                    return dep_tool.answer(path, files, limit, symbol)
                for tool in _FILE_TOOLS:
                    if action in tool.ACTIONS:
                        return tool.answer(path, files, limit)
                ns_id = ctx.namespaces.get_or_create(ctx.namespaces.resolve_name(namespace)).id
                if action == "ingest":
                    if payload is None:
                        return _err("payload is required for action 'ingest'")
                    out = store.ingest(ctx.conn, ns_id, payload, replace=bool(replace))
                    ctx.conn.commit()
                    return {"ok": True, **out}
                if action == "refresh":
                    if ctx.transport != "stdio":
                        return _err(_NO_DISK)
                    x = extract.extract(local.root(path))
                    out = store.ingest(ctx.conn, ns_id, x.payload(), replace=True)
                    ctx.conn.commit()
                    snap = store.find(ctx.conn, ns_id, x.fingerprint)
                    return {"ok": True, **out, "snapshot": snap}

                meta, repo, freshness = _snapshot(ns_id, path, fingerprint)
                ctx.conn.commit()
                sid, lim, off = meta["snapshot_id"], max(0, limit), max(0, offset)
                if action == "overview":
                    out = store.overview(ctx.conn, sid, top=top, limit=lim, offset=off)
                else:
                    named = local.file_list(files)
                    if not named:
                        return _err(f"files is required for action '{action}'")
                    seeds = local.seeds(named, repo) if repo is not None else named
                    if action == "importers":
                        out = store.importers(
                            ctx.conn, sid, seeds, limit=max(0, limit), offset=max(0, offset)
                        )
                    else:
                        out = store.blast(ctx.conn, sid, seeds, limit=lim, offset=off)
                return {"ok": True, "freshness": freshness, **out, "caveat": _CAVEAT}
            except _Missing as exc:
                ctx.conn.rollback()
                missing = str(exc) if exc.args and exc.args[0] else None
                return {
                    "ok": False,
                    "missing_snapshot": True,
                    "fingerprint": missing,
                    "error": "no X-ray snapshot of that content; refresh or ingest one first",
                }
            except (
                extract.XrayError,
                store.XrayStoreError,
                ValueError,
                grants.AccessDenied,
            ) as exc:
                ctx.conn.rollback()
                return _err(str(exc))
            except Exception as exc:
                ctx.conn.rollback()
                logger.exception("code_xray failed")
                return _err(f"code_xray failed: {exc}")

        out = run()
        return summary_mod.shrink(out) if summary is True else out
