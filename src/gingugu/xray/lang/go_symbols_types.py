"""The Go walk's shared tree helpers: the type a name, field or expression refers to."""

from __future__ import annotations


def txt(n) -> str:
    return n.text.decode("utf-8", "replace") if n is not None else ""


def base_type(n) -> tuple[str, str] | None:
    """``(package qualifier or "", name)`` behind ``*T``, ``T``, ``pkg.T``, ``T[A]``."""
    while n is not None and n.type in ("pointer_type", "generic_type", "parenthesized_type"):
        n = n.child_by_field_name("type") or (n.named_children[0] if n.named_children else None)
    if n is None:
        return None
    if n.type == "type_identifier":
        return "", txt(n)
    if n.type == "qualified_type":
        return txt(n.child_by_field_name("package")), txt(n.child_by_field_name("name"))
    return None


def callee(call) -> tuple[str, str] | None:
    """``(qualifier, name)`` of a call to ``f()`` or ``pkg.f()``, else None."""
    fn = call.child_by_field_name("function")
    if fn is None:
        return None
    if fn.type == "identifier":
        return "", txt(fn)
    if fn.type == "selector_expression":
        op = fn.child_by_field_name("operand")
        if op is not None and op.type == "identifier":
            return txt(op), txt(fn.child_by_field_name("field"))
    return None


def value_type(v) -> tuple[str, str, str] | None:
    """``(form, x, y)`` for ``T{}``, ``&T{}`` or a call - the shapes that type a value."""
    if v is None:
        return None
    if v.type == "unary_expression" and v.children and v.children[0].type == "&":
        v = v.child_by_field_name("operand")
        if v is None:
            return None
    if v.type == "composite_literal":
        bt = base_type(v.child_by_field_name("type"))
        return ("t", *bt) if bt else None
    if v.type == "call_expression":
        c = callee(v)
        return ("c", *c) if c else None
    return None
