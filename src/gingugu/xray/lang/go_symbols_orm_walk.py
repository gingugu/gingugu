"""The Go walk's records for database-client sinks (the linker: ``go_symbols_orm``).

- ``fields``: ``[struct, field, qualifier, name]`` - a struct field typed ``*q.T`` / ``q.T``
  (``db *sql.DB``): so ``d.db.QueryContext(...)`` through a receiver ``d`` can be typed.
- ``chains``: ``[scope, "f", x, "f.m", line]`` - a call ``x.f.m()`` on a bare name.
"""

from __future__ import annotations

from .go_symbols_valid import ident, is_chain, is_field

MAX_RECS = 2_000


def _txt(n) -> str:
    return n.text.decode("utf-8", "replace") if n is not None else ""


def struct_fields(spec, base_type) -> list[list]:
    """The ``fields`` records of a ``type X struct {...}`` spec node."""
    name, body = _txt(spec.child_by_field_name("name")), spec.child_by_field_name("type")
    if body is None or body.type != "struct_type" or not ident(name):
        return []
    out = []
    for lst in body.named_children:
        for fd in lst.named_children if lst.type == "field_declaration_list" else ():
            bt = base_type(fd.child_by_field_name("type"))
            if bt is None:
                continue
            for nm in fd.children_by_field_name("name"):
                rec = [name, _txt(nm), *bt]
                if is_field(rec):
                    out.append(rec)
    return out[:MAX_RECS]


def chain(fn, scope: str, line: int) -> list | None:
    """The ``chains`` record for callee ``fn`` (``x.f.m``), else None."""
    op = fn.child_by_field_name("operand")
    if op is None or op.type != "selector_expression":
        return None
    base = op.child_by_field_name("operand")
    if base is None or base.type != "identifier":
        return None
    rec = [
        scope,
        "f",
        _txt(base),
        f"{_txt(op.child_by_field_name('field'))}.{_txt(fn.child_by_field_name('field'))}",
        line,
    ]
    return rec if is_chain(rec) else None
