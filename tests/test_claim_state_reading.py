"""Which state word belongs to a ref: the one its own clause says about it.

A resolved claim closes other memories' open ones, so a "released" or "deleted"
that describes something else in the next sentence must not count.
"""

from __future__ import annotations

import pytest

from gingugu.claims import extract_claims


def _states(text: str) -> dict[str, str]:
    claims = extract_claims("", text, namespace_default="r")
    return {c.ref.removeprefix("r#"): c.state for c in claims}


@pytest.mark.parametrize(
    "text",
    [
        "PR #5 OPEN awaiting review; widget v0.1.45 RELEASED",
        "PR #5 still OPEN: never reviewed. The other end is closed",
        "PR #5 opened. Remote sweep deleted 45 branches",
        "#110 ALL MERGED; release PR #5 pending",
        "PR #5 open, NOT merged yet",
        "PR #5: merged origin/main into the branch, still open",
    ],
)
def test_the_refs_own_clause_says_open(text: str) -> None:
    assert _states(text)["5"] == "open"


@pytest.mark.parametrize(
    "text",
    [
        "PR #5 MERGED (acec23a)",
        "MERGED 2026-10-21: PR #5 (desktop client) as 958563e; docs still open",
        "landed (merged in PR #5 as 5f7072d)",
        "PR #5 opened and merged the same day",
        "PR #5 was CLOSED unmerged",
        "PR #5 (squash, all checks green) merged to main, branch deleted",
        "PR #5 fixes the wrapped line\nand merged on Friday",
    ],
)
def test_the_refs_own_clause_says_resolved(text: str) -> None:
    assert _states(text)["5"] == "resolved"


@pytest.mark.parametrize(
    "text",
    [
        "same pattern as PR #5. Token files deleted",
        "- PR #5 adds the route\n- old branch deleted",
        "PR #5: merged origin/main into the branch",
    ],
)
def test_a_word_about_something_else_asserts_nothing(text: str) -> None:
    assert _states(text)["5"] == "unverified"


def test_neighbouring_refs_keep_their_own_states() -> None:
    assert _states("PR #5 merged, PR #6 open") == {"5": "resolved", "6": "open"}
    assert _states("PR #5 notes, PR #6 merged") == {"5": "unverified", "6": "resolved"}


def test_both_covers_every_ref_before_it() -> None:
    assert _states("PR #4 (verdict) and PR #5 (phase 2) both MERGED") == {
        "4": "resolved",
        "5": "resolved",
    }


@pytest.mark.parametrize(
    "text",
    [
        "PR #5 has not been merged",
        "PR #5 can't be merged",
        "PR #5 needs to be merged",
        "PR #5 waiting to be merged",
        "blocked until PR #5 is merged",
        "PR #5 opened to replace closed PR #4",
        "PR #5 opened after the old branch was deleted",
        "After #4 merged, I opened PR #5",
    ],
)
def test_an_outcome_that_has_not_happened_is_open(text: str) -> None:
    assert _states(text)["5"] == "open"


@pytest.mark.parametrize(
    "text",
    [
        "PR #5 filters out deleted rows",
        "PR #5 ensures handles are closed",
        "PR #5 has all checks green, PR #6 merged",
        "PR #5 stacked on #4, which merged",
        "After #4 merged, PR #5 adds the route",
        "PR #5 (open-source prep) adds a license",
    ],
)
def test_a_word_about_the_change_is_not_its_outcome(text: str) -> None:
    assert _states(text)["5"] == "unverified"


@pytest.mark.parametrize(
    "text",
    [
        "PR #5 (open-source prep) merged",
        "PR #5 was open for a week, merged today",
        "PR #5 (closes #12) merged",
        "PR #5 is now closed",
        "PR #5: **CLOSED, never merged**",
    ],
)
def test_an_outcome_past_a_distraction_still_counts(text: str) -> None:
    assert _states(text)["5"] == "resolved"


def test_the_title_and_the_body_are_separate_clauses() -> None:
    (claim,) = extract_claims("Notes on PR #5", "Closed and merged ideas", namespace_default="r")
    assert claim.state == "unverified"
    (claim,) = extract_claims("What we merged", "PR #5 adds it", namespace_default="r")
    assert claim.state == "unverified"
