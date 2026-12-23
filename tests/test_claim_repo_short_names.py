"""A repo's short name qualifies a ref: "sidecar PR #103" is not this repo's #103.

People call a repo by the last word of its name or by its capital initials.
Both are derived from the repos the store already knows, never from a roster in
the code, and only when exactly one known repo answers to the name.
"""

from __future__ import annotations

import pytest

from gingugu.claims import extract_claims

KNOWN = frozenset({"api-gateway", "acme-copilot-sidecar", "AcmeTechPlatform", "team-on-call-notes"})


def _refs(text: str, *, default: str | None = "api-gateway", known=KNOWN) -> list[str]:
    return [c.ref for c in extract_claims("", text, namespace_default=default, known_repos=known)]


@pytest.mark.parametrize(
    ("text", "ref"),
    [
        ("sidecar PR #103 open", "acme-copilot-sidecar#103"),
        ("Sidecar PR #103 open", "acme-copilot-sidecar#103"),
        ("PR #103 (sidecar) open", "acme-copilot-sidecar#103"),
        ("ATP PR #2239 OPEN", "AcmeTechPlatform#2239"),
        ("Sidecar release PR #70 OPEN", "acme-copilot-sidecar#70"),
        ("Sidecar release 0.1.45 PR #103: approved", "acme-copilot-sidecar#103"),
        ("sidecar release v0.1.45 PR #103 open", "acme-copilot-sidecar#103"),
    ],
)
def test_a_short_name_keys_the_ref_to_its_repo(text: str, ref: str) -> None:
    assert _refs(text) == [ref]


def test_a_short_name_works_where_bare_refs_are_dropped() -> None:
    """A cross-project namespace has no default, so a named repo is all there is."""
    assert _refs("sidecar PR #7 open. PR #8 open", default=None) == ["acme-copilot-sidecar#7"]


def test_a_later_bare_ref_follows_the_short_name() -> None:
    assert _refs("sidecar PR #103 opened. PR #103 merged") == ["acme-copilot-sidecar#103"]


def test_the_default_repos_own_short_name_is_the_default() -> None:
    assert _refs("gateway PR #5 open") == ["api-gateway#5"]


def test_an_ambiguous_short_name_falls_back_to_the_default() -> None:
    known = KNOWN | {"other-sidecar"}
    assert _refs("sidecar PR #103 open", known=known) == ["api-gateway#103"]


def test_an_ambiguous_short_name_means_the_default_when_it_is_one_of_them() -> None:
    known = frozenset({"acme-sidecar", "other-sidecar"})
    assert _refs("sidecar PR #1 open", default="acme-sidecar", known=known) == ["acme-sidecar#1"]


@pytest.mark.parametrize(
    "text",
    [
        "rebased on PR #9, open",  # a middle word of team-on-call-notes
        "copilot PR #9 open",  # a middle word
        "atp PR #9 open",  # initials only count as capitals
        "sidecar pin PR #9 open",  # the pin lives in whichever repo does the pinning
        "the sidecar needs PR #9 open",
        "sidecar release notes, PR #9 open",
        "PR #9 sidecar change open",  # a trailing word describes the change
    ],
)
def test_what_is_not_a_short_name(text: str) -> None:
    assert _refs(text) == ["api-gateway#9"]


def test_a_single_word_repo_has_no_short_name() -> None:
    assert _refs("minions PR #9 open", known=frozenset({"api-gateway"})) == ["api-gateway#9"]


def test_a_url_still_beats_a_short_name() -> None:
    text = "sidecar PR #103 open https://github.com/acme/widget/pull/103"
    assert _refs(text) == ["widget#103"]


def test_a_generic_last_word_is_not_a_short_name() -> None:
    assert _refs("release notes PR #9 open") == ["api-gateway#9"]
