"""Which memory is a namespace's resume note.

Measured on 339 real session starts: the resume note landed in the top 3 of the
ranked list 1.8% of the time. Ranking cannot find it (its text rarely matches
the task hint), so ``memory_context`` serves it by identity instead.
"""

from __future__ import annotations

import sqlite3

from .supersession import resolve_heads

# A memory is a resume note when it carries ALL of these. ``resume`` alone also
# tags job-search resumes, rules about resumes and reflections; session-end
# notes add ``start-here``.
RESUME_TAGS = ("resume", "start-here")


def _candidate_ids(conn: sqlite3.Connection, namespace_ids: list[str]) -> list[str]:
    marks = ",".join("?" * len(RESUME_TAGS))
    ns_marks = ",".join("?" * len(namespace_ids))
    rows = conn.execute(
        f"SELECT m.id FROM memories m WHERE m.namespace_id IN ({ns_marks}) "
        "AND m.confidence != 'deprecated' AND "
        "(SELECT COUNT(DISTINCT t.name) FROM memory_tags mt JOIN tags t ON t.id = mt.tag_id "
        f"WHERE mt.memory_id = m.id AND t.name IN ({marks})) = {len(RESUME_TAGS)}",
        (*namespace_ids, *RESUME_TAGS),
    )
    return [r[0] for r in rows]


def find_resumes(
    conn: sqlite3.Connection, namespace_ids: list[str]
) -> tuple[dict[str, str], set[str]]:
    """Return ``({namespace_id: resume_head_id}, ids_to_keep_out_of_ranking)``.

    Each candidate resolves to the newest live head of its supersedes chain,
    because the head need not keep the tags (a later note that supersedes the
    tagged one is still the current resume). The newest head by ``created_at``
    wins per namespace. The second value holds every candidate and every served
    head, so older resume notes cannot take a ranked slot either.
    """
    # Heads never leave their namespace (supersession requires the same one), so
    # scoping candidates to the loaded namespaces cannot miss a head.
    ids = _candidate_ids(conn, namespace_ids)
    if not ids:
        return {}, set()
    heads = resolve_heads(conn, ids)
    head_ids = list(dict.fromkeys(heads.get(i, i) for i in ids))
    best: dict[str, tuple[str, str]] = {}
    for hid in head_ids:
        row = conn.execute(
            "SELECT namespace_id, created_at FROM memories WHERE id = ?", (hid,)
        ).fetchone()
        if row is None:
            continue
        ns_id, created = row[0], row[1]
        if ns_id not in best or created > best[ns_id][1]:
            best[ns_id] = (hid, created)
    return {ns: hid for ns, (hid, _) in best.items()}, set(ids) | set(head_ids)
