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

from .. import grants
from ..xray import (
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
    variants_tool,
)
from ..xray.links import tool as links_tool
from . import ServerContext
from .helpers import _err

logger = logging.getLogger(__name__)

_ACTIONS = (
    "blast",
    "overview",
    "refresh",
    "ingest",
    "brief",
    "callers",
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

    @mcp.tool()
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
    ) -> dict:
        """X-ray a repository's import graph (Python, TypeScript/JavaScript, Go): what a
        change reaches, and what the code leans on. Use before editing a file to see its
        dependents and the tests to run.

        Actions: "blast" (files: the files you are changing, comma-separated or a list;
        returns every transitive importer, split into code and candidate tests, with hop
        count and rank, paged by limit/offset), "overview" (top: the most load-bearing
        files by directed PageRank, plus files no test or entry point reaches), "refresh"
        (rebuild now, replacing a stored snapshot whose graph differs), "ingest" (payload:
        a client-extracted graph; ``replace`` as refresh does), "brief" (a handoff: the changed
        files by rank plus their combined blast, for ``range`` such as main..HEAD, the named
        files, or the working tree; computed locally, nothing stored), "callers" (files: one
        Python, TS/JS or Go file; symbol: a function, class or ``Class.method`` in it;
        returns its direct callers and everything that reaches it by call, a lower bound;
        computed locally),
        "history" (from git log: hotspots by churn x rank x authors, and files that change
        together, flagged ``hidden`` when neither imports the other; files: focus the pairs
        on those files; computed locally), "blindspots" (imported source no test imports
        or is named for, ordered by reach over the number of authors; computed locally),
        "drift" (range: ``A..B`` compares merge-base(A, B) with B, a single ref compares it
        with the working tree; what the change did to the architecture - new, broken and
        grown load-time import cycles, files entering or leaving the top ranks, first
        dependencies between areas, and edge, file and importer deltas; computed
        locally from git objects, nothing checked out),
        "docs" (files: which docs cite each file, in this repo and in sibling checkouts on
        this machine, to re-read after a change; no files: the most cited files; computed
        locally), "links" (the other checkouts on this machine that lean on this repo and
        what it leans on, inferred from names the code already uses - hosts, routes,
        images, packages, tables, CI checkouts, ``repo@sha`` cites, doc prose - each with
        the file and line that shows it, certain or flagged why not; files: who outside
        leans on those files, through their importers, and the ripple across repos;
        computed locally), "env" (files: the env vars each file reads, with where each is
        set, and the ones it sets, with who reads them; no files: every name, the ones read
        but never set here or set but never read here first; computed locally), "tables"
        (files: the DB tables each file uses and where each is defined or dropped, and the
        ones it defines or drops with who else uses them; no files: every table, the ones
        used but defined nowhere here or dropped but still used first; computed locally),
        "deps" (files: the third-party packages each file imports and where each is declared;
        no files: every package, the ones imported but declared nowhere, dev dependencies
        that source imports, and declared-but-never-imported first; with symbol=<package>
        (optionally python:/npm:/go: prefixed; not with files): what that package reaches if
        compromised - its carriers, importing files, the entry points that reach them and the
        sinks, env reads and tables inside; computed locally),
        "routes" (files: the HTTP routes each file serves with who in this repo calls each,
        and the calls it makes with what serves each; no files: every route by its callers,
        calls served nowhere here first; computed locally),
        "surface" (the attack-surface map: every entry point - route, MCP tool, CLI
        command, task, AWS Lambda handler, Go main - with the sinks it reaches through the
        call graph, command execution, eval, deserialisation, built SQL, file writes, secrets,
        network, DB tables, most dangerous first with the shortest path, then the sinks
        no entry reaches; files: only entries in them or reaching into them; computed
        locally), "variants" (the sibling checkouts that are flavours of this one - same
        name minus the last -segment - and how far each has drifted: changed lines over
        lines across the files both track, the files that differ most, and the files only
        one side tracks; files: restrict the comparison; computed locally).

        ``path`` is any directory in the git checkout (default: the working directory).
        The snapshot is rebuilt automatically when the checkout's source content changed,
        so results match the working tree (``freshness: current``); a ``fingerprint``
        names one snapshot exactly (``exact``); with neither, the latest (``unknown``).
        ``namespace`` scopes it like a memory.
        Results are import-based estimates; see ``caveat`` in each answer."""
        try:
            if action not in _ACTIONS:
                return _err(f"unknown action {action!r}; valid actions: {', '.join(_ACTIONS)}")
            if action == "brief":
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return brief.answer(path, range, files, limit)
            if action == "callers":
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return callers_tool.answer(path, files, symbol, limit, offset)
            if action in history_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return history_tool.answer(path, action, files, limit)
            if action in drift_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return drift_tool.answer(path, range, limit)
            if action in docs_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return docs_tool.answer(path, files, limit)
            if action in env_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return env_tool.answer(path, files, limit)
            if action in table_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return table_tool.answer(path, files, limit)
            if action in dep_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return dep_tool.answer(path, files, limit, symbol)
            if action in route_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return route_tool.answer(path, files, limit)
            if action in surface_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return surface_tool.answer(path, files, limit)
            if action in links_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return links_tool.answer(path, files, limit)
            if action in variants_tool.ACTIONS:
                if ctx.transport != "stdio":
                    return _err(_NO_DISK)
                return variants_tool.answer(path, files, limit)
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
                return {"ok": True, **out, "snapshot": store.find(ctx.conn, ns_id, x.fingerprint)}

            meta, repo, freshness = _snapshot(ns_id, path, fingerprint)
            ctx.conn.commit()
            if action == "overview":
                out = store.overview(
                    ctx.conn,
                    meta["snapshot_id"],
                    top=top,
                    limit=max(0, limit),
                    offset=max(0, offset),
                )
            else:
                named = local.file_list(files)
                if not named:
                    return _err("files is required for action 'blast'")
                seeds = local.seeds(named, repo) if repo is not None else named
                out = store.blast(
                    ctx.conn, meta["snapshot_id"], seeds, limit=max(0, limit), offset=max(0, offset)
                )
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
        except (extract.XrayError, store.XrayStoreError, ValueError, grants.AccessDenied) as exc:
            ctx.conn.rollback()
            return _err(str(exc))
        except Exception as exc:
            ctx.conn.rollback()
            logger.exception("code_xray failed")
            return _err(f"code_xray failed: {exc}")
