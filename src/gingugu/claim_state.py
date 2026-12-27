"""What a memory's prose says became of one ref: open, resolved, or nothing.

Split from ``claims`` (which finds the refs) because this got strict once claims
began closing themselves (``claim_closing``): a wrong "resolved" closes another
memory's live claim, while a missed one leaves a claim open, which is harmless.
Every doubt is therefore settled against "resolved":

- A state word counts only in the ref's own clause. "PR #5 open; widget v0.1.45
  RELEASED" says open.
- "merged" says it of the PR anywhere in that clause. "closed", "landed",
  "released" and "abandoned" also describe code ("ensures handles are closed"),
  so they count only right beside the ref. "deleted" never does.
- An outcome that is denied or still ahead ("not been merged", "until PR #5 is
  merged") is an open PR.
"""

from __future__ import annotations

import re

from .claim_qualify import _REF

STATE_OPEN = "open"
STATE_RESOLVED = "resolved"
STATE_UNVERIFIED = "unverified"

# How far after a ref to look for a state word, and before it.
STATE_WINDOW = 90
_LEAD_WINDOW = 40

# ``shipped`` and ``superseded`` are absent on purpose - see ``claims``.
# "merged origin/main into the branch" updates the PR, it does not land it.
_MERGED = r"merged(?!\s+(?:origin/|(?:main|master)\s+into))"
_RESOLVED = re.compile(rf"\b(?:(?P<sure>{_MERGED})|landed|released|closed|abandoned)\b", re.I)
_OPEN = re.compile(
    r"(?<!-)\b(?:open(?!-)|opened|awaiting|pending|unmerged|held|"
    r"in\s+review|needs\s+(?:review|merge))\b",
    re.I,
)
# An open word that a later "merged" completes rather than contradicts.
_WAS_OPEN = re.compile(r"opened$|\bwas\s+open$", re.I)
_DENIED = re.compile(
    r"\b(?:not|never|cannot|\w+n['’]t|to\s+be|until|unless|once|if|should|will|must|can)\b"
    r"[^,]{0,25}$",
    re.I,
)
_AHEAD = re.compile(r"\b(?:until|unless|once|if|before|when)\s+(?:[\w.-]+\s+){0,2}$", re.I)

# What may stand between a ref and a "closed" that is about it.
_BESIDE = re.compile(
    r"^(?:[\s:*_`,.()\[\]-]|\b(?:is|was|are|were|now|also|then|and|got|has|been|both|all|already"
    r"|opened|as|in|state|status)\b)*$",
    re.I,
)
# A clause ends at ";", at a sentence end, or at a new list item or paragraph.
# A plain line break does not end one: stored prose is hard-wrapped.
_CLAUSE_END = re.compile(r";|[.!?](?=\s)|\n(?=\s*(?:[-*#\n]|\d+[.)]\s))")
# "PR #4 and PR #5 both merged": the state is shared, so read past the next ref.
_JOINT = re.compile(
    r"\b(?:both|all)\s+(?:(?:are|were|now)\s+)*(?:merged|landed|closed|released|open)\b", re.I
)
_PAREN_REF = re.compile(r"\([^()]*#\d[^()]*\)")
_ANY_REF = re.compile(r"[#!]\d")


def read_state(text: str, match: re.Match[str]) -> str:
    """The state the clause around ``match`` (a ``_REF`` match) gives its ref.

    What follows the ref beats what precedes it.
    """
    # From the number and the kind, not the match's ends: ``_REF`` also takes the
    # neighbouring word as a possible repo, and that word may be the state.
    start, end = match.start("kind"), match.end("num")
    lead = _lead(text, start)
    return _after(text[end : end + STATE_WINDOW], lead) or _before(lead) or STATE_UNVERIFIED


def _lead(text: str, start: int) -> str:
    before = text[max(0, start - _LEAD_WINDOW) : start]
    return before[max((m.end() for m in _CLAUSE_END.finditer(before)), default=0) :]


def _after(after: str, lead: str) -> str | None:
    clause_end = _CLAUSE_END.search(after)
    after = after[: clause_end.start()] if clause_end else after
    # "(closes #12)" is an aside; any other ref starts talking about that one.
    after = _PAREN_REF.sub(" ", after)
    if not _JOINT.search(after):
        named, bare = _REF.search(after), _ANY_REF.search(after)
        after = after[: min(named.start("kind") if named else 999, bare.start() if bare else 999)]

    opened = _OPEN.search(after)
    for found in _RESOLVED.finditer(after):
        between = after[: found.start()]
        if not found["sure"] and not _BESIDE.match(between):
            continue
        if _DENIED.search(between) or _AHEAD.search(lead):
            return STATE_OPEN if found["sure"] else None
        if opened and opened.start() < found.start():
            if not _WAS_OPEN.search(after[: opened.end()]):
                return STATE_OPEN
        return STATE_RESOLVED
    return STATE_OPEN if opened else None


def _before(lead: str) -> str | None:
    """A state word leading into the ref: "MERGED 2026-10-21: PR #5"."""
    near = lead.rsplit(",", 1)[-1]
    if _ANY_REF.search(near):
        return None  # the word there belongs to the earlier ref
    words = [(m.start(), STATE_OPEN) for m in _OPEN.finditer(near)]
    for found in _RESOLVED.finditer(near):
        if not found["sure"] and not _BESIDE.match(near[found.end() :]):
            continue
        denied = _DENIED.search(near[: found.start()])
        words.append((found.start(), STATE_OPEN if denied else STATE_RESOLVED))
    return max(words)[1] if words else None
