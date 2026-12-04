"""Governance bands, slice 1: bands derived from the decided record.

Every band is arithmetic over accepts and rejects per class, recomputed at read
time. These tests pin the counting rules from the 2026-12-03 design (section 3)
and the measured-data regression (section 9, case 17): on today's record no
class earns any band, and the template-pair edges reach suppress only after
nine straight rejects.
"""

from __future__ import annotations

import pytest

from gingugu import bands
from gingugu.database import Database
from gingugu.namespaces import NamespaceManager
from gingugu.storage import MemoryStore
from tests.bands_fixtures import by_class, cluster, core, edge, many

PLAIN = "edge:tpl=0:xns=0:sim=mid"
TPL_HI = "edge:tpl=1:xns=0:sim=hi"


@pytest.fixture
def ns(namespaces: NamespaceManager) -> str:
    return namespaces.get_or_create("proj").id


def _band(db: Database, key: str) -> dict:
    return by_class(bands.compute(db.conn))[key]


def test_params_match_the_design() -> None:
    assert (bands.N_UP, bands.N_MIN) == (5, 10)
    assert (bands.SUPPRESS_N_MIN, bands.SUPPRESS_UPPER) == (6, 0.25)


def test_empty_table_is_an_empty_class_table(db: Database) -> None:
    assert bands.compute(db.conn) == []


def test_row_shape(db: Database, store: MemoryStore, ns: str) -> None:
    edge(db.conn, store, ns, "accepted")
    (row,) = bands.compute(db.conn)
    assert set(row) == {
        "class",
        "kind",
        "decided",
        "accepted",
        "rejected",
        "pending",
        "streak",
        "band",
        "wilson_lower",
        "wilson_upper",
    }
    assert (row["class"], row["kind"], row["decided"], row["streak"]) == (PLAIN, "edge", 1, 1)


def test_calibration_gate_holds_below_n_min(db: Database, store: MemoryStore, ns: str) -> None:
    many(edge, 9, db.conn, store, ns, "accepted")
    row = _band(db, PLAIN)
    assert (row["decided"], row["streak"], row["band"]) == (9, 9, bands.B0)


def test_raise_to_b1_then_b2(db: Database, store: MemoryStore, ns: str) -> None:
    many(edge, 5, db.conn, store, ns, "rejected")
    many(edge, 5, db.conn, store, ns, "accepted")
    row = _band(db, PLAIN)
    assert (row["decided"], row["streak"], row["band"]) == (10, 5, bands.B1)

    many(edge, 5, db.conn, store, ns, "accepted")
    row = _band(db, PLAIN)
    assert (row["decided"], row["streak"], row["band"]) == (15, 10, bands.B2)


def test_straight_accepts_past_the_gate_count_in_full(
    db: Database, store: MemoryStore, ns: str
) -> None:
    # Derived, not stepped: the band is min(2, streak // N_UP) once decided >= N_MIN,
    # so accepts made before the gate opened still count toward the streak.
    many(edge, 10, db.conn, store, ns, "accepted")
    assert _band(db, PLAIN)["band"] == bands.B2


def test_one_reject_drops_b2_to_b0(db: Database, store: MemoryStore, ns: str) -> None:
    many(edge, 5, db.conn, store, ns, "rejected")
    many(edge, 10, db.conn, store, ns, "accepted")
    assert _band(db, PLAIN)["band"] == bands.B2
    edge(db.conn, store, ns, "rejected")
    row = _band(db, PLAIN)
    assert (row["streak"], row["band"]) == (0, bands.B0)


@pytest.mark.parametrize(
    ("rejects", "band"),
    [(9, bands.SUPPRESS), (8, bands.B0), (5, bands.B0)],
    ids=["0of9-upper0.231", "0of8-upper0.253", "0of5-below-n"],
)
def test_suppress_threshold(db: Database, store: MemoryStore, ns: str, rejects, band) -> None:
    many(edge, rejects, db.conn, store, ns, "rejected")
    assert _band(db, PLAIN)["band"] == band


def test_one_in_sixteen_suppresses(db: Database, store: MemoryStore, ns: str) -> None:
    edge(db.conn, store, ns, "accepted")
    many(edge, 15, db.conn, store, ns, "rejected")
    row = _band(db, PLAIN)
    assert row["wilson_upper"] <= bands.SUPPRESS_UPPER
    assert row["band"] == bands.SUPPRESS


def test_an_accept_leaves_suppress_at_once(db: Database, store: MemoryStore, ns: str) -> None:
    many(edge, 9, db.conn, store, ns, "rejected")
    assert _band(db, PLAIN)["band"] == bands.SUPPRESS
    edge(db.conn, store, ns, "accepted")
    row = _band(db, PLAIN)
    assert (row["streak"], row["band"]) == (1, bands.B0)


def test_only_decided_rows_count(db: Database, store: MemoryStore, ns: str) -> None:
    many(edge, 9, db.conn, store, ns, "rejected")
    many(edge, 3, db.conn, store, ns, "pending")
    many(edge, 2, db.conn, store, ns, "suppressed")  # a later slice's status
    row = _band(db, PLAIN)
    assert (row["decided"], row["rejected"], row["pending"]) == (9, 9, 3)
    assert row["band"] == bands.SUPPRESS


def test_pending_only_class_is_listed_at_b0(db: Database, store: MemoryStore, ns: str) -> None:
    many(edge, 2, db.conn, store, ns, "pending")
    row = _band(db, PLAIN)
    assert (row["decided"], row["pending"], row["band"]) == (0, 2, bands.B0)
    assert (row["wilson_lower"], row["wilson_upper"]) == (0.0, 1.0)


def test_streak_orders_by_decided_at_not_insertion(
    db: Database, store: MemoryStore, ns: str
) -> None:
    edge(db.conn, store, ns, "accepted", decided_at="2026-09-04T05:00:00+00:00")
    edge(db.conn, store, ns, "rejected", decided_at="2026-09-04T04:00:00+00:00")
    assert _band(db, PLAIN)["streak"] == 1


@pytest.mark.parametrize(
    ("accept_id", "reject_id", "streak"),
    [("p-b", "p-a", 1), ("p-a", "p-b", 0)],
)
def test_decided_at_ties_break_on_id(
    db: Database, store: MemoryStore, ns: str, accept_id, reject_id, streak
) -> None:
    same = "2026-09-04T04:00:00+00:00"
    edge(db.conn, store, ns, "accepted", decided_at=same, pid=accept_id)
    edge(db.conn, store, ns, "rejected", decided_at=same, pid=reject_id)
    assert _band(db, PLAIN)["streak"] == streak


def test_trust_does_not_transfer_between_classes(db: Database, store: MemoryStore, ns: str) -> None:
    many(edge, 15, db.conn, store, ns, "accepted")
    many(edge, 4, db.conn, store, ns, "rejected", template=True, sim=0.93)
    table = by_class(bands.compute(db.conn))
    assert table[PLAIN]["band"] == bands.B2
    assert (table[TPL_HI]["accepted"], table[TPL_HI]["band"]) == (0, bands.B0)


def test_classes_are_sorted_and_compute_is_deterministic(
    db: Database, store: MemoryStore, ns: str
) -> None:
    edge(db.conn, store, ns, "rejected", template=True, sim=0.93)
    cluster(db.conn, store, ns, "accepted", size=9)
    core(db.conn, store, ns, "pending", rank=2)
    edge(db.conn, store, ns, "accepted")
    first = bands.compute(db.conn)
    assert [r["class"] for r in first] == sorted(r["class"] for r in first)
    assert bands.compute(db.conn) == first


def test_namespace_scope(db: Database, store: MemoryStore, namespaces: NamespaceManager) -> None:
    a = namespaces.get_or_create("proj").id
    b = namespaces.get_or_create("other").id
    many(edge, 9, db.conn, store, a, "rejected")
    many(edge, 3, db.conn, store, b, "accepted")
    scoped = by_class(bands.compute(db.conn, namespace_id=b))
    assert (scoped[PLAIN]["decided"], scoped[PLAIN]["accepted"]) == (3, 3)
    assert by_class(bands.compute(db.conn))[PLAIN]["decided"] == 12


def test_measured_record_earns_no_band_until_nine_template_rejects(
    db: Database, store: MemoryStore, namespaces: NamespaceManager
) -> None:
    """Design section 0: 49 decisions from one sitting, 26 pending."""
    proj = namespaces.get_or_create("proj").id
    crow = namespaces.get_or_create("crow").id
    c = db.conn
    # edge: 5 of 24. The 4 template pairs are the 4 highest scores, all rejected.
    many(edge, 4, c, store, proj, "rejected", template=True, sim=0.93)
    many(edge, 5, c, store, proj, "accepted", sim=0.8)
    many(edge, 15, c, store, proj, "rejected", sim=0.85)
    # cluster: 5 of 15, score 1.0 throughout.
    many(cluster, 5, c, store, proj, "accepted")
    many(cluster, 10, c, store, proj, "rejected")
    # core: 3 of 10; the accepts are all crow rules.
    core(c, store, crow, "accepted", rank=2)
    many(core, 2, c, store, crow, "accepted", rank=4)
    many(core, 3, c, store, proj, "rejected", rank=1)
    many(core, 4, c, store, proj, "rejected", rank=5)
    # pending: 26 (cluster 14, edge 9, core 3).
    many(cluster, 14, c, store, proj, "pending")
    many(edge, 9, c, store, proj, "pending", template=True, sim=0.93)
    many(core, 3, c, store, proj, "pending", rank=7)

    table = bands.compute(c)
    assert sum(r["decided"] for r in table) == 49
    assert sum(r["pending"] for r in table) == 26
    assert {r["band"] for r in table} == {bands.B0}
    assert by_class(table)[TPL_HI]["wilson_upper"] == pytest.approx(0.4035, abs=5e-4)

    many(edge, 4, c, store, proj, "rejected", template=True, sim=0.93)
    assert _band(db, TPL_HI)["band"] == bands.B0  # 0 of 8, upper 0.253
    edge(c, store, proj, "rejected", template=True, sim=0.93)
    assert _band(db, TPL_HI)["band"] == bands.SUPPRESS  # 0 of 9, upper 0.231
