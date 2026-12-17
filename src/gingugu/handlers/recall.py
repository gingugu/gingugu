"""Memory retrieval tool handler: recall.

Fetches existing memories and fires spreading activation to wake the related
cluster, crediting its seeds as a real access. ``memory_context`` lives in
``context_tool.py``. Mutating handlers live in ``memory.py``.

All handlers wrap their work in try/except and return structured dict
responses — the MCP server must never crash the client flow.
"""

from __future__ import annotations

import logging

from .. import search as search_mod
from ..models import Confidence, MemoryType
from . import ServerContext
from .capability_view import lane_entries, stamp_capabilities
from .helpers import (
    _attach_review_hints,
    _collect_related,
    _err,
    _split_csv,
    _spread_activation,
    _stamp_namespace_names,
)
from .scope import read_scope, run_widening
from .summaries import _summarizer

logger = logging.getLogger(__name__)


def register(mcp, ctx: ServerContext) -> None:
    @mcp.tool()
    def memory_recall(
        query: str,
        namespace: str | None = None,
        type: str | None = None,
        confidence: str | None = None,
        tags: str | None = None,
        limit: int = 10,
        include_deprecated: bool = False,
        include_related: bool = False,
        compact: bool = False,
        explain: bool = False,
        include_superseded: bool = False,
    ) -> dict:
        """Search memories by relevance using hybrid BM25 + semantic ranking. Use for
        natural-language queries when you want the best-matching memories for a topic.
        Prefer over memory_search when you have a query string and want scored results.
        Use memory_search instead when you need date filters, type filters, or a
        specific sort order.

        ``compact=True`` returns title + a ~200-char ``summary`` instead of full
        content (related extras included) — the right mode for broad exploratory
        queries where full bodies would flood the client's tool-result budget.
        Recall the one or two memories that matter with a targeted follow-up.

        ``namespace`` accepts a single name or a comma-separated list (e.g.
        "crow,my-project") to search several namespaces in one ranked pass.
        Unlike memory_context, ``limit`` is the TOTAL result cap: the best
        ``limit`` matches across all listed namespaces, not per namespace. A
        multi-namespace response carries ``namespaces`` and stamps each memory
        with its source ``namespace``.

        Omitting ``namespace`` scopes to the server's configured namespace, or
        to every namespace when none is configured (``scope: "all"``). A scoped
        recall that finds nothing reruns once across every namespace with the
        same filters, and says so with ``widened_from`` (the names it missed
        in) and ``scope: "all"`` - check each memory's ``namespace`` before
        treating a widened hit as belonging to the current project.

        ``tags`` is comma-separated; ALL provided tags must match. ``confidence`` sets a minimum
        confidence threshold (verified > inferred > stale > deprecated). ``include_deprecated``
        also returns deprecated memories (stale ones are always included). A superseded hit is
        replaced by its newest live head (which lists it in ``resolved_from``);
        ``include_superseded=True`` keeps the raw ranking. ``include_related`` also surfaces
        memories linked to the top hits via spreading activation, to pull in a related cluster.

        Unless ``type`` is given, the response may carry a ``capabilities``
        section: a separate, capability-only semantic pass (up to 2) so a pointer
        is not buried under the procedure memories it replaces. It never repeats
        a main hit, and is absent when nothing clears the similarity floor. Each
        entry is compact, with ``similarity`` and the ``capability`` block.

        ``explain=True`` adds a ``score_breakdown`` to each hit: the weighted
        ``relevance``/``freshness``/``access``/``confidence`` terms that ``score``
        is the sum of. Use it to answer "why did this rank here?": a result
        carried by ``confidence`` and ``freshness`` with a near-zero relevance
        term matched the query barely or not at all. Off by default because it
        is a diagnostic, not something worth paying for on every read."""
        try:
            if type is not None:
                try:
                    MemoryType(type)
                except ValueError:
                    return _err(f"invalid type {type!r}")
            min_conf = None
            if confidence is not None:
                try:
                    min_conf = Confidence(confidence)
                except ValueError:
                    return _err(f"invalid confidence {confidence!r}")

            scope, error = read_scope(ctx, namespace, use_config=True)
            if error is not None:
                return error
            results, widened_from = run_widening(
                scope,
                lambda ns_arg: search_mod.search(
                    ctx.conn,
                    query=query,
                    namespace_id=ns_arg,
                    type=type,
                    min_confidence=min_conf,
                    include_deprecated=include_deprecated,
                    limit=limit,
                    weights=ctx.config.weights,
                    decay_lambda=ctx.config.decay_lambda,
                    tags=_split_csv(tags) or None,
                    embedder=ctx.store.embedder,
                    include_superseded=include_superseded,
                ),
            )
            ctx.store.load_tags(results)
            seed_ids = [m.id for m in results]
            summarize = _summarizer(compact=compact, explain=explain)
            summaries = [_attach_review_hints(summarize(m), m, ctx.conn) for m in results]
            if include_related:
                summaries.extend(_collect_related(ctx, seed_ids, compact=compact))
            # Credit the returned seeds as a real access (bumps access_count,
            # refreshes last_accessed, writes access_log row).
            ctx.store.record_accesses(seed_ids)
            everywhere = scope.is_all or widened_from is not None
            # Spreading activation: recalling these memories wakes their cluster.
            _spread_activation(ctx, seed_ids)
            # Every read surface stamps a readable per-memory namespace
            # (matches memory_context).
            _stamp_namespace_names(ctx, summaries)
            stamp_capabilities(ctx, summaries)
            payload: dict = {"ok": True, "count": len(summaries), "memories": summaries}
            if type is None:
                lane_scope = None if everywhere else scope.ns_ids
                if lane_scope is not None and len(lane_scope) == 1:
                    lane_scope = lane_scope[0]
                lane = lane_entries(
                    ctx,
                    query,
                    namespace_id=lane_scope,
                    exclude={s["id"] for s in summaries},
                )
                if lane:
                    payload["capabilities"] = lane
            extras = [s["id"] for s in summaries + payload.get("capabilities", [])]
            names = None if everywhere else scope.names
            ctx.store.log_query("recall", query, seed_ids, names, extra_ids=extras)
            if scope.is_all or widened_from is not None:
                payload["scope"] = "all"
                if widened_from is not None:
                    payload["widened_from"] = widened_from
            elif len(scope.names) == 1:
                payload["namespace"] = scope.names[0]
            else:
                payload["namespaces"] = scope.names
            return payload
        except Exception as exc:
            logger.exception("memory_recall failed")
            return _err(f"memory_recall failed: {exc}")
