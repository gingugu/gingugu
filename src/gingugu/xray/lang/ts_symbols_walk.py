"""The AST half of the TS/JS symbol graph: one parsed tree in, JSON-safe records out.

Like ``symbols_walk`` for Python this depends on the file's bytes alone, so the
result is cached by content and ``ts_symbols.link`` resolves it repo-wide later.
Records (lists, so a JSON round trip is the identity):

- def:    ``[qual, kind, line, end]``; kind is "function", "method" or "class".
- bind:   ``["i", local, spec]`` (namespace import, ``const x = require(spec)``) or
  ``["f", local, spec, name]`` (named, aliased or default import - name "default" -
  and a destructured require).
- call:   ``[caller, form, x, y, line]``; form "n" is ``x()`` (and ``new x()``), "a" is
  ``x.y()`` on a bare name, "s" is ``this.y()`` in a class, ``x`` being the class.
  Any other shape (chains, ``super()``, ``import()``) is only counted in ``other``.
- entries, sql, mounts: the X7d surface records of ``ts_surface_walk`` (see
  ``surface_records``); factories: ``factory_records``.
- refs, params: values used as values and def parameters (``ts_symbols_refs``).
- decls:  ``[scope, name]``, a variable declared by name (``ts_surface_mounts``); a
  ``module.exports = x`` is an export record of the default.
- type:   ``[scope, var, form, x, y]``, the forms of ``ts_symbols_types``.
- type with var ``<return>``: one per ``return <expr>`` in a function (``return_ref``).
- ret:    ``[qual, form, x, y]``, a function's declared return type (n, a or p; ``Promise<T>``
  is ``T``).
- impls:  ``[type, form, x, y]`` per ``implements`` / interface ``extends`` name
  (``ts_symbols_impls``); an ``interface`` is a def of kind "class".
- export: ``[name, spec, orig]``; a spec means a re-export of ``orig`` from it, and
  name "*" is ``export *``; with no spec it is a local ``export {orig as name}`` or
  the default export (name "default"). ``export default {f, g: h}`` adds one
  ``["default.f", "", "f"]`` / ``["default.g", "", "h"]`` per property naming a name.

Anonymous functions and callbacks open no scope: their calls belong to the
enclosing definition. The walk is a loop over an explicit stack, and a file
that failed to parse still yields whatever tree-sitter recovered.
"""

from __future__ import annotations

from ..symbols_walk import MODULE, is_qual
from . import ts_symbols_impls
from . import ts_symbols_orm_walk as orm_walk
from .ts_surface_mounts import module_export
from .ts_surface_walk import Surface
from .ts_symbols_binds import Binds
from .ts_symbols_refs import TsRefs
from .ts_symbols_types import RETURNED, UNKNOWN, ret_ref, return_ref, text, type_ref, value_ref
from .ts_symbols_valid import valid

__all__ = ["valid", "walk"]

_DECLS = ("function_declaration", "generator_function_declaration")
_EXPRS = ("function_expression", "function", "generator_function", "arrow_function")
_CLASSES = ("class_declaration", "abstract_class_declaration", "class", "interface_declaration")
_NAMES = ("identifier", "property_identifier", "type_identifier")

Frame = tuple  # (node, qual, in_class, cls, alias)


def _ident(node) -> str | None:
    """The text of a plain identifier node that may head a qualified name, else None."""
    if node is None or node.type not in _NAMES:
        return None
    name = text(node)
    return name if is_qual(name) and "." not in name else None


class _Records(Binds):
    def __init__(self) -> None:
        self.defs: list[list] = []
        self.binds: list[list] = []
        self.calls: list[list] = []
        self.types: list[list] = []
        self.rets: list[list] = []
        self.exports: list[list] = []
        self.bases: list[list] = []
        self.impls: list[list] = []
        self.chains: list[list] = []
        self.other = 0
        self.surface = Surface()
        self.refs = TsRefs()

    def result(self) -> dict:
        entries, sql, mounts = self.surface.result()
        return {
            "defs": self.defs,
            "binds": self.binds,
            "calls": self.calls,
            "types": self.types,
            "rets": self.rets,
            "exports": self.exports,
            "bases": self.bases,
            "impls": self.impls,
            "chains": self.chains,
            "other": self.other + self.refs.dropped,
            "refs": self.refs.refs,
            "params": self.refs.params,
            "factories": self.surface.factory_records(),
            "entries": entries,
            "sql": sql,
            "mounts": mounts,
            "decls": self.surface.mounts.decls,
        }

    def params(self, fn, scope: str) -> None:
        """Type each plain parameter in ``scope``: by annotation, else unknown."""
        single = fn.child_by_field_name("parameter")
        group = fn.child_by_field_name("parameters")
        for p in ([single] if single is not None else []) + (
            group.named_children if group is not None else []
        ):
            if p.type == "assignment_pattern":
                p = p.child_by_field_name("left")
            pattern, ann = p, None
            if p is not None and p.type in ("required_parameter", "optional_parameter"):
                pattern, ann = p.child_by_field_name("pattern"), p.child_by_field_name("type")
            if pattern is not None and pattern.type == "identifier":
                ref = type_ref(ann) if ann is not None else None
                self.types.append([scope, text(pattern), *(ref or UNKNOWN)])

    def declarator(self, node, scope: str) -> None:
        """A variable's type, or the binding ``require`` makes of it."""
        name, value = node.child_by_field_name("name"), node.child_by_field_name("value")
        if name is None:
            return
        spec = self._require(value)
        if spec is not None:
            self._bind_require(name, spec)
        elif name.type == "identifier":
            ann = node.child_by_field_name("type")
            ref = (type_ref(ann) if ann is not None else None) or value_ref(value)
            self.types.append([scope, text(name), *(ref or UNKNOWN)])

    def call(self, node, scope: str, cls: str | None) -> None:
        is_new = node.type == "new_expression"
        fn = node.child_by_field_name("constructor" if is_new else "function")
        line = node.start_point[0] + 1
        if fn is not None and fn.type == "identifier":
            self.calls.append([scope, "n", text(fn), "", line])
            return
        obj = fn.child_by_field_name("object") if fn is not None else None
        if fn is None or fn.type != "member_expression" or obj is None:
            self.other += 1
            return
        prop = text(fn.child_by_field_name("property"))
        if obj.type == "this" and cls is not None:
            self.calls.append([scope, "s", cls, prop, line])
        elif obj.type == "identifier":
            self.calls.append([scope, "a", text(obj), prop, line])
        else:
            self.other += 1
            if len(self.chains) < orm_walk.MAX_CHAINS:
                self.chains.extend(orm_walk.chain(fn, scope, cls, line))


def _def_of(node, in_class: str | None, alias: str | None) -> tuple[str | None, str]:
    """The name and kind of a definition this node opens, else (None, "")."""
    t = node.type
    if t in _DECLS:
        return _ident(node.child_by_field_name("name")), "function"
    if t in _EXPRS:
        return alias, ("method" if in_class is not None and alias else "function")
    if t in _CLASSES:
        return _ident(node.child_by_field_name("name")), "class"
    if t == "method_definition" and in_class is not None:
        return _ident(node.child_by_field_name("name")), "method"
    return None, ""


def walk(tree) -> dict:
    """Definitions, bindings, call sites, types and exports, in source order."""
    rec = _Records()
    # Frame: node, qual of the innermost def ("" at module level), the class whose body
    # this node sits directly in, the class `this` means, and the name a function
    # expression takes from its variable.
    stack: list[Frame] = [(tree.root_node, "", None, None, None)]
    while stack:
        node, qual, in_class, cls, alias = stack.pop()
        t = node.type
        scope = qual or MODULE
        kids = node.children
        is_fn = t in _DECLS or t in _EXPRS or t == "method_definition"
        name, kind = _def_of(node, in_class, alias)
        if is_fn and not (name is None and t == "method_definition"):
            body_cls = (
                in_class
                if t == "method_definition" or (t in _EXPRS and in_class is not None)
                else (cls if t == "arrow_function" else None)
            )
            inner = f"{qual}.{name}" if name and qual else (name or qual)
            if name:
                rec.defs.append([inner, kind, node.start_point[0] + 1, node.end_point[0] + 1])
                ret = ret_ref(node.child_by_field_name("return_type"))
                if ret is not None:
                    rec.rets.append([inner, *ret])
            rec.params(node, inner or MODULE)
            rec.types.extend(orm_walk.field_types(node, in_class, scope))
            if name:
                rec.surface.mounts.params(node, inner)
            rec.refs.function(node, inner, body_cls, bool(name))
            stack.extend((c, inner, None, body_cls, None) for c in reversed(kids))
            continue
        if name and kind == "class":
            inner = f"{qual}.{name}" if qual else name
            rec.defs.append([inner, "class", node.start_point[0] + 1, node.end_point[0] + 1])
            rec.bases.extend(orm_walk.bases(node, inner))
            rec.impls.extend(ts_symbols_impls.impls(node, inner))
            body = node.child_by_field_name("body")
            for c in reversed(kids):
                stack.append(
                    (c, inner, inner, inner, None) if c == body else (c, qual, None, cls, None)
                )
            continue
        if t == "variable_declarator":
            rec.surface.declarator(node, scope)
            value = node.child_by_field_name("value")
            rec.refs.assigned(value, scope, cls)
            var = _ident(node.child_by_field_name("name"))
            if value is not None and value.type in _EXPRS and var is not None:
                for c in reversed(kids):
                    stack.append((c, qual, None, cls, var if c == value else None))
                continue
            rec.declarator(node, scope)
        elif t == "import_statement":
            rec.imports(node)
        elif t == "export_statement":
            rec.export(node)
            if node.parent is not None and node.parent.type == "program":
                rec.surface.export(node)
        elif t in ("call_expression", "new_expression"):
            before = len(rec.calls)
            rec.call(node, scope, cls)
            rec.refs.call(node, scope, cls, before if len(rec.calls) > before else -1)
            if t == "call_expression":
                rec.surface.call(node, scope, cls)
        elif t == "return_statement":
            rec.refs.returned(next(iter(node.named_children), None), scope, cls)
            if qual:  # what the function returns, for one with no declared return type
                value = next(iter(node.named_children), None)
                rec.types.append([scope, RETURNED, *return_ref(value)])
        elif t in ("object", "array"):
            rec.refs.stray(node, scope, cls)
        elif t == "assignment_expression":
            rec.refs.assigned(node.child_by_field_name("right"), scope, cls)
            rec.types.extend(orm_walk.this_field(node, cls))
            exported = module_export(node)
            if exported:
                rec.exports.append(["default", "", exported])
        elif t == "public_field_definition":
            rec.types.extend(orm_walk.field_types(node, in_class, scope))
            value = node.child_by_field_name("value")
            field = _ident(node.child_by_field_name("name"))
            if in_class is not None and value is not None and value.type in _EXPRS and field:
                # a field arrow is its own member definition, ``Class.field``
                for c in reversed(kids):
                    own = c == value
                    stack.append((c, qual, in_class if own else None, cls, field if own else None))
                continue
        elif t == "class_body" and in_class is not None:
            rec.surface.class_body(node, in_class)
        member_of = in_class if t == "class_body" else None  # members of a named class
        stack.extend((c, qual, member_of, cls, None) for c in reversed(kids))
    return rec.result()
