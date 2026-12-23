"""``memory_update``: edit an existing memory's fields, tags, claims and pin.
Split from ``memory.py`` (store) to keep each module under the line limit.
Returns a structured dict and never raises into the MCP loop."""

from __future__ import annotations

import logging

from ..models import Confidence, MemoryType, Provenance
from . import ServerContext
from .capability_view import summary_with_capability, write_error
from .choices import parse_choice, parse_clearable
from .helpers import _check_pin_budget, _coerce_metadata, _err, _split_csv
from .hints import add_update_hints
from .review_update import review_metadata

logger = logging.getLogger(__name__)


def register(mcp, ctx: ServerContext) -> None:
    @mcp.tool()
    def memory_update(
        memory_id: str,
        title: str | None = None,
        content: str | None = None,
        type: str | None = None,
        confidence: str | None = None,
        metadata: str | dict | None = None,
        tags: str | None = None,
        resolve_claims: str | None = None,
        relation_check: bool = True,
        pinned: bool | None = None,
        provenance: str | None = None,
        about: str | None = None,
        review: str | None = None,
    ) -> dict:
        """Update one or more fields of an existing memory. Use to correct outdated
        information, promote confidence after confirming an inference, retype a
        misfiled memory, or add/replace tags. Do not create a new memory when the
        right action is to update an existing one — find the id first with
        memory_recall.

        All fields are optional; only provided fields are changed. ``tags``
        (comma-separated) replaces the full tag set when provided — omit to leave tags
        unchanged. Pass ``metadata=""`` to clear metadata; omit to leave it unchanged.

        ``type`` retypes the memory (same values as memory_store). Retyping is the
        right fix when a memory was filed under the wrong kind — e.g. durable
        reference material saved as ``workflow`` picks up point-in-time review
        hints, because ``pattern``/``preference`` are the types exempt from them.
        Retyping does not re-embed: the vector derives from title + about + content.
        Capability validation applies to the FINAL state, so retyping to or from
        ``capability`` must bring or clear the ``metadata.capability`` block.

        ``provenance`` and ``about`` declare how the claim was reached and what it
        is for (see memory_store); pass ``""`` to clear either. Neither touches
        ``last_confirmed``: declaring them is not re-checking the claim.

        ``resolve_claims`` reconciles a stale state claim WITHOUT EDITING THE
        PROSE — comma-separated refs (e.g. "gingugu#10"), or "all" for every
        open claim on this memory. Use it when the text is accurate history: a
        session log that said "PR #10 open" was correct on the day it was
        written, and rewriting it to stay current destroys the record. The
        memory body is left byte-identical; only the claim's resolution is
        recorded. Reach for ``content`` instead only when the memory asserts
        something that was never true.

        "all" means every OPEN claim, never an ``unverified`` one. An unverified
        ref is one the prose names without saying what became of it, so sweeping
        it under "all" would record that you checked something you did not. Name
        such a ref explicitly to resolve it — that path works and is the honest
        way to say "I looked, and it merged".

        When ``relation_check`` is True (default) and ``title`` or ``content`` was
        provided, the response includes a ``suggested_relations`` list of up to 3
        not-already-linked memories worth examining for a relationship - same
        semantics as ``memory_store``: overlap is how they were found, and only a
        directional fact (supersedes / contradicts / caused_by / parent_of /
        child_of) justifies an edge. Tag-only or confidence-only updates skip the
        check since the matching surface didn't change. Entries are compact
        (title + a ~200-char ``summary``) and carry ``similarity`` + ``basis``,
        as in ``memory_store``; an empty list means nothing was close enough to
        be worth your time.

        ``pinned`` marks a memory as ALWAYS loaded by memory_context for its
        namespace, ahead of and exempt from ranking, in addition to ``limit``.
        Reserve it for the few rules that would cause real damage if missed —
        the ones you would want in front of you before touching anything, not
        merely useful or frequently relevant material. Ranking already handles
        "relevant"; a pin is for "inviolable". Capped per namespace (currently
        20): pinning is a budget, so spending it on a merely-handy memory
        crowds out a rule that governs behaviour. Pass ``pinned=False`` to
        unpin. Pinning does not touch ``last_confirmed`` — it is a retrieval
        decision, not a claim that the content is still true.

        ``review="history"`` records that you read this memory and judged it
        accurate history (a narrated wait, or a ref the claims ledger cannot
        settle). It silences gated review hints only, shows as ``reviewed`` on
        reads, is voided by a content edit, never inferred; ``""`` clears it."""
        try:
            coerced = _coerce_metadata(metadata)
            existing = ctx.store.get(memory_id, record_access=False)
            try:
                conf = parse_choice(Confidence, confidence, "confidence")
                mem_type = parse_choice(MemoryType, type, "type")
                prov = parse_clearable(Provenance, provenance, "provenance")
                coerced = review_metadata(ctx, existing, review, content, coerced)
            except ValueError as e:
                return _err(str(e))
            if existing and (cap_error := write_error(existing, mem_type, metadata, coerced)):
                return _err(cap_error)
            if pinned:
                refused = _check_pin_budget(ctx, memory_id)
                if refused is not None:
                    return refused
            mem = ctx.store.update(
                memory_id,
                title=title,
                content=content,
                type=mem_type,
                confidence=conf,
                metadata=coerced,
                pinned=pinned,
                provenance=prov,
                about=about,
            )
            if mem is None:
                return _err(f"memory {memory_id!r} not found")
            if tags is not None:
                ctx.store.set_tags(memory_id, _split_csv(tags))
            mem.tags = ctx.store.get_tags(memory_id)
            ctx.store.log_act("update", [mem.id])
            response: dict = {"ok": True, "memory": summary_with_capability(ctx, mem)}
            if resolve_claims is not None:
                response["resolved_claims"] = ctx.store.resolve_claims(
                    memory_id, _split_csv(resolve_claims)
                )
            add_update_hints(
                ctx, response, mem, title=title, content=content, relation_check=relation_check
            )
            return response
        except Exception as exc:
            logger.exception("memory_update failed")
            return _err(f"memory_update failed: {exc}")
