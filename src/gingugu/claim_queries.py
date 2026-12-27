"""Read-side queries over ``memory_claims`` — enumeration, filtering, stats.

Split from ``claim_sync`` (which owns the write path) for two reasons: that
module was past the repo's size limit, and the SQL here has a second consumer.
The contradiction predicate is not a stats-only concept — ``memory_search``
filters on the same condition — and two hand-written copies of a correlated
subquery is how they drift.

**Enumeration is the point.** The first version of this reported ``open: 5``
and then handed back a sample containing only the *contradicted* subset, so a
namespace could truthfully report five open claims and give the caller no way
to learn which five. Reconciling meant dropping to raw SQL against the live
database — which defeats the purpose of a memory server. ``sample`` now
enumerates every open claim, contradicted ones first, because the whole reason
claims are extracted is to be worked through and closed out.

**Contradiction stays inside one namespace.** ``claims.py`` keys a bare
"PR #12" off the namespace's default repo, so matching across namespaces would
pair two different repos' PR #12 and report a contradiction that does not
exist. A cross-namespace contradiction is therefore invisible here, on purpose:
a missed one is silent, a fabricated one teaches the reader to ignore the
metric. See the ``claims`` module docstring for the same argument applied to
extraction.
"""

from __future__ import annotations

import sqlite3

from .claim_closing import closed_sql, outcome_sql, self_closed_sql

# Mirrors the review-sample caps in stats.py: report the full count always,
# and let a sweep raise the sample to enumerate the whole backlog.
_SAMPLE_LIMIT = 5
_SAMPLE_MAX = 100

CLAIM_FILTERS = ("open", "contradicted", "unverified")

# The state each filter mode selects on. ``contradicted`` narrows ``open``
# rather than naming a state of its own.
_FILTER_STATE = {"open": "open", "contradicted": "open", "unverified": "unverified"}


def claim_filter(alias: str, mode: str) -> str:
    """WHERE fragment keeping memories that carry claims in ``mode``'s state.

    Takes no parameters — the states are literals from ``_FILTER_STATE``, never
    caller text, and ``alias`` names a table already in the caller's FROM. That
    keeps it composable with the FTS5 join, the embeddings join, and a plain
    table scan alike.

    ``unverified`` selects a disjoint set from ``open``: the two states never
    overlap, so a sweep of one cannot silently include the other.
    """
    state = _FILTER_STATE[mode]
    inner = (
        f"SELECT 1 FROM memory_claims c WHERE c.memory_id = {alias}.id "
        f"AND c.state = '{state}' AND "
    )
    # Only an open claim closes by itself; an unverified ref asserts nothing.
    inner += "c.resolved_at IS NULL" if state == "unverified" else f"NOT {closed_sql('c', alias)}"
    if mode == "contradicted":
        inner += f" AND EXISTS ({outcome_sql('c', alias)})"
    return f"EXISTS ({inner})"


def claim_stats(
    conn: sqlite3.Connection,
    *,
    namespace_id: str | None = None,
    sample_limit: int | None = None,
) -> dict:
    """State-claim health, and the full reconciliation backlog.

    ``sample`` enumerates open claims — contradicted first, then oldest — each
    row carrying ``contradicted`` so the caller can tell the two apart without
    a second query. Raise ``memory_stats(review_limit=...)`` to list the whole
    backlog (max 100), then ``memory_search(ids=...)`` or
    ``memory_search(claims="open")`` to pull the bodies, then
    ``memory_update(resolve_claims=...)`` to close them out without touching a
    single character of prose.

    Two counts, deliberately: ``open`` is every unresolved open claim, while
    ``open_actionable`` excludes those on deprecated memories — which is what
    ``sample`` lists. Without the second number a caller comparing ``open`` to
    ``len(sample)`` finds a gap and no explanation for it.

    ``self_closed`` counts the open claims the brain settled without help (see
    ``claim_closing``); they are in none of the other counts.

    ``contradicted`` is the subset that needs a person: another memory recorded
    the ref resolved BEFORE this one said open, so it was reopened or one of the
    two is wrong.

    ``unverified`` is reported alongside but is NOT part of that backlog and is
    deliberately absent from ``sample``: those refs assert nothing, so listing
    them next to open claims would present history as work. Enumerate them with
    ``memory_search(claims="unverified")`` instead.
    """
    limit = _SAMPLE_LIMIT if sample_limit is None else sample_limit
    limit = max(1, min(limit, _SAMPLE_MAX))
    and_ns = " AND m.namespace_id = ?" if namespace_id else ""
    ns_params: tuple = (namespace_id,) if namespace_id else ()

    self_closed = self_closed_sql("c", "m")
    by_state = {
        row["state"]: row["n"]
        for row in conn.execute(
            "SELECT c.state, COUNT(*) AS n FROM memory_claims c "
            "JOIN memories m ON m.id = c.memory_id "
            "WHERE c.resolved_at IS NULL "
            f"AND NOT (c.state = 'open' AND {self_closed}){and_ns} GROUP BY c.state",
            ns_params,
        )
    }
    closed_count = conn.execute(
        "SELECT COUNT(*) FROM memory_claims c JOIN memories m ON m.id = c.memory_id "
        f"WHERE c.state = 'open' AND c.resolved_at IS NULL AND {self_closed}{and_ns}",
        ns_params,
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT DISTINCT c.memory_id AS id, m.title AS title, c.ref AS ref, "
        f"EXISTS ({outcome_sql('c', 'm')}) AS contradicted "
        "FROM memory_claims c JOIN memories m ON m.id = c.memory_id "
        f"WHERE c.state = 'open' AND NOT {closed_sql('c', 'm')} "
        f"AND m.confidence != 'deprecated'{and_ns} "
        "ORDER BY contradicted DESC, m.created_at",
        ns_params,
    ).fetchall()
    return {
        "open": by_state.get("open", 0),
        "open_actionable": len(rows),
        "self_closed": closed_count,
        "resolved": by_state.get("resolved", 0),
        "unverified": by_state.get("unverified", 0),
        "contradicted": sum(1 for row in rows if row["contradicted"]),
        "sample": [
            {
                "id": row["id"],
                "title": row["title"],
                "ref": row["ref"],
                "contradicted": bool(row["contradicted"]),
            }
            for row in rows[:limit]
        ],
    }


def settled_ref_numbers(
    conn: sqlite3.Connection, memory_ids: list[str] | None = None
) -> dict[str, frozenset[int]]:
    """PR/MR numbers each memory's ledger records as settled, keyed by memory id.

    Settled means the prose itself says resolved (``state = 'resolved'``) or the
    claim is closed, by hand or by itself (``claim_closing.closed_sql``). A
    number counts only when EVERY claim the memory holds for it is settled - two
    repos' #47 in one memory must both be closed out. Feeds
    ``staleness.review_signals(settled_refs=)``.

    ``memory_ids=None`` reads the whole ledger, for the stats sweep that scores
    every memory anyway.
    """
    sql = (
        "SELECT c.memory_id, c.ref, (c.state = 'resolved' OR c.resolved_at IS NOT NULL "
        f"OR (c.state = 'open' AND {self_closed_sql('c', 'm')})) AS done "
        "FROM memory_claims c JOIN memories m ON m.id = c.memory_id"
    )
    if memory_ids is None:
        rows = conn.execute(sql).fetchall()
    else:
        rows = []
        for i in range(0, len(memory_ids), 500):
            chunk = memory_ids[i : i + 500]
            marks = ",".join("?" * len(chunk))
            rows += conn.execute(f"{sql} WHERE c.memory_id IN ({marks})", chunk).fetchall()
    done: dict[str, set[int]] = {}
    open_: dict[str, set[int]] = {}
    for memory_id, ref, is_done in rows:
        number = ref.rsplit("#", 1)[-1]
        if not number.isdigit():
            continue
        (done if is_done else open_).setdefault(memory_id, set()).add(int(number))
    return {mid: frozenset(nums - open_.get(mid, set())) for mid, nums in done.items()}
