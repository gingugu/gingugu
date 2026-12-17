"""Unit tests for the ``memory_context`` buckets themselves.

``build_context`` is covered for membership and position, but every one of those
assertions reaches the buckets through the quota machinery, which can fill a
slot from the backfill pool and mask a wrong ORDER BY underneath. These tests
call the bucket functions directly, so the ordering each bucket promises is
asserted at the only layer where it is actually decided.
"""

from __future__ import annotations

from collections.abc import Callable

from gingugu.context_buckets import cross_namespace_patterns, recently_active
from gingugu.models import Confidence, MemoryType
from gingugu.namespaces import NamespaceManager
from gingugu.storage import MemoryStore


def test_recently_active_orders_by_write_not_read(
    store: MemoryStore, namespaces: NamespaceManager, backdate: Callable[..., None]
) -> None:
    # The sort key guard. This bucket exists so a freshly-stored, never-read
    # memory survives the cut, so it must order by a WRITE timestamp. It used to
    # order by `last_accessed` - a read timestamp - which answered the opposite
    # question and let anything merely looked at outrank anything newly written.
    ns_id = namespaces.get_or_create("test-ns").id
    older = store.create(
        namespace_id=ns_id, type=MemoryType.FACT, title="older", content="written first"
    )
    newer = store.create(
        namespace_id=ns_id, type=MemoryType.FACT, title="newer", content="written second"
    )
    # `backdate` supplies the write order rather than the clock: consecutive
    # stores tie on a coarse one, and the tie is not what is under test here.
    backdate(older.id, newer.id)
    # Read the older one repeatedly. Reads move `last_accessed` and nothing else.
    for _ in range(20):
        store.record_accesses([older.id])
    rows = recently_active(store.conn, ns_id, limit=10)
    assert [m.id for m in rows] == [newer.id, older.id]


def test_recently_active_lifts_an_edited_memory(
    store: MemoryStore, namespaces: NamespaceManager, backdate: Callable[..., None]
) -> None:
    # The flip side: an edit IS a write, so it must re-surface the memory.
    # Without this the bucket would only ever track creation order.
    ns_id = namespaces.get_or_create("test-ns").id
    revised = store.create(
        namespace_id=ns_id, type=MemoryType.FACT, title="revised", content="first draft"
    )
    untouched = store.create(
        namespace_id=ns_id, type=MemoryType.FACT, title="untouched", content="left alone"
    )
    # `revised` is stamped as the OLDER of the two, so leading the bucket
    # afterwards can only be the edit's doing and not creation order surviving.
    backdate(revised.id, untouched.id)
    store.update(revised.id, content="rewritten with what we actually learned")
    rows = recently_active(store.conn, ns_id, limit=10)
    assert rows[0].id == revised.id


def test_recently_active_excludes_pinned_and_deprecated(
    store: MemoryStore, namespaces: NamespaceManager
) -> None:
    # Pins are served by their own tier and deprecated memories are not served
    # at all. Both are filtered in SQL, before LIMIT, so that a full pin tier
    # cannot starve this bucket by consuming its row budget.
    ns_id = namespaces.get_or_create("test-ns").id
    keeper = store.create(
        namespace_id=ns_id, type=MemoryType.FACT, title="keeper", content="ordinary"
    )
    pin = store.create(namespace_id=ns_id, type=MemoryType.FACT, title="pin", content="always")
    dead = store.create(namespace_id=ns_id, type=MemoryType.FACT, title="dead", content="gone")
    store.update(pin.id, pinned=True)
    store.update(dead.id, confidence=Confidence.DEPRECATED)
    rows = recently_active(store.conn, ns_id, limit=10)
    assert [m.id for m in rows] == [keeper.id]


def test_recently_active_scopes_to_its_namespace(
    store: MemoryStore, namespaces: NamespaceManager
) -> None:
    ns_id = namespaces.get_or_create("mine").id
    other_ns = namespaces.get_or_create("theirs").id
    mine = store.create(namespace_id=ns_id, type=MemoryType.FACT, title="mine", content="here")
    store.create(namespace_id=other_ns, type=MemoryType.FACT, title="theirs", content="elsewhere")
    rows = recently_active(store.conn, ns_id, limit=10)
    assert [m.id for m in rows] == [mine.id]


def _supersede(store: MemoryStore, new: str, old: str) -> None:
    from gingugu.models import RelationType
    from gingugu.relations import RelationManager

    RelationManager(store.conn).relate(
        source_id=new, target_id=old, relation_type=RelationType.SUPERSEDES
    )


def test_recently_active_skips_a_superseded_memory_even_when_freshly_edited(
    store: MemoryStore, namespaces: NamespaceManager, backdate: Callable[..., None]
) -> None:
    # The burial fix, recency side: an old version edited after it was
    # superseded tops updated_at, and must not take a slot from the current one.
    ns_id = namespaces.get_or_create("test-ns").id
    old = store.create(namespace_id=ns_id, type=MemoryType.FACT, title="v1", content="first")
    new = store.create(namespace_id=ns_id, type=MemoryType.FACT, title="v2", content="second")
    other = store.create(namespace_id=ns_id, type=MemoryType.FACT, title="x", content="other")
    backdate(old.id, new.id, other.id)
    _supersede(store, new.id, old.id)
    store.update(old.id, content="first, touched up later")  # newest write of all

    ids = [m.id for m in recently_active(store.conn, ns_id, limit=2)]
    assert old.id not in ids
    assert ids == [other.id, new.id]  # the bucket stays full


def test_recently_active_keeps_a_memory_whose_only_superseder_is_deprecated(
    store: MemoryStore, namespaces: NamespaceManager
) -> None:
    ns_id = namespaces.get_or_create("test-ns").id
    old = store.create(namespace_id=ns_id, type=MemoryType.FACT, title="v1", content="first")
    dead = store.create(
        namespace_id=ns_id,
        type=MemoryType.FACT,
        title="v2 retracted",
        content="second",
        confidence=Confidence.DEPRECATED,
    )
    _supersede(store, dead.id, old.id)
    assert old.id in [m.id for m in recently_active(store.conn, ns_id, limit=10)]


def test_cross_namespace_patterns_skips_a_superseded_pattern(
    store: MemoryStore, namespaces: NamespaceManager
) -> None:
    # The old version has the access history, so ordering by access_count
    # would hand it the slot over its replacement.
    here = namespaces.get_or_create("here").id
    there = namespaces.get_or_create("there").id

    def pattern(title: str):
        return store.create(
            namespace_id=there,
            type=MemoryType.PATTERN,
            title=title,
            content=title,
            confidence=Confidence.VERIFIED,
        )

    old, new, other = pattern("v1"), pattern("v2"), pattern("x")
    store.conn.execute("UPDATE memories SET access_count = 50 WHERE id = ?", (old.id,))
    store.conn.execute("UPDATE memories SET access_count = 5 WHERE id = ?", (other.id,))
    _supersede(store, new.id, old.id)

    ids = [m.id for m in cross_namespace_patterns(store.conn, here, limit=2)]
    assert ids == [other.id, new.id]  # old is gone and the bucket stays full
