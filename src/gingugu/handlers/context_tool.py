"""Session-start tool handler: memory_context.

Loads each requested namespace, merges the loads, serves each namespace's
resume note in its own ``resume`` field, and fits the payload to ``max_chars``.
Split from ``recall.py`` to keep both modules under the line limit.

The handler wraps its work in try/except and returns a structured dict - the
MCP server must never crash the client flow.
"""

from __future__ import annotations

import logging

from .. import context as context_mod
from .. import grants
from ..context_resume import find_resumes
from ..models import Memory
from . import ServerContext
from .board import unread_note
from .capability_view import stamp_capabilities
from .context_budget import DEFAULT_MAX_CHARS, fit_payload
from .context_merge import merge_namespace_context
from .helpers import (
    _attach_review_hints,
    _err,
    _split_csv,
    _spread_activation,
)
from .summaries import _memory_summary, _summarizer

logger = logging.getLogger(__name__)


def _default_context_names(ctx: ServerContext) -> list[str]:
    """What an omitted ``namespace`` loads: the configured one, or under a
    scoped token whose grant does not cover it, every namespace it can read."""
    try:
        return [ctx.namespaces.resolve_name(None)]
    except grants.AccessDenied:
        return [ns.name for ns in ctx.namespaces.list()]


def _resume_field(
    ctx: ServerContext,
    ns_names: list[str],
    heads_by_ns: dict[str, str],
    ns_name_by_id: dict[str, str],
) -> dict[str, dict]:
    """Full (never compact) resume memory per loaded namespace that has one."""
    wanted = set(ns_names)
    out: dict[str, dict] = {}
    for ns_id, head_id in heads_by_ns.items():
        name = ns_name_by_id.get(ns_id, ns_id)
        if name not in wanted:
            continue
        # record_access=False: like the rest of a context load, not a real access.
        mem = ctx.store.get(head_id, record_access=False)
        if mem is None:
            continue
        entry = _memory_summary(mem)
        entry["namespace"] = name
        out[name] = entry
    return out


def register(mcp, ctx: ServerContext) -> None:
    @mcp.tool()
    def memory_context(
        namespace: str | None = None,
        task_hint: str | None = None,
        limit: int | None = None,
        compact: bool = False,
        explain: bool = False,
        max_chars: int | None = None,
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

        ``resume`` maps each loaded namespace to its current resume note (a
        memory tagged both ``resume`` and ``start-here``, resolved to the newest
        head of its supersedes chain), served in full even under ``compact``.
        It is always present ({} when none), and resume notes never appear in
        ``memories``.

        ``max_chars`` (default 40,000) bounds the whole JSON payload. When it
        does not fit, ``namespace_id`` is dropped from each memory, then tags
        are capped at 5, then ranked memories are dropped from the end; pins and
        ``resume`` are never trimmed. ``truncated`` ({dropped, fields,
        tags_capped_at}) reports what was cut. ``over_budget`` ({max_chars,
        pinned_chars, resume_chars}) appears when pins and resume alone exceed
        the budget; only they are returned then.

        ``explain=True`` adds a ``score_breakdown`` to each memory: the weighted
        terms ``score`` is the sum of, plus ``type_boost`` where the
        architecture/decision boost applied. It is the way to see which bucket a
        memory came from: the recency and cross-namespace buckets are scored
        with a synthetic relevance, so a constant relevance term across several
        hits means they were selected for recency or reach, not for matching the
        task hint. Pinned memories carry no breakdown: they never entered the
        ranking at all."""
        try:
            budget = DEFAULT_MAX_CHARS if max_chars is None else max_chars
            if budget <= 0:
                return _err("max_chars must be a positive integer")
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
            ns_ids: list[str] = []
            for name in ns_names:
                # Session start in a fresh workspace is the one read that should
                # bootstrap its namespace, so get_or_create is intentional here.
                ns = ctx.namespaces.get_or_create(name)
                ns_ids.append(ns.id)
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
            duplicates_removed = loaded_total - len(results)
            # Resume notes are served by identity in ``resume``; ranked, they
            # would each burn a slot (measured: older ones crowd the top).
            heads_by_ns, resume_ids = find_resumes(ctx.conn, ns_ids)
            results = [m for m in results if m.id not in resume_ids]
            ctx.store.load_tags(results)

            ns_name_by_id = {n.id: n.name for n in ctx.namespaces.list()}
            summarize = _summarizer(compact=compact, explain=explain)
            summaries = []
            for mem in results:
                summary = summarize(mem)
                summary["namespace"] = ns_name_by_id.get(mem.namespace_id, mem.namespace_id)
                summaries.append(_attach_review_hints(summary, mem, ctx.conn))
            stamp_capabilities(ctx, summaries)

            resume = _resume_field(ctx, ns_names, heads_by_ns, ns_name_by_id)
            payload: dict = {
                "ok": True,
                "count": len(results),
                "memories": summaries,
                "resume": resume,
            }
            if len(ns_names) == 1:
                payload["namespace"] = ns_names[0]
            else:
                payload["namespaces"] = ns_names
                payload["duplicates_removed"] = duplicates_removed
            mail = unread_note(ctx)
            if mail is not None:
                payload["board"] = mail
            # Pins bypass ranking and so carry no score; they are never dropped.
            fitted = fit_payload(payload, [m.score is None for m in results], budget)
            # Side effects follow the trim: the query log is what the benchmarks
            # mine, so it must record what the client actually received.
            seed_ids = [m["id"] for m in fitted["memories"]]
            # A context load is a protocol-driven read, not a real access:
            # refresh the dormancy clock only (no access_count bump, no
            # access_log row) so session-start loads don't inflate ranking.
            ctx.store.touch_many(seed_ids)
            ctx.store.log_query("context", task_hint, seed_ids, ns_names)
            # Spreading activation: surfacing context wakes the related cluster.
            _spread_activation(ctx, seed_ids)
            return fitted
        except Exception as exc:
            logger.exception("memory_context failed")
            return _err(f"memory_context failed: {exc}")
