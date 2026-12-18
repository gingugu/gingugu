"""The Go walk's interface records (the linker: ``go_dispatch``).

- ``ifaces``: ``[name, [[method, arity]...], [[qualifier, name]...], open]`` for a
  ``type name interface {...}``: its own methods, the interfaces it embeds, and ``open``
  when it holds a type set (``~int | string``), which is no method set to match.
- ``arities``: ``[qual, arity]`` for each method declaration ``T.m``: parameters counted by
  name, an unnamed one as one, a variadic as one. Interface methods are not defs.
"""

from __future__ import annotations

from ..symbols_walk import is_qual

MAX_RECS = 2_000
MAX_ARITY = 1_000


def ident(v: object, empty: bool = False) -> bool:
    if v == "":
        return empty
    return isinstance(v, str) and is_qual(v) and "." not in v


def _txt(n) -> str:
    return n.text.decode("utf-8", "replace") if n is not None else ""


def arity(plist) -> int:
    """How many parameters a ``parameter_list`` declares."""
    total = 0
    for c in plist.named_children if plist is not None else ():
        if c.type in ("parameter_declaration", "variadic_parameter_declaration"):
            total += max(1, len(c.children_by_field_name("name")))
    return min(total, MAX_ARITY)


def decl(spec) -> list | None:
    """The ``ifaces`` record of a ``type_spec``, else None."""
    name, body = _txt(spec.child_by_field_name("name")), spec.child_by_field_name("type")
    if body is None or body.type != "interface_type" or not ident(name):
        return None
    methods: list[list] = []
    embeds: list[list] = []
    is_open = False
    for c in body.named_children:
        if c.type == "comment":
            continue
        if c.type == "method_elem":
            m = _txt(c.child_by_field_name("name"))
            if ident(m):
                methods.append([m, arity(c.child_by_field_name("parameters"))])
            continue
        kids = c.named_children
        one = kids[0] if len(kids) == 1 else None
        if c.type == "type_elem" and one is not None and one.type == "type_identifier":
            embeds.append(["", _txt(one)])
        elif c.type == "type_elem" and one is not None and one.type == "qualified_type":
            pkg, nm = _txt(one.child_by_field_name("package")), _txt(
                one.child_by_field_name("name")
            )
            embeds.append([pkg, nm])
        else:
            is_open = True
    return [name, methods, embeds, is_open]


def is_iface(r: object) -> bool:
    if not (isinstance(r, list) and len(r) == 4 and ident(r[0]) and isinstance(r[3], bool)):
        return False
    methods, embeds = r[1], r[2]
    if not (isinstance(methods, list) and isinstance(embeds, list)):
        return False
    ok = all(isinstance(m, list) and len(m) == 2 and ident(m[0]) and _count(m[1]) for m in methods)
    return ok and all(
        isinstance(e, list) and len(e) == 2 and ident(e[0], True) and ident(e[1]) for e in embeds
    )


def _count(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MAX_ARITY


def is_arity(r: object) -> bool:
    return (
        isinstance(r, list)
        and len(r) == 2
        and isinstance(r[0], str)
        and is_qual(r[0])
        and _count(r[1])
    )
