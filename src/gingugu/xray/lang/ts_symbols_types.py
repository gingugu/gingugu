"""What a TS/JS annotation or initialiser says about a value's class.

Used by the walk, which writes the references; the linker resolves them. A
reference is a ``(form, x, y)`` triple, with the forms

- ``n`` an instance of class ``x`` and ``a`` of class ``x.y`` (a namespace member);
- ``p`` a primitive or array, whose methods are not this repo's code;
- ``c`` whatever ``x()`` returns and ``d`` whatever ``x.y()`` returns;
- ``g`` whatever ``x.y()`` returns when ``y`` is an ORM finder (``await User.findByPk()``):
  an instance of ``x`` if it is an ORM model, else as ``d``;
- ``e`` whatever the member/call path ``y`` gives from base ``x`` (``this``, a name, or
  ``name()``): ``qr.manager``, ``this.ds.createQueryRunner()``; segments are ``a`` or ``a()``;
- ``v`` the value of the variable ``x`` (``return client``);
- ``u`` a value of unknown type (it still shadows an import of the same name).

Every walk here is a loop, never recursion: a hostile file can nest as deep as it likes.
"""

from __future__ import annotations

from .. import surface_orm as orm

Ref = tuple[str, str, str]

UNKNOWN: Ref = ("u", "", "")
PRIMITIVE: Ref = ("p", "", "")
_NULL = object()
_PRIM_TYPES = {"string", "number", "boolean", "bigint", "symbol"}
_NULLS = {"null", "undefined"}
# Not "object": an object literal can hold the repo's own methods, so it stays unknown.
_PRIM_VALUES = {"string", "template_string", "number", "array", "regex", "true", "false"}
_WRAPPERS = ("type_annotation", "parenthesized_type")
_FINDERS = orm.TS_STATIC_GETTERS
MAX_PATH = 12
RETURNED = "<return>"  # the pseudo-variable a function's returned values are typed under


def text(node) -> str:
    return node.text.decode("utf-8", "replace") if node is not None and node.text else ""


def _leaf(node) -> object:
    """The reference of one non-union type, ``_NULL`` for null/undefined, or None."""
    t = node.type
    if t == "generic_type":
        got = _return_type_of(node)
        if got is not None:
            return got
        node = node.child_by_field_name("name")
        t = node.type if node is not None else ""
    if t == "type_identifier":
        return "n", text(node), ""
    if t == "nested_type_identifier":
        mod, name = node.child_by_field_name("module"), node.child_by_field_name("name")
        if mod is not None and mod.type == "identifier" and name is not None:
            return "a", text(mod), text(name)
        return None
    if t == "predefined_type":
        return PRIMITIVE if text(node) in _PRIM_TYPES else None
    if t in ("array_type", "tuple_type"):
        return PRIMITIVE
    if t == "literal_type":
        return _NULL if text(node) in _NULLS else PRIMITIVE
    return None


def _return_type_of(node) -> Ref | None:
    """``ReturnType<typeof f>`` is whatever ``f()`` returns, else None."""
    name, args = node.child_by_field_name("name"), node.child_by_field_name("type_arguments")
    if text(name) != "ReturnType" or args is None or not args.named_children:
        return None
    query = args.named_children[0]
    if query.type == "type_query" and len(query.named_children) == 1:
        target = query.named_children[0]
        return ("c", text(target), "") if target.type == "identifier" else None
    return None


def ret_ref(node) -> Ref | None:
    """A declared return type's reference; ``Promise<T>`` is ``T`` (what ``await`` gives)."""
    inner = node
    while inner is not None and inner.type in _WRAPPERS and inner.named_children:
        inner = inner.named_children[0]
    if inner is not None and inner.type == "generic_type":
        args = inner.child_by_field_name("type_arguments")
        if text(inner.child_by_field_name("name")) == "Promise" and args is not None:
            return type_ref(args.named_children[0]) if args.named_children else None
    return type_ref(node)


def type_ref(node) -> Ref | None:
    """The reference an annotation (or a bare type node) names, else None.

    ``Store | null`` is ``Store``; a union of primitives is a primitive; any
    other union is not one class, so it names none."""
    leaves, stack = [], [node]
    while stack:
        n = stack.pop()
        if n is None:
            continue
        if n.type == "union_type" or n.type in _WRAPPERS:
            stack.extend(reversed(n.named_children))
        else:
            leaves.append(_leaf(n))
    refs = [r for r in leaves if r is not _NULL]
    if not refs or any(r is None for r in refs):
        return None
    if all(r == PRIMITIVE for r in refs):
        return PRIMITIVE
    return refs[0] if len(refs) == 1 else None  # type: ignore[return-value]


def value_ref(node) -> Ref | None:
    """The reference an initialiser implies: a literal, ``new X()``, ``x()``, ``x.y()``."""
    if node is None:
        return None
    t = node.type
    if t in _PRIM_VALUES:
        return PRIMITIVE
    if t in ("as_expression", "satisfies_expression") and node.named_children:
        return type_ref(node.named_children[-1])
    if t == "new_expression":
        return _callee_ref(node.child_by_field_name("constructor"), "n", "a")
    if t == "await_expression" and node.named_children:  # the value a promise resolves to
        return value_ref(node.named_children[0])
    if t == "call_expression":
        got = _callee_ref(node.child_by_field_name("function"), "c", "d")
        if got and got[0] == "d" and got[2] in _FINDERS:
            return ("g", got[1], got[2])
        return got or path_ref(node)
    if t == "member_expression":
        return path_ref(node)
    return None


def path_of(node) -> tuple[str, str] | None:
    """``(base, path)`` of a member/call chain: ``this.a.b().c`` is ``("this", "a.b().c")``.

    Only through a plain name, ``this`` or ``name()`` at the root, and parentheses, ``!`` and
    ``await``: an ``as`` cast, an index or any other root makes the chain unknown."""
    segs: list[str] = []
    cur = node
    for _ in range(MAX_PATH):
        if cur is None:
            return None
        t = cur.type
        if t in ("await_expression", "parenthesized_expression", "non_null_expression"):
            cur = cur.named_children[0] if cur.named_children else None
        elif t == "call_expression":
            fn = cur.child_by_field_name("function")
            if fn is not None and fn.type == "identifier" and text(fn).isidentifier():
                return (text(fn) + "()", ".".join(reversed(segs))) if segs else None
            prop = fn.child_by_field_name("property") if fn is not None else None
            if fn is None or fn.type != "member_expression" or not text(prop).isidentifier():
                return None
            segs.append(text(prop) + "()")
            cur = fn.child_by_field_name("object")
        elif t == "member_expression":
            prop = cur.child_by_field_name("property")
            if prop is None or prop.type != "property_identifier" or not text(prop).isidentifier():
                return None
            segs.append(text(prop))
            cur = cur.child_by_field_name("object")
        elif t in ("this", "identifier"):
            return (text(cur), ".".join(reversed(segs))) if segs else None
        else:
            return None
    return None


def return_ref(node) -> Ref:
    """What one ``return <expr>`` yields: a class, a call's result, a variable's, else unknown."""
    inner = node
    while inner is not None and inner.type in ("await_expression", "parenthesized_expression"):
        inner = inner.named_children[0] if inner.named_children else None
    if inner is not None and inner.type == "identifier" and text(inner).isidentifier():
        return "v", text(inner), ""
    return value_ref(inner) or UNKNOWN


def path_ref(node) -> Ref | None:
    got = path_of(node)
    return ("e", got[0], got[1]) if got else None


def _callee_ref(fn, bare: str, member: str) -> Ref | None:
    if fn is None:
        return None
    if fn.type == "identifier":
        return bare, text(fn), ""
    if fn.type == "member_expression":
        obj, prop = fn.child_by_field_name("object"), fn.child_by_field_name("property")
        if obj is not None and obj.type == "identifier" and prop is not None:
            return member, text(obj), text(prop)
    return None
