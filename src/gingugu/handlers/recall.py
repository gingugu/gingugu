"""Memory retrieval tool handlers: recall, context.

The read side of the memory surface. Both tools fetch existing memories and
fire spreading activation to wake the related cluster. ``memory_recall``
credits its seeds as a real access; ``memory_context`` is a protocol-driven
read and only refreshes the dormancy clock (see the handler docstring).
Mutating handlers live in ``memory.py``.

All handlers wrap their work in try/except and return structured dict
responses — the MCP server must never crash the client flow.
"""

from __future__ import annotations

import logging

from .. import context as context_mod
from .. import grants
from .. import search as search_mod
from ..models import Confidence, Memory, MemoryType
from . import ServerContext
from .board import unread_note
from .capability_view import lane_entries, stamp_capabilities
from .context_merge import merge_namespace_context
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


def _default_context_names(ctx: ServerContext) -> list[str]:
    """What an omitted ``namespace`` loads: the configured one, or under a
    scoped token whose grant does not cover it, every namespace it can read."""
    try:
        return [ctx.namespaces.resolve_name(None)]
    except grants.AccessDenied:
        return [ns.name for ns in ctx.namespaces.list()]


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

    @mcp.tool()
    def memory_context(
        namespace: str | None = None,
        task_hint: str | None = None,
        limit: int | None = None,
        compact: bool = False,
        explain: bool = False,
    ) -> dict:
        """Load the most relevant memories for the current session. Call this at session
        start with a brief description of the current task to prime the agent with
        useful context. Combines relevance to the task hint with recency, confidence,
        and access frequency to select the top memories. Also triggers spreading
        activation to wake related dormant memories.

        ``namespace`` accepts a single name or a comma-separated list (e.g.
        "crow,my-project"): a multi-namespace call loads every namespace in one
        shot and de-duplicates memories that surface in more than one, and each
        memory is stamped with its source ``namespace``. ``limit`` applies per
        namespace and defaults to MEMORY_AUTO_CONTEXT_LIMIT (10). ``task_hint``
        is a short description of what you are working on (e.g. "fix auth bug")
        — omit to surface generally high-value memories. ``compact=True``
        returns title + a ~200-char ``summary`` instead of full content — pull
        the full body with memory_recall when a memory matters.

        Context loads refresh each surfaced memory's dormancy clock but do not
        count as real accesses: ``access_count`` is reserved for
        memory_recall/memory_search hits, so protocol-driven session-start
        loads don't inflate ranking signals.

        A surfaced memory may carry ``review_hints`` — advisory signals that
        its content describes point-in-time state (an open PR, a "waiting on"
        note, a passed expiry date) that hasn't been confirmed recently.
        Reconcile with memory_update / memory_forget if it's no longer true.

        ``explain=True`` adds a ``score_breakdown`` to each memory: the weighted
        terms ``score`` is the sum of, plus ``type_boost`` where the
        architecture/decision boost applied. It is the way to see which bucket a
        memory came from: the recency and cross-namespace buckets are scored
        with a synthetic relevance, so a constant relevance term across several
        hits means they were selected for recency or reach, not for matching the
        task hint. Pinned memories carry no breakdown: they never entered the
        ranking at all."""
        try:
            requested = _split_csv(namespace)
            ns_names = list(dict.fromkeys(requested)) or _default_context_names(ctx)
            eff_limit = limit if limit is not None else ctx.config.auto_context_limit

            # Load each namespace, de-duplicating across them: a memory that
            # surfaces in several loads (typically via the cross-namespace
            # pattern bucket) keeps its highest-scoring instance. De-dup decides
            # which *instance* survives, never where it sits - ordering is the
            # merge's job below.
            best: dict[str, Memory] = {}
            pins: list[Memory] = []
            tails: list[list[Memory]] = []
            loaded_total = 0
            for name in ns_names:
                # Session start in a fresh workspace is the one read that should
                # bootstrap its namespace, so get_or_create is intentional here.
                ns = ctx.namespaces.get_or_create(name)
                loaded = context_mod.build_context(
                    ctx.conn,
                    namespace_id=ns.id,
                    task_hint=task_hint,
                    limit=eff_limit,
                    weights=ctx.config.weights,
                    decay_lambda=ctx.config.decay_lambda,
                    embedder=ctx.store.embedder,
                )
                loaded_total += len(loaded)
                # build_context prepends this namespace's own pins. A memory
                # pinned in a *different* namespace can also reach the ranked
                # tail via the cross-namespace bucket, so match on namespace_id
                # too rather than trusting the flag alone.
                ns_pins = [m for m in loaded if m.pinned and m.namespace_id == ns.id]
                pin_ids = {m.id for m in ns_pins}
                pins.extend(ns_pins)
                tails.append([m for m in loaded if m.id not in pin_ids])
                for mem in loaded:
                    current = best.get(mem.id)
                    if current is None or (mem.score or 0.0) > (current.score or 0.0):
                        best[mem.id] = mem

            results = merge_namespace_context(pins, tails, best)
            ctx.store.load_tags(results)
            seed_ids = [m.id for m in results]
            # A context load is a protocol-driven read, not a real access:
            # refresh the dormancy clock only (no access_count bump, no
            # access_log row) so session-start loads don't inflate ranking.
            ctx.store.touch_many(seed_ids)
            ctx.store.log_query("context", task_hint, seed_ids, ns_names)
            # Spreading activation: surfacing context wakes the related cluster.
            _spread_activation(ctx, seed_ids)

            ns_name_by_id = {n.id: n.name for n in ctx.namespaces.list()}
            summarize = _summarizer(compact=compact, explain=explain)
            summaries = []
            for mem in results:
                summary = summarize(mem)
                summary["namespace"] = ns_name_by_id.get(mem.namespace_id, mem.namespace_id)
                summaries.append(_attach_review_hints(summary, mem, ctx.conn))
            stamp_capabilities(ctx, summaries)

            payload: dict = {"ok": True, "count": len(results), "memories": summaries}
            if len(ns_names) == 1:
                payload["namespace"] = ns_names[0]
            else:
                payload["namespaces"] = ns_names
                payload["duplicates_removed"] = loaded_total - len(results)
            mail = unread_note(ctx)
            if mail is not None:
                payload["board"] = mail
            return payload
        except Exception as exc:
            logger.exception("memory_context failed")
            return _err(f"memory_context failed: {exc}")
