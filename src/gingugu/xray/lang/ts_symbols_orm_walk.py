"""The TS/JS walk's records for ORM and DB-client sinks (the linker: ``ts_symbols_orm``).

- ``bases``: ``[class, form, x, y]`` - the class an ``extends`` names: form "n" ``x``, or
  "a" ``x.y`` (a namespace member). The ORM base of a repo class (``Model``,
  ``BaseEntity``) is found along these.
- ``chains``: ``[scope, form, x, y, line]`` - a call the ``calls`` records cannot say:
  "f" ``x.f.m()`` on a bare name (``y`` is ``f.m``: ``prisma.user.create()``), "t"
  ``this.f.m()`` in a class (``x`` the class), "p" ``<expr>.getRepository(C).m()``
  (``x`` is ``C``, ``y`` is ``m``; the one chain read by shape, never by type), "e" any
  other member/call path from a name, ``this`` or ``name()`` (``x`` the base, ``y`` the
  segments, ``a`` or ``a()``, the last one the method called): ``qr.a.b.m()``,
  ``this.ds.getRepository('T').save()``. Typed at link time (``ts_symbols_returns``).
- class fields: a ``[class, field, form, x, y]`` type record for a class property
  (``private repo: Repository<E>``) and a constructor parameter property
  (``constructor(private repo: Repository<E>)``), so ``this.repo.find()`` can be typed.
- a ``("g", x, y)`` type reference (``ts_symbols_types``): ``const u = await X.findByPk()``.
"""

from __future__ import annotations

from ..symbols_walk import is_qual
from .ts_symbols_types import path_of, text, type_ref, value_ref

MAX_CHAINS = 2_000


def _ident(node) -> str | None:
    name = text(node)
    return name if node is not None and name.isidentifier() else None


def bases(node, qual: str) -> list[list]:
    """The ``bases`` records of the class ``node`` (``extends A`` / ``extends ns.A``)."""
    for part in node.children:
        if part.type != "class_heritage":
            continue
        clause = next((c for c in part.named_children if c.type == "extends_clause"), part)
        value = clause.child_by_field_name("value") or next(iter(clause.named_children), None)
        if value is None:
            return []
        if value.type == "identifier" and _ident(value):
            return [[qual, "n", text(value), ""]]
        obj, prop = value.child_by_field_name("object"), value.child_by_field_name("property")
        if value.type == "member_expression" and obj is not None and obj.type == "identifier":
            if _ident(obj) and _ident(prop):
                return [[qual, "a", text(obj), text(prop)]]
    return []


def chain(fn, scope: str, cls: str | None, line: int) -> list[list]:
    """The ``chains`` records for the callee ``fn`` of a call: the shape's, and a typed path's
    (a ``getRepository(C).m()`` gets both: the typed one wins when its receiver is known)."""
    obj, prop = fn.child_by_field_name("object"), _ident(fn.child_by_field_name("property"))
    if obj is None or prop is None:
        return []
    out = []
    got = _chain(fn, obj, prop, scope, cls, line)
    if got is not None:
        out.append(got)
    if (got is None or got[1] == "p") and fn.parent is not None:
        path = path_of(fn.parent) if fn.parent.type == "call_expression" else None
        if path is not None:
            out.append([scope, "e", path[0], path[1], line])
    return out


def _chain(fn, obj, prop: str, scope: str, cls: str | None, line: int) -> list | None:
    if obj.type == "member_expression":
        base, mid = obj.child_by_field_name("object"), _ident(obj.child_by_field_name("property"))
        if base is None or mid is None:
            return None
        if base.type == "this" and cls is not None:
            return [scope, "t", cls, f"{mid}.{prop}", line]
        if base.type == "identifier" and _ident(base):
            return [scope, "f", text(base), f"{mid}.{prop}", line]
    elif obj.type == "call_expression":
        inner = obj.child_by_field_name("function")
        args = obj.child_by_field_name("arguments")
        first = next(iter(args.named_children), None) if args is not None else None
        got = inner.child_by_field_name("property") if inner is not None else None
        if got is not None and text(got) == "getRepository" and first is not None:
            if first.type == "identifier" and _ident(first):
                return [scope, "p", text(first), prop, line]
    return None


def field_types(node, in_class: str | None, scope: str) -> list[list]:
    """Type records for a class property, or a constructor's parameter properties."""
    if in_class is None:
        return []
    if node.type == "public_field_definition":
        name = _ident(node.child_by_field_name("name"))
        ann = node.child_by_field_name("type")
        ref = (type_ref(ann) if ann is not None else None) or value_ref(
            node.child_by_field_name("value")
        )
        return [[in_class, name, *ref]] if name and ref else []
    out = []
    if node.type == "method_definition" and text(node.child_by_field_name("name")) == "constructor":
        group = node.child_by_field_name("parameters")
        for p in group.named_children if group is not None else []:
            owned = any(c.type in ("accessibility_modifier", "readonly") for c in p.children)
            if p.type != "required_parameter" or not owned:
                continue
            pat, ann = p.child_by_field_name("pattern"), p.child_by_field_name("type")
            ref = type_ref(ann) if ann is not None else None
            if pat is not None and pat.type == "identifier" and ref and _ident(pat):
                out.append([in_class, text(pat), *ref])
    return out


def this_field(node, cls: str | None) -> list[list]:
    """A type record for ``this.f = new T()`` in a method of ``cls`` (a constructed class only)."""
    left = node.child_by_field_name("left")
    if cls is None or left is None or left.type != "member_expression":
        return []
    obj, name = left.child_by_field_name("object"), _ident(left.child_by_field_name("property"))
    ref = value_ref(node.child_by_field_name("right"))
    if obj is None or obj.type != "this" or name is None or ref is None or ref[0] not in "na":
        return []
    return [[cls, name, *ref]]


def is_base(r: list) -> bool:
    ok = len(r) == 4 and all(isinstance(v, str) for v in r) and is_qual(r[0])
    return ok and (
        (r[1] == "n" and r[2].isidentifier() and r[3] == "")
        or (r[1] == "a" and r[2].isidentifier() and r[3].isidentifier())
    )


def is_chain(r: list) -> bool:
    if not (len(r) == 5 and all(isinstance(v, str) for v in r[:4]) and isinstance(r[4], int)):
        return False
    if isinstance(r[4], bool) or r[4] < 0 or not is_qual(r[0], module_ok=True):
        return False
    form, x, y = r[1], r[2], r[3]
    if form == "p":
        return x.isidentifier() and y.isidentifier()
    if form == "e":
        return is_path(x, y)
    ok = all(p.isidentifier() for p in y.split(".")) and len(y.split(".")) == 2
    return ok and (x.isidentifier() if form == "f" else is_qual(x) if form == "t" else False)


def is_path(base: str, path: str) -> bool:
    """A ``path_of`` result: ``base`` is a name, ``name()`` or ``this``; segments ``a``/``a()``."""
    if not base.removesuffix("()").isidentifier():
        return False
    segs = path.split(".")
    return len(segs) <= 12 and all(s.removesuffix("()").isidentifier() for s in segs)
