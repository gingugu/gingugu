"""The Go walk's records for typed call chains, interface results and constructions.

All optional keys of a walk (an older cached walk lacks them):

- ``kcalls``: ``[scope, "k", q, "f.m1.m2", line]`` - a call ``q.f(...).m1(...).m2(...)`` (or
  ``f(...).m1(...)`` with ``q`` empty) rooted at a call; the last name is the one called.
- ``ifres``: ``[iface, method, qualifier, name]`` - an interface method's declared first result.
- ``rets``: ``[qual, x, y]`` - ``return x.y(...)`` in ``qual`` (``x`` empty: ``return y(...)``);
  ``["qual", "", ""]`` marks a return the walk cannot name (anything but a call or a name).
- ``lits``: ``[scope, qualifier, name]`` - a composite literal ``T{}`` / ``&T{}`` in ``scope``.

The linker (``go_symbols_orm``, ``go_testonly``) resolves them; nothing here reads past a file.
"""

from __future__ import annotations

from ..symbols_walk import is_qual
from .go_symbols_iface import ident
from .go_symbols_types import base_type, txt

MAX_RECS = 2_000
_FUNCS = ("function_declaration", "method_declaration")


def call_chain(call) -> tuple[str, list[str]] | None:
    """``(q, [f, m1, ...])`` for the call ``q.f(..).m1(..)...`` (``q`` empty for ``f(..)``)
    rooted at a call to a name; None for any other root."""
    names: list[str] = []
    cur = call
    while cur is not None and cur.type == "call_expression":
        fn = cur.child_by_field_name("function")
        if fn is None:
            return None
        if fn.type == "identifier":
            return "", [txt(fn), *reversed(names)]
        if fn.type != "selector_expression":
            return None
        field = txt(fn.child_by_field_name("field"))
        op = fn.child_by_field_name("operand")
        if op is not None and op.type == "identifier":
            return txt(op), [field, *reversed(names)]
        names.append(field)
        cur = op
    return None


def kcall(fn, scope: str, line: int) -> list | None:
    """The ``kcalls`` record for callee ``fn`` (a selector on a call), else None."""
    if fn.type != "selector_expression":
        return None
    op = fn.child_by_field_name("operand")
    got = call_chain(op) if op is not None and op.type == "call_expression" else None
    if got is None:
        return None
    last = txt(fn.child_by_field_name("field"))
    rec = [scope, "k", got[0], ".".join([*got[1], last]), line]
    return rec if is_kcall(rec) else None


def type_chain(v) -> tuple[str, str] | None:
    """``(q, "f.m1")`` for a value ``q.f(..).m1(..)`` - the form-"k" type record's x and y."""
    got = call_chain(v) if v is not None and v.type == "call_expression" else None
    return (got[0], ".".join(got[1])) if got and len(got[1]) >= 2 else None


def iface_results(spec) -> list[list]:
    """The ``ifres`` records of a ``type X interface {...}`` spec node."""
    name, body = txt(spec.child_by_field_name("name")), spec.child_by_field_name("type")
    if body is None or body.type != "interface_type" or not ident(name):
        return []
    out = []
    for c in body.named_children:
        if c.type != "method_elem":
            continue
        res = c.child_by_field_name("result")
        if res is not None and res.type == "parameter_list":
            first = next((p for p in res.named_children if p.type == "parameter_declaration"), None)
            res = first.child_by_field_name("type") if first is not None else None
        bt = base_type(res)
        rec = [name, txt(c.child_by_field_name("name")), *bt] if bt else None
        if rec is not None and all(ident(v, i == 2) for i, v in enumerate(rec)):
            out.append(rec)
    return out[:MAX_RECS]


def ret(node, scope: str) -> list | None:
    """The ``rets`` record of a ``return`` in function ``scope``; None inside a closure,
    or when the statement returns nothing, or a bare name (an interface value passed on)."""
    up = node.parent
    while up is not None and up.type not in _FUNCS:
        if up.type == "func_literal":
            return None
        up = up.parent
    exprs = [c for c in node.named_children if c.type != "comment"]
    if len(exprs) == 1 and exprs[0].type == "expression_list":
        exprs = list(exprs[0].named_children)
    if not exprs or exprs[0].type in ("identifier", "nil"):
        return None
    first = exprs[0]
    x, y = "", ""
    if first.type == "call_expression":
        fn = first.child_by_field_name("function")
        if fn is not None and fn.type == "identifier":
            x, y = "", txt(fn)
        elif fn is not None and fn.type == "selector_expression":
            op = fn.child_by_field_name("operand")
            if op is not None and op.type == "identifier":
                x, y = txt(op), txt(fn.child_by_field_name("field"))
    rec = [scope, x, y] if ident(y) and ident(x, True) else [scope, "", ""]
    return rec if is_ret(rec) else None


def lit(node, scope: str) -> list | None:
    """The ``lits`` record of a composite literal ``T{}``, else None."""
    bt = base_type(node.child_by_field_name("type"))
    rec = [scope, *bt] if bt else None
    return rec if rec is not None and is_lit(rec) else None


def is_kcall(r: object) -> bool:
    if not (isinstance(r, list) and len(r) == 5 and r[1] == "k" and isinstance(r[3], str)):
        return False
    parts = r[3].split(".")
    ok = is_qual(r[0], module_ok=True) and ident(r[2], True) and len(parts) >= 2
    return ok and all(map(ident, parts)) and isinstance(r[4], int) and r[4] >= 0


def is_ret(r: object) -> bool:
    ok = isinstance(r, list) and len(r) == 3 and isinstance(r[0], str) and is_qual(r[0])
    return ok and ident(r[1], True) and ident(r[2], True) and (r[2] == "") <= (r[1] == "")


def is_lit(r: object) -> bool:
    ok = isinstance(r, list) and len(r) == 3 and isinstance(r[0], str)
    return ok and is_qual(r[0], module_ok=True) and ident(r[1], True) and ident(r[2])
