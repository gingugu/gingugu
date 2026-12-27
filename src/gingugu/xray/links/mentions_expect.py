"""X23 mentions, G: in a test, a route literal that is only EXPECTED is not a call.

``assert seen == ["/x"]``, ``assert "/x" in seen``, ``assertEqual(p, "/x")`` and
``expect(url).toBe("/x")`` name a path to compare with, not to request. A literal is
an expectation when it is an operand of ``==``/``!=``/``in`` (possibly inside
``[``/``(``, f/b/r-prefixed) or a direct argument of ``assertEqual``/``toEqual``/
``toBe``/``toStrictEqual``. ``client.get("/x").status_code == 200`` is still a call:
the literal is the call's argument, so the bracket in front of it is a call, not a
grouping.
"""

from __future__ import annotations

import re

_PREFIX = re.compile(r"[fbrFBR]{1,2}$")
_BEFORE = re.compile(r"(?:==|!=|\bin)$")
_AFTER = re.compile(r"(?:==|!=|in\b|not\s+in\b)")
_ASSERT = re.compile(r"\b(?:assertEquals?|toEqual|toBe|toStrictEqual)\s*\(")
_STRING = re.compile(r"\"[^\"]*\"|'[^']*'|`[^`]*`")
_OPEN, _CLOSE = "[(", "])"


def _operand(line: str, start: int, end: int) -> bool:
    """Whether the literal at ``line[start:end + 1]`` is an operand of a comparison."""
    before = line[:start]
    m = _PREFIX.search(before)
    if m and not before[: m.start()][-1:].isalnum() and not before[: m.start()][-1:] == "_":
        before = before[: m.start()]
    before = before.rstrip()
    opened = 0
    while before and before[-1] in _OPEN:
        head = before[:-1].rstrip()
        if head and (head[-1].isalnum() or head[-1] in "_)]\"'`"):
            return False  # a call or a subscript, not a grouping
        before, opened = head, opened + 1
    after = line[end + 1 :].lstrip()
    for _ in range(opened):
        if after[:1] not in _CLOSE or not after:
            return False
        after = after[1:].lstrip()
    return bool(_BEFORE.search(before) or _AFTER.match(after))


def _argument(line: str, start: int) -> bool:
    """Whether the literal is a direct argument of an equality assertion call."""
    for m in _ASSERT.finditer(line, 0, start):
        between = _STRING.sub('""', line[m.end() : start])
        depth = 0
        for ch in between:
            depth += (ch == "(") - (ch == ")")
            if depth < 0:
                break
        if depth == 0:
            return True
    return False


def is_expectation(line: str, start: int, end: int) -> bool:
    """Whether the quoted literal at ``line[start]``..``line[end]`` (the quote
    characters) is something a test compares with rather than requests."""
    return _argument(line, start) or _operand(line, start, end)
