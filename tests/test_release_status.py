"""scripts/release.py stamps `.ai/plans/status.md` in the release commit.

Every In Flight entry a release ships gets "RELEASED in X.Y.Z" in its header,
newest first, stopping at the first entry that already names a release, so an
older unstamped entry is never claimed by a release it was not in. The
"_Last updated:" line takes the release date. Board rows are prose a person
words, so the script only lists the ones still saying "unreleased".
"""

from __future__ import annotations

import pytest

from tests.test_release_scripts import release

_STATUS = """# Project Status

_Last updated: 2026-12-03 (two features built; board resynced)_

## In Flight

**Feature B (2026-12-04, feature/b, #12).** Does B.
More about B.

**Feature A (2026-12-03, feature/a; board row 6).** Does A.

**Older C (2026-12-01, #9; RELEASED in 0.9.0).** Shipped earlier.

**Ancient D (2026-11-17, branch `fix/d`).** Never stamped, long ago.

## Recently Completed

**Not in flight (2026-12-04).** Untouched.

## The Board (current: 2026-12-04)

| # | Item | Old # | Why this position |
|---|---|---|---|
| 1 | **X-ray** - X8b built (unreleased) | 19 | why |
| 2 | **Ledger** - design approved | 14 | why |
"""


def _stamp():
    return release.stamp_status(_STATUS, "0.10.0", "2026-12-05")


def test_new_entries_are_stamped_newest_first():
    text, stamped, _ = _stamp()
    assert "**Feature B (2026-12-04, feature/b, #12; RELEASED in 0.10.0).** Does B." in text
    assert "**Feature A (2026-12-03, feature/a; board row 6; RELEASED in 0.10.0).**" in text
    assert stamped == ["Feature B", "Feature A"]


def test_stamping_stops_at_the_first_already_released_entry():
    text, _, _ = _stamp()
    assert "**Older C (2026-12-01, #9; RELEASED in 0.9.0).**" in text
    assert "**Ancient D (2026-11-17, branch `fix/d`).**" in text  # never claimed


def test_only_in_flight_is_touched():
    text, _, _ = _stamp()
    assert "**Not in flight (2026-12-04).** Untouched." in text


def test_the_last_updated_line_takes_the_release_date_and_keeps_its_note():
    text, _, _ = _stamp()
    assert (
        "_Last updated: 2026-12-05 (0.10.0 released; two features built; board resynced)_" in text
    )


def test_a_header_without_a_parenthetical_gets_one():
    status = _STATUS.replace("**Feature B (2026-12-04, feature/b, #12).**", "**Feature B.**")
    text, stamped, _ = release.stamp_status(status, "0.10.0", "2026-12-05")
    assert "**Feature B (RELEASED in 0.10.0).**" in text
    assert stamped[0] == "Feature B"


def test_board_rows_still_saying_unreleased_are_listed_not_rewritten():
    text, _, rows = _stamp()
    assert rows == ["| 1 | **X-ray** - X8b built (unreleased) | 19 | why |"]
    assert "X8b built (unreleased)" in text


def test_stamping_twice_changes_nothing_more():
    once, _, _ = _stamp()
    twice, stamped, _ = release.stamp_status(once, "0.10.0", "2026-12-05")
    assert stamped == []
    assert twice.count("RELEASED in 0.10.0") == 2


def test_no_in_flight_section_is_an_error():
    with pytest.raises(release.ReleaseError, match="In Flight"):
        release.stamp_status("# Project Status\n", "0.10.0", "2026-12-05")
