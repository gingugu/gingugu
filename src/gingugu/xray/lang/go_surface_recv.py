"""X7d, Go: is the receiver of a non-literal-path call a router? (``go_surface_walk``).

A call such as ``s.userCache.Delete(ctx, key)`` has a verb name and two arguments but is
no route: its receiver is a cache. Only a *known* non-router is excluded; an unknown
receiver keeps the non-literal form. One file is all the walk sees, so:

- a type is a router when its name looks like one (``Router``, ``Group``, ``Engine``,
  ``Echo``, ``Mux``) or it comes from a known router package (``chi``, ``gin``, ...);
- any other ``pkg.T`` is a non-router (``*cache.Cache``);
- a type of this file is a non-router only when this file defines the verb on it.

The receiver's type comes from the method receiver, a parameter, or a field of a struct
declared in this file (``s.userCache`` with ``userCache *cache.Cache``).
"""

from __future__ import annotations

import re

from .go_surface_route import txt

_ROUTERISH = re.compile(r"Router|Group|Engine|Echo|Mux")
_ROUTER_PKGS = frozenset(
    "chi gin echo fiber mux httprouter iris martini web router buffalo beego goji bone http "
    "gorilla macaron flamingo".split()
)
Tables = tuple[dict, dict]  # ({(struct, field): type}, {struct: {method, ...}})


def base(t) -> str:
    """``cache.Cache`` for ``*cache.Cache``/``[]T``-free type text; "" for anything odd."""
    s = txt(t).lstrip("*&").strip()
    s = re.sub(r"\[.*\]$", "", s)  # generic arguments
    return s if re.fullmatch(r"[A-Za-z_][\w]*(\.[A-Za-z_]\w*)?", s) else ""


def file_tables(root) -> Tables:
    """Struct field types and each type's method names, from the file's top level."""
    fields: dict = {}
    methods: dict = {}
    for n in root.children:
        if n.type == "method_declaration":
            r = n.child_by_field_name("receiver")
            p = r.named_children[0] if r is not None and r.named_children else None
            t = base(p.child_by_field_name("type")) if p is not None else ""
            if t:
                methods.setdefault(t, set()).add(txt(n.child_by_field_name("name")))
        elif n.type == "type_declaration":
            for spec in n.named_children:
                body = spec.child_by_field_name("type")
                if spec.type != "type_spec" or body is None or body.type != "struct_type":
                    continue
                for lst in body.named_children:
                    for fd in lst.named_children if lst.type == "field_declaration_list" else ():
                        t = base(fd.child_by_field_name("type"))
                        for nm in fd.children_by_field_name("name"):
                            fields[(txt(spec.child_by_field_name("name")), txt(nm))] = t
    return fields, methods


def _param_type(fn, name: str) -> str:
    """The base type of the method receiver or parameter ``name`` of ``fn``, else ""."""
    lists = [fn.child_by_field_name("receiver"), fn.child_by_field_name("parameters")]
    for lst in lists:
        for p in lst.named_children if lst is not None else ():
            if any(txt(nm) == name for nm in p.children_by_field_name("name")):
                return base(p.child_by_field_name("type"))
    return ""


def is_context(fn, first) -> bool:
    """Whether the call's first argument is a context value."""
    if first.type != "identifier" or fn is None:
        return False
    name = txt(first)
    kind = _param_type(fn, name)
    if name == "ctx":
        return not kind or kind.endswith("Context")
    return kind.endswith("Context")


def _known_type(fn, recv: str, tables: Tables) -> str:
    parts = recv.split(".")
    t = _param_type(fn, parts[0]) if fn is not None else ""
    for field in parts[1:]:
        t = tables[0].get((t, field), "") if t else ""
    return t


def non_router(fn, label: str, tables: Tables) -> bool:
    """Whether the receiver of ``label`` (``a.b.Verb``) is typed as a known non-router."""
    recv, _, verb = label.rpartition(".")
    if not recv or fn is None:
        return False
    t = _known_type(fn, recv, tables)
    if not t or _ROUTERISH.search(t):
        return False
    if "." in t:
        return t.split(".")[0] not in _ROUTER_PKGS
    return verb in tables[1].get(t, ())

