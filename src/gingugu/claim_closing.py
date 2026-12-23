"""When an open claim is closed: by hand, or by what the brain already holds.

Reconciling used to be a chore. Measured on a 6,354-memory brain, 284 of 340
open claims had been closed by hand, and for 211 of those the brain already held
the answer: a memory recording the outcome, or a newer version of the same note.

So closing is READ, never written. ``closed_sql`` is the one definition every
consumer uses, and because nothing is stored, correcting, deprecating or
deleting the memory that settled a claim reopens it on the next read. A
closure recorded by hand (``resolved_at``) stays a separate, durable fact.

Two rules bound it, both on the side of leaving a claim open:

- The outcome must sit in the claim's own namespace, for the reason
  ``claim_queries`` gives: a bare-ref mis-key must not reach across.
- It must have been stated no earlier than the claim. "PR #10 open again"
  after "PR #10 closed" is a reopening or a mistake, and a person decides which.
  Both dates are the claim rows' ``created_at``: when that text first said so,
  which no later edit of the memory moves (``claim_sync.sync_claims``).

A superseded memory still counts as an outcome: "PR #10 merged" stays true when a
newer session note replaces the one that said it.
"""

from __future__ import annotations


def outcome_sql(claim: str, mem: str) -> str:
    """SELECT of other live memories recording ``claim``'s ref as resolved.

    Aliases ``o`` and ``om``, left open so a caller can narrow it further.
    """
    return (
        "SELECT 1 FROM memory_claims o JOIN memories om ON om.id = o.memory_id "
        f"WHERE o.kind = {claim}.kind AND o.ref = {claim}.ref AND o.state = 'resolved' "
        f"AND o.memory_id != {claim}.memory_id AND om.namespace_id = {mem}.namespace_id "
        "AND om.confidence != 'deprecated'"
    )


def self_closed_sql(claim: str, mem: str, *, ignoring: str = "") -> str:
    """SQL condition: what the brain holds settles the claim.

    ``ignoring`` is an SQL expression for a memory id to leave out, for asking
    whether a claim was already closed before that memory was written.
    """
    # Local import: supersession -> search_common -> claim_queries -> here.
    from .supersession import superseded_clause

    outcome = f"{outcome_sql(claim, mem)} AND o.created_at >= {claim}.created_at"
    if ignoring:
        outcome += f" AND om.id != {ignoring}"
    return f"(EXISTS ({outcome}) OR {superseded_clause(mem)})"


def closed_sql(claim: str, mem: str) -> str:
    """SQL condition: the claim is closed, by hand or by what the brain holds."""
    return f"({claim}.resolved_at IS NOT NULL OR {self_closed_sql(claim, mem)})"
