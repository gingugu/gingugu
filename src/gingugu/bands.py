"""Governance bands over the dream proposal queue - slice 1: classes and derived bands.

A proposal's *class* is a stable key computed only from countable evidence
already on the row: its kind plus a few discriminators (title template pair,
namespace span, similarity / size / rank bucket). A class's *band* is pure
arithmetic over the accept/reject record of that class. Nothing here is judged
by a model, and nothing here writes: bands are **derived at read time** from
the decided rows, so they cannot drift from the record and need no migration.

Slice 1 is read-only on purpose. It shows the table before anything acts on it:
it does not reorder ``list``, does not suppress a staged row, does not pre-fill
a relation type, and never applies a proposal. Those are later slices.

Bands, per class (design 2026-12-03, ``governance-bands-design.md`` section 3):

* ``B0`` review - the default, and the only band below the calibration gate.
* ``B1`` ranked - ``N_UP`` consecutive accepts since the last reject.
* ``B2`` prefill - ``2 * N_UP`` consecutive accepts since the last reject.
* ``S`` suppress - at least ``SUPPRESS_N_MIN`` decided, the Wilson (90%) upper
  bound of the accept rate at or below ``SUPPRESS_UPPER``, and the latest
  decision a reject (any accept leaves ``S`` at once).

The positive bands need ``N_MIN`` decided rows first. Any reject resets the
streak, so a ``B2`` class drops straight to ``B0``.
"""

from __future__ import annotations

import sqlite3

# Consecutive accepts (since the last reject) per positive band step.
N_UP = 5
# Decided rows a class needs before any positive band.
N_MIN = 10
# Decided rows a class needs before it can be suppressed.
SUPPRESS_N_MIN = 6
# Suppress when the Wilson 90% upper bound of the accept rate is at or below this.
SUPPRESS_UPPER = 0.25
# Two-sided 90% normal quantile (z^2 = 2.7055).
Z90 = 1.6448536269514722

B0 = "B0"
B1 = "B1"
B2 = "B2"
SUPPRESS = "S"

# Edge similarity buckets: below LO_SIM is "lo", [LO_SIM, HI_SIM) is "mid",
# HI_SIM and above is "hi".
LO_SIM = 0.8
HI_SIM = 0.9

PARAMS = {
    "n_up": N_UP,
    "n_min": N_MIN,
    "suppress_n_min": SUPPRESS_N_MIN,
    "suppress_upper": SUPPRESS_UPPER,
    "z": Z90,
}


def title_template(title: str | None) -> str | None:
    """The leading template of a title, or None when it has none.

    The template is the text before the title's first digit, whitespace
    stripped - "Reflection (2026-08-17, 16th sail): ..." -> "Reflection (",
    "SESSION END 2026-12-03 (...)" -> "SESSION END". A title with no digit, or
    one that starts with a digit (nothing before it), has no template.
    """
    raise NotImplementedError("bands.title_template: slice 1, not implemented yet")


def classify(row: dict) -> str:
    """The stable class key of one proposal row. Pure: reads only ``row``.

    ``row`` carries ``kind``, ``evidence`` (dict), ``namespace`` (the proposal's
    namespace name), ``subject_namespace_id``, ``object_namespace_id``,
    ``subject_title`` and ``object_title``.

    * edge: ``edge:tpl=<0|1>:xns=<0|1>:sim=<lo|mid|hi>``. ``tpl=1`` when both
      titles have the same non-None ``title_template`` (titles read from
      ``evidence.orphan_title``/``candidate_title`` when present, so a later
      retitle cannot move a decided row; else ``subject_title``/``object_title``).
      ``xns=1`` when the two memories' namespace ids differ. ``sim`` buckets
      ``evidence.similarity``.
    * cluster: ``cluster:size=<s|m|l>:xns=<0|1>``. ``s`` is up to 4 members,
      ``m`` 5-6, ``l`` 7+. ``xns=1`` when ``evidence.namespaces`` has more than
      one entry. Never reads ``score`` (it is 1.0 on every cluster row).
    * core: ``core:crow=<0|1>:rank=<top|mid>``. ``crow=1`` when the proposal's
      namespace is ``crow``. ``top`` is ``evidence.rank_position`` 1-3, ``mid``
      anything else.
    """
    raise NotImplementedError("bands.classify: slice 1, not implemented yet")


def wilson_bounds(accepts: int, n: int, z: float = Z90) -> tuple[float, float]:
    """Wilson score interval (lower, upper) for an accept rate of accepts/n.

    ``n == 0`` is (0.0, 1.0): no record, no knowledge.
    """
    raise NotImplementedError("bands.wilson_bounds: slice 1, not implemented yet")


def compute(conn: sqlite3.Connection, *, namespace_id: str | None = None) -> list[dict]:
    """The class table, derived from the ``proposals`` table. Read-only.

    One dict per class that has any row in scope (``namespace_id`` filters on
    the proposal's namespace), sorted by class key::

        {"class", "kind", "decided", "accepted", "rejected", "pending",
         "streak", "band", "wilson_lower", "wilson_upper"}

    Only ``accepted`` and ``rejected`` rows count toward the record;
    ``pending`` counts pending rows and every other status is ignored.
    ``streak`` is the run of accepts at the end of the class's decisions,
    ordered by ``decided_at`` then ``id``. An empty table returns ``[]``.
    """
    raise NotImplementedError("bands.compute: slice 1, not implemented yet")
