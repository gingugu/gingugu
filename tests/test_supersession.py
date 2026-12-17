"""supersession.resolve_heads: follow ``supersedes`` edges from a memory to its live head.

An edge ``A supersedes B`` is stored as source=A, target=B: A is the newer version.
Resolving B walks target -> source until no newer live version is left. Bench v2
measured why this matters: on 200 latest-state questions some version of the chain
ranked first 118 times, the head only 10 times.

Rules pinned here:
- an edge is followed only when the superseder is not deprecated, lives in the
  same namespace, and is not older than what it supersedes (misdirected edges exist);
- a chain resolves transitively to its end;
- a fork (two live superseders) resolves to the newest head, then the higher id;
- cycles terminate;
- a memory with no followable superseder is absent from the result.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from gingugu.models import Confidence, MemoryType, RelationType
from gingugu.namespaces import NamespaceManager
from gingugu.relations import RelationManager
from gingugu.storage import MemoryStore
from gingugu.supersession import resolve_heads


def _mem(store: MemoryStore, ns_id: str, title: str, *, days_ago: int, **kw) -> str:
    mem = store.create(
        namespace_id=ns_id, type=MemoryType.WORKFLOW, title=title, content=f"{title} body", **kw
    )
    stamp = (datetime.now(UTC) - timedelta(days=days_ago)).isoformat()
    store.conn.execute("UPDATE memories SET created_at = ? WHERE id = ?", (stamp, mem.id))
    store.conn.commit()
    return mem.id


def _sup(relations: RelationManager, new: str, old: str) -> None:
    relations.relate(source_id=new, target_id=old, relation_type=RelationType.SUPERSEDES)


def test_unsuperseded_memory_is_absent(store, namespaces: NamespaceManager, relations) -> None:
    ns = namespaces.get_or_create("p").id
    a = _mem(store, ns, "lonely", days_ago=1)
    assert resolve_heads(store.conn, [a]) == {}


def test_empty_input_makes_empty_map(store) -> None:
    assert resolve_heads(store.conn, []) == {}


def test_direct_superseder_is_the_head(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    old = _mem(store, ns, "v1", days_ago=3)
    new = _mem(store, ns, "v2", days_ago=1)
    _sup(relations, new, old)
    assert resolve_heads(store.conn, [old, new]) == {old: new}


def test_chain_resolves_transitively_to_its_end(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    v1 = _mem(store, ns, "v1", days_ago=4)
    v2 = _mem(store, ns, "v2", days_ago=3)
    v3 = _mem(store, ns, "v3", days_ago=2)
    v4 = _mem(store, ns, "v4", days_ago=1)
    _sup(relations, v2, v1)
    _sup(relations, v3, v2)
    _sup(relations, v4, v3)
    assert resolve_heads(store.conn, [v1, v3]) == {v1: v4, v3: v4}


def test_fork_resolves_to_the_newest_head(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    old = _mem(store, ns, "old", days_ago=5)
    older_head = _mem(store, ns, "branch a", days_ago=3)
    newer_head = _mem(store, ns, "branch b", days_ago=1)
    _sup(relations, older_head, old)
    _sup(relations, newer_head, old)
    assert resolve_heads(store.conn, [old]) == {old: newer_head}


def test_fork_tie_on_created_at_breaks_on_higher_id(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    old = _mem(store, ns, "old", days_ago=5)
    a = _mem(store, ns, "a", days_ago=1)
    b = _mem(store, ns, "b", days_ago=1)
    stamp = store.conn.execute("SELECT created_at FROM memories WHERE id = ?", (a,)).fetchone()[0]
    store.conn.execute("UPDATE memories SET created_at = ? WHERE id = ?", (stamp, b))
    store.conn.commit()
    _sup(relations, a, old)
    _sup(relations, b, old)
    assert resolve_heads(store.conn, [old]) == {old: max(a, b)}


def test_fork_of_chains_picks_the_newest_end(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    root = _mem(store, ns, "root", days_ago=9)
    left = _mem(store, ns, "left", days_ago=8)
    left_end = _mem(store, ns, "left end", days_ago=2)
    right = _mem(store, ns, "right", days_ago=7)
    _sup(relations, left, root)
    _sup(relations, left_end, left)
    _sup(relations, right, root)
    assert resolve_heads(store.conn, [root]) == {root: left_end}


def test_deprecated_superseder_is_not_followed(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    old = _mem(store, ns, "v1", days_ago=3)
    dead = _mem(store, ns, "v2 retracted", days_ago=1, confidence=Confidence.DEPRECATED)
    _sup(relations, dead, old)
    assert resolve_heads(store.conn, [old]) == {}


def test_chain_stops_before_a_deprecated_link(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    v1 = _mem(store, ns, "v1", days_ago=4)
    v2 = _mem(store, ns, "v2", days_ago=3)
    v3 = _mem(store, ns, "v3 retracted", days_ago=1, confidence=Confidence.DEPRECATED)
    _sup(relations, v2, v1)
    _sup(relations, v3, v2)
    assert resolve_heads(store.conn, [v1]) == {v1: v2}


def test_cross_namespace_superseder_is_not_followed(store, namespaces, relations) -> None:
    a = namespaces.get_or_create("a").id
    b = namespaces.get_or_create("b").id
    old = _mem(store, a, "v1", days_ago=3)
    elsewhere = _mem(store, b, "v2 in another namespace", days_ago=1)
    _sup(relations, elsewhere, old)
    assert resolve_heads(store.conn, [old]) == {}


def test_misdirected_edge_older_superseder_is_not_followed(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    newer = _mem(store, ns, "written later", days_ago=1)
    older = _mem(store, ns, "written first", days_ago=5)
    _sup(relations, older, newer)  # claims the older one supersedes the newer
    assert resolve_heads(store.conn, [newer]) == {}


def test_cycle_terminates(store, namespaces, relations) -> None:
    ns = namespaces.get_or_create("p").id
    a = _mem(store, ns, "a", days_ago=2)
    b = _mem(store, ns, "b", days_ago=2)
    stamp = store.conn.execute("SELECT created_at FROM memories WHERE id = ?", (a,)).fetchone()[0]
    store.conn.execute("UPDATE memories SET created_at = ? WHERE id = ?", (stamp, b))
    store.conn.commit()
    _sup(relations, a, b)
    _sup(relations, b, a)
    out = resolve_heads(store.conn, [a, b])  # must return, whatever it decides
    assert set(out) <= {a, b}
    assert set(out.values()) <= {a, b}


def test_unknown_ids_are_ignored(store) -> None:
    assert resolve_heads(store.conn, ["no-such-memory"]) == {}


def test_superseder_lookup_drives_from_the_relations_target_index(store) -> None:
    """Without ANALYZE stats SQLite picked `memories` first and scanned a whole
    namespace per id (568 ms vs 1.4 ms per 200-id hop). Pin the plan."""
    from gingugu.supersession import SUPERSEDERS_SQL

    plan = store.conn.execute(
        "EXPLAIN QUERY PLAN " + SUPERSEDERS_SQL.format(marks="?, ?"), ["a", "b"]
    ).fetchall()
    first = plan[0][-1]
    assert "idx_relations_target" in first, [row[-1] for row in plan]
