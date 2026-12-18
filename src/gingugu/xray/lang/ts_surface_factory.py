"""TS/JS: the handler inside a wrapping call, and the call's own callee.

``app.get("/a", asyncHandler(runA))`` registers ``runA``; the wrapper is
``asyncHandler``. Rules, as Go's ``_wrapped`` follows them: the handler is the first
argument of the call, through at most 4 nested calls - a name (``h``, ``x.y``,
``this.y``) or a function expression. The callee of the outermost call is the
wrapper or, when nothing handler-shaped is inside, the factory
(``factory_records``).
"""

from __future__ import annotations

from ..symbols_walk import is_qual
from .ts_symbols_types import text

_FUNCS = ("arrow_function", "function_expression", "function")
WRAP_DEPTH = 4


def _args(call) -> list:
    node = call.child_by_field_name("arguments")
    if node is None or node.type != "arguments":
        return []
    return [a for a in node.named_children if a.type != "comment"]


def unwrap(call, cls: str | None) -> tuple | None:
    """``(form, x, y, start line, end line)`` of the handler inside ``call``, or None."""
    for _ in range(WRAP_DEPTH):
        args = _args(call)
        h = args[0] if args else None
        if h is None:
            return None
        if h.type in _FUNCS:
            return "i", "", "", h.start_point[0] + 1, h.end_point[0] + 1
        if h.type != "call_expression":
            found = handler_ref(h, cls)
            return (*found, 0, 0) if found else None
        call = h
    return None


def callee(call, cls: str | None) -> tuple[str, str, str] | None:
    """``(form, x, y)`` of what ``call`` calls, when that is a name, ``x.y`` or ``this.y``."""
    fn = call.child_by_field_name("function")
    return handler_ref(fn, cls) if fn is not None else None


def _ident(name: str) -> bool:
    return is_qual(name) and "." not in name


def handler_ref(node, cls: str | None) -> tuple[str, str, str] | None:
    """``(form, x, y)`` when ``node`` is a name, ``x.y`` on a bare name or ``this.y``."""
    if node.type == "identifier":
        return ("n", text(node), "") if _ident(text(node)) else None
    if node.type != "member_expression":
        return None
    obj, prop = node.child_by_field_name("object"), node.child_by_field_name("property")
    if obj is None or prop is None or prop.type != "property_identifier":
        return None
    y = text(prop)
    if not _ident(y):
        return None
    if obj.type == "identifier" and _ident(text(obj)):
        return "a", text(obj), y
    if obj.type == "this" and cls is not None:
        return "s", cls, y
    return None
