"""Built-string helpers for the TS/JS SQL check: the non-literal parts of a template
or ``+`` chain."""

from __future__ import annotations

from .ts_symbols_types import text


def has_question(node) -> bool:
    """Whether any string literal at or under ``node`` holds a "?"."""
    stack = [node]
    while stack:
        n = stack.pop()
        if n.type == "string_fragment" and b"?" in (n.text or b""):
            return True
        stack.extend(n.children)
    return False


def is_plus(node) -> bool:
    op = node.child_by_field_name("operator")
    return op is not None and text(op) == "+"


def operands(node) -> list:
    """The leaves of a ``+`` chain (parentheses looked through), in order."""
    out, stack = [], [node]
    while stack:
        n = stack.pop()
        if n is None:
            continue
        if n.type == "parenthesized_expression" and n.named_children:
            stack.append(n.named_children[0])
        elif n.type == "binary_expression" and is_plus(n):
            stack.extend([n.child_by_field_name("right"), n.child_by_field_name("left")])
        else:
            out.append(n)
    return out


def parts(node) -> list | None:
    """The non-literal parts of a built string, None when ``node`` is not built."""
    if node.type == "template_string":
        subs = [c for c in node.children if c.type == "template_substitution"]
        return [s.named_children[0] for s in subs if s.named_children] if subs else None
    if node.type == "binary_expression" and is_plus(node):
        rest = [o for o in operands(node) if o.type != "string"]
        return rest or None
    return None
