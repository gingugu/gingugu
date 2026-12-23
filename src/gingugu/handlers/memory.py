"""``memory_store``. Edits live in ``update.py``, reads in ``recall.py``,
``memory_forget`` in ``forget.py``, promotion in ``promote.py``. Every handler
returns a structured dict and never raises into the MCP loop."""

from __future__ import annotations

import logging

from .. import capability, promotion
from ..models import Confidence, MemoryType, Provenance
from . import ServerContext
from .capability_view import summary_with_capability
from .choices import parse_choice
from .helpers import _coerce_metadata, _err, _split_csv
from .hints import find_similar, suggest_relations
from .promote import store_promoted
from .resume_store import (
    current_head,
    half_tagged_warning,
    supersede_previous,
    with_resume_tags,
)

logger = logging.getLogger(__name__)


def register(mcp, ctx: ServerContext) -> None:
    @mcp.tool()
    def memory_store(
        content: str,
        title: str,
        type: str,
        namespace: str | None = None,
        tags: str | None = None,
        confidence: str = "inferred",
        source: str | None = None,
        metadata: str | dict | None = None,
        provenance: str | None = None,
        about: str | None = None,
        dedupe_check: bool = True,
        relation_check: bool = True,
        resume: bool = False,
    ) -> dict:
        """Store a new memory in the knowledge base. Use to capture anything worth
        remembering across sessions: decisions, bugs, patterns, architecture choices,
        preferences, facts, workflows, or context. Do not use for ephemeral or
        session-only notes.

        ``type`` must be one of: fact, decision, pattern, bug, architecture, preference,
        workflow, context, capability. ``confidence`` is one of: verified (confirmed true), inferred
        (assumed, not yet confirmed), stale (outdated), deprecated (no longer valid) —
        defaults to "inferred". ``tags`` is comma-separated. ``namespace`` scopes the
        memory to a project or domain; omit to use the configured default namespace.
        ``source`` records what generated this memory (e.g. a file path or tool name).
        ``metadata`` is an optional free-form JSON string for extra structured data.

        ``capability`` records that a thing EXISTS and how to run it, where a
        ``workflow`` says how to do it by hand. It requires
        ``metadata={"capability": {"run": "...", "path": "..."}}`` (``run``
        required; a relative ``path`` resolves against the namespace's repo
        path). Reads report whether ``path`` still ``exists``.

        ``provenance`` declares how you came to believe this: user-asserted (the
        user said so), measured (a command or test showed it), file-derived (read
        from code or docs), or self-concluded (your own inference or opinion).
        Declare it honestly - self-concluded is how a stored opinion arrives
        visibly contestable instead of reading as settled fact. Any other value
        is rejected. ``about`` says what this memory is FOR, in the user's words
        for the thing rather than the words of what was done ("claude code
        bootstrapping", not "init writes hook blocks"). It is searchable.

        ``resume=True`` stores the namespace's session-end resume note - the one
        ``memory_context`` serves in its ``resume`` field. It adds the ``resume``
        and ``start-here`` tags and relates the note **supersedes** the current
        resume; the response's ``resume`` names it (``{"supersedes": id|null}``).
        A note tagged ``resume`` without ``start-here`` is never served: its
        response carries a ``resume_warning`` saying so.

        When ``dedupe_check`` is True (default), the response includes a
        ``similar_memories`` list of up to 3 existing memories in the same
        namespace whose content/title overlap strongly with this one — a
        non-blocking hint so the caller can choose to update/relate/consolidate
        instead of accumulating near-duplicates. Disable for bulk imports.
        **Usually EMPTY, and that is the signal working.** Each hit carries
        ``similarity`` (0-1) and its ``basis``: ``cosine`` over embeddings, or
        ``lexical`` token overlap when they are unavailable. Unlike a search
        relevance it has magnitude and is comparable between calls - it says
        how close the two texts are, not how this candidate ranked.

        When ``relation_check`` is True (default), the response also includes a
        ``suggested_relations`` list of up to 3 not-already-linked memories worth
        EXAMINING for a relationship. Topical overlap is only how they were
        found; it is not itself a reason to link. Ask whether one of them is the
        memory this one *supersedes*, *contradicts*, was *caused_by*, or belongs
        under - and if the honest answer is "they are just both about the same
        area", link nothing. Search already surfaces topical neighbours, so a
        `related_to` edge that says only "these are similar" adds no retrieval
        signal and competes with the directional edges that do. Same gate as
        above, set softer; ``similar_memories`` are merge candidates instead.

        Both hint lists are COMPACT: title plus a ~200-char ``summary``, never
        full bodies. They are enough to decide whether to merge, link, or move
        on; call ``memory_recall`` when a candidate warrants a closer look.
        Both carry ``similarity`` + ``basis``, never a search ``score``: these
        lists are not a ranking of the corpus, they are a measurement against
        what you just wrote.

        The response may also carry ``contradicted_memories``: older memories
        whose state claim THIS memory just resolved. Recording "PR #10 merged"
        closes the claim of every older memory in this namespace still
        asserting "PR #10 open".
        Each entry gives that memory's ``id``, ``title``, the ``ref``, what it
        ``asserts``, both sides' evidence, and ``closed`` (false when this outcome is the older
        statement or this memory is deprecated).

        No follow-up is needed: the older text was right when written, and its
        claim reopens if this memory is corrected or forgotten. Check that the
        ``ref`` is the PR you meant."""
        try:
            try:
                mem_type = parse_choice(MemoryType, type, "type")
                conf = parse_choice(Confidence, confidence, "confidence")
                prov = parse_choice(Provenance, provenance, "provenance")
            except ValueError as e:
                return _err(str(e))

            if namespace is not None and "," in namespace:
                # get_or_create would mint a junk namespace literally named
                # "a,b" — fail fast instead of storing into it.
                return _err(
                    f"memory_store takes a single namespace, got {namespace!r}; "
                    "comma-separated lists are only supported by memory_context, "
                    "memory_recall, and memory_search"
                )
            coerced = _coerce_metadata(metadata)
            if cap_error := capability.check(mem_type.value, coerced):
                return _err(cap_error)
            ns_name = ctx.namespaces.resolve_name(namespace)
            ns = ctx.namespaces.get_or_create(ns_name)
            if promotion.source_of(coerced):  # a promotion: matched on its source id
                kw = dict(title=title, content=content, about=about, meta=coerced, prov=prov)
                kw.update(mem_type=mem_type, conf=conf, tags=_split_csv(tags))
                return store_promoted(ctx, ns, **kw)
            tag_list = with_resume_tags(_split_csv(tags)) if resume else _split_csv(tags)
            previous = current_head(ctx.conn, ns.id) if resume else None
            similar = (
                find_similar(ctx, namespace_id=ns.id, title=title, content=content)
                if dedupe_check
                else []
            )
            mem = ctx.store.create(
                namespace_id=ns.id,
                type=mem_type,
                title=title,
                content=content,
                confidence=conf,
                source=source,
                metadata=coerced,
                tags=tag_list,
                provenance=prov,
                about=about,
            )
            relations = (
                suggest_relations(
                    ctx,
                    memory_id=mem.id,
                    namespace_id=ns.id,
                    title=title,
                    content=content,
                    exclude_ids={s["id"] for s in similar},
                )
                if relation_check
                else []
            )
            response = {
                "ok": True,
                "memory": summary_with_capability(ctx, mem),
                "namespace": ns_name,
                "similar_memories": similar,
                "suggested_relations": relations,
            }
            if resume:
                response["resume"] = supersede_previous(ctx.conn, mem.id, previous)
            elif warning := half_tagged_warning(mem.tags):
                response["resume_warning"] = warning
            contradicted = ctx.store.contradicted_memories(mem)
            if contradicted:
                response["contradicted_memories"] = contradicted
            return response
        except Exception as exc:  # never crash the MCP loop
            logger.exception("memory_store failed")
            return _err(f"memory_store failed: {exc}")
