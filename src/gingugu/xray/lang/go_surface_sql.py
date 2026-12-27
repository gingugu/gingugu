"""X7d, Go: the built-SQL rule of ``go_surface_walk`` (a query method handed a built string).

Built: a ``+`` chain with a non-literal operand, or ``fmt.Sprintf`` with arguments after
the format. A part is safe when it is a string literal, an UPPER_CASE name, an expression
holding a literal with a ``?``, or a name every assignment of which (in the same function)
is safe. A bare name is flagged when one of its assignments is built and unsafe.
"""

from __future__ import annotations

import re

from .go_surface_route import args as _args
from .go_surface_route import chain as _chain
from .go_surface_route import txt as _txt

_LITS = ("interpreted_string_literal", "raw_string_literal")
_UPPER = re.compile(r"^[A-Z][A-Z0-9_]*$")
Assigns = dict[str, list[tuple[object, bool]]]  # name -> (value node or None, is "+=")


def _names(n) -> list:
    return [c for c in n.named_children if c.type == "identifier"] if n is not None else []


def _vals(n) -> list:
    return list(n.named_children) if n is not None else []


def assigns(fn) -> Assigns:
    """Every assignment to a plain name anywhere inside the function ``fn``."""
    out: Assigns = {}
    stack = [fn]
    while stack:
        n = stack.pop()
        stack.extend(n.children)
        if n.type in ("short_var_declaration", "assignment_statement"):
            names = _names(n.child_by_field_name("left"))
            vals = _vals(n.child_by_field_name("right"))
            concat = any(c.type == "+=" for c in n.children)
        elif n.type == "var_spec":
            names = list(n.children_by_field_name("name"))
            vals = _vals(n.child_by_field_name("value"))
            concat = False
        else:
            continue
        for i, nm in enumerate(names):
            if nm.type == "identifier":
                paired = len(vals) == len(names)  # a lone multi-result call is not a safe value
                out.setdefault(_txt(nm), []).append((vals[i] if paired else None, concat))
    return out


def _has_marker(n) -> bool:
    """Whether the expression holds a string literal with a ``?`` placeholder."""
    stack = [n]
    while stack:
        c = stack.pop()
        if c.type in _LITS and "?" in _txt(c):
            return True
        stack.extend(c.children)
    return False


def _operands(n) -> list:
    """The operands of a ``+`` chain, flattened (a non-``+`` expression is its own).
    A loop, not recursion: a crafted thousand-term chain must not cost the language."""
    out, stack = [], [n]
    while stack:
        cur = stack.pop()
        if cur is None:
            continue
        if cur.type == "binary_expression" and any(c.type == "+" for c in cur.children):
            stack.extend((cur.child_by_field_name("right"), cur.child_by_field_name("left")))
        else:
            out.append(cur)
    return out


def _is_sprintf(n) -> bool:
    return (
        n.type == "call_expression" and _chain(n.child_by_field_name("function")) == "fmt.Sprintf"
    )


def _parts(n) -> list | None:
    """The non-literal parts of a built string; None when ``n`` is not built."""
    if _is_sprintf(n):
        return _args(n)[1:] or None
    ops = _operands(n)
    if len(ops) < 2:
        return None
    return [o for o in ops if o.type not in _LITS] or None


def _safe(n, assigns: Assigns, memo: dict[str, bool]) -> bool:
    """Whether one part is known safe. ``memo`` holds each local's verdict, so a
    name is judged once per function (``x2 = x1 + x1`` doubling chains stay linear);
    a name still being judged reads False, so a cycle is unsafe."""
    if n is None:
        return False
    if n.type in _LITS or (n.type == "identifier" and _UPPER.match(_txt(n))):
        return True
    if _has_marker(n):
        return True
    if n.type != "identifier":
        return False
    name = _txt(n)
    if name in memo:
        return memo[name]
    found = assigns.get(name)
    if not found:
        return False
    memo[name] = False
    memo[name] = all(_safe(v, assigns, memo) for v, _ in found)
    return memo[name]


def _unsafe_built(n, assigns: Assigns, memo: dict[str, bool]) -> bool:
    parts = _parts(n)
    return parts is not None and not all(_safe(p, assigns, memo) for p in parts)


def flag(call, assigns: Assigns) -> bool:
    method = _txt(call.child_by_field_name("function").child_by_field_name("field"))
    args = _args(call)
    i = 1 if method.endswith("Context") else 0
    if len(args) <= i:
        return False
    q, memo = args[i], {}
    try:
        if q.type == "identifier":
            return any(
                v is not None
                and (_unsafe_built(v, assigns, memo) or (c and not _safe(v, assigns, memo)))
                for v, c in assigns.get(_txt(q), ())
            )
        return _unsafe_built(q, assigns, memo)
    except RecursionError:  # a crafted alias chain: flag the call, never lose the language
        return True
