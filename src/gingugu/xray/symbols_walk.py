"""The AST half of the symbol graph: one parsed file in, JSON-safe records out.

Like ``resolve_walk`` this depends on the file's bytes alone - never on where
the file sits or what else is in the repo - so the result is cached by content
and ``symbols.link`` resolves it against the repo later.

Records (lists, so a JSON round trip is the identity):

- def:  ``[qual, kind, line, end]``; kind is "function", "method" or "class".
- bind: ``["i", local, dotted]`` or ``["f", local, level, module, name]``.
- call: ``[caller, form, x, y, line]``; form "n" is ``x()``, "a" is ``x.y()``
  on a bare name, "s" is ``self.y()``/``cls.y()`` in a method, ``x`` being the
  class. "f" is ``x.f.m()`` on a bare name (``y`` is ``f.m``), "t" is
  ``self.f.m()``/``cls.f.m()`` in a method (``x`` the class, ``y`` ``f.m``). Calls
  on anything else are only counted in ``other``.
- type: ``[scope, var, form, x, y]``; ``var`` holds an instance of class ``x``
  (form "n") or ``x.y`` (form "a"). A method's ``self.f = T(...)``/``self.f: T``
  is one too, scoped to the class: ``[class, f, ...]``.
- bases: ``[class, form, x, y]`` - a base class the walk can name, like a type.
- consts: ``[name, value]`` - a module-level string constant a route may use.
- entries, sql, mounts: the X7d attack-surface records, see ``surface_records``;
  built by ``surface_walk_py``.
- refs, params: a def or class used as a value, and a def's parameters; see
  ``symbols_refs``.
- ext, sqlk, sqlu: ORM receiver types (``symbols_ext_walk``) and SQL held in module constants
  (``sqlconst_walk``); a key is left out of a file's records when it is empty.
- var: ``[scope, name, home]``; ``name`` is a router receiver or mounted child used
  in ``scope`` and assigned in ``home`` (``scope`` or one enclosing it); see
  ``surface_mount_py``.
"""

from __future__ import annotations

import ast

from . import sqlconst_walk as sqlc
from . import symbols_call, symbols_path, symbols_refs
from . import symbols_ext_walk as extw
from . import symbols_member as member
from .surface_mount_py import is_own
from .surface_walk_py import Surface
from .symbols_shape import (  # noqa: F401
    _is_bind,
    _is_call,
    _is_def,
    _is_int,
    _is_type,
    _is_var,
    _str_at,
    is_qual,
)

MODULE = "<module>"
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


OPTIONAL = frozenset(
    {"ext", "sqlk", "sqlu", "own", "stores"}
)  # left out of a file's records when empty
_CHECKS = {
    "defs": _is_def,
    "binds": _is_bind,
    "calls": _is_call,
    "types": _is_type,
    "vars": _is_var,
    "bases": member.is_bases,
    "consts": member.is_const,
    "refs": symbols_refs.is_ref,
    "params": symbols_refs.is_params,
    "ext": extw.is_ext,
    "sqlk": sqlc.is_k,
    "sqlu": sqlc.is_u,
    "own": is_own,
    "stores": symbols_refs.is_store,
}


def valid(raw: object) -> bool:
    """Whether ``raw`` is exactly the shape ``walk`` returns (the cache is untrusted)."""
    from .surface_records import KEYS  # surface_records imports us
    from .surface_records import valid as surface_valid

    need = {*_CHECKS, *KEYS, "other"} - OPTIONAL
    if not isinstance(raw, dict) or not need <= set(raw) <= need | OPTIONAL:
        return False
    if not _is_int(raw["other"]):
        return False
    checks = ((k, f) for k, f in _CHECKS.items() if k in raw)
    if not all(isinstance(raw[k], list) and all(f(r) for r in raw[k]) for k, f in checks):
        return False
    return symbols_refs.sites_in_range(raw) and surface_valid(raw, "python")


def _arg_nodes(args: ast.arguments) -> list[ast.arg]:
    found = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    return found + [a for a in (args.vararg, args.kwarg) if a is not None]


def _stored(
    targets: list, value: ast.expr | None, scope: str, cls: str | None, pnames: dict
) -> list[list]:
    """``self.attr = param`` in ``cls.__init__``, as ``stores`` records."""
    if cls is None or scope != f"{cls}.__init__" or not isinstance(value, ast.Name):
        return []
    return [
        [cls, t.attr, value.id]
        for t in targets
        if isinstance(t, ast.Attribute)
        and isinstance(t.value, ast.Name)
        and t.value.id == "self"
        and value.id in pnames.get(scope, ())
    ]


def walk(tree: ast.Module) -> dict:
    """Definitions, bindings, call sites and instance types, in source order."""
    defs: list[list] = []
    binds: list[list] = []
    calls: list[list] = []
    types: list[list] = []
    bases: list[list] = []
    stores: list[list] = []
    other = 0
    surface = Surface(tree)
    refs = symbols_refs.Refs()
    ext, consts = extw.ExtWalk(), sqlc.SqlConsts(tree)
    paths = symbols_path.PathWalk(ext.records)
    chains = symbols_call.Chains(paths, ext.records)

    def add_type(scope: str, var: str, ref: tuple[str, str, str] | None) -> None:
        if ref is not None:
            types.append([scope, var, *ref])
            ext.typed(scope, var, ref)

    # Frame: node, qual of the innermost def/class ("" at module level), whether
    # that qual is a class body, and the class whose method we are in (or None).
    pnames: dict[str, set[str]] = {}
    skipped: set[int] = set()  # default lambdas, walked as defs of their own
    stack: list[tuple[ast.AST, str, bool, str | None]] = [(tree, "", False, None)]
    while stack:
        node, qual, in_class, cls = stack.pop()
        scope = qual or MODULE
        inner: list[tuple[ast.AST, str, bool, str | None]] = []
        outer: list[ast.AST] = []
        if isinstance(node, _DEFS) or isinstance(node, ast.ClassDef):
            name = f"{qual}.{node.name}" if qual else node.name
            is_class = isinstance(node, ast.ClassDef)
            kind = "class" if is_class else ("method" if in_class else "function")
            first = min([d.lineno for d in node.decorator_list] + [node.lineno])
            defs.append([name, kind, first, node.end_lineno or node.lineno])
            surface.definition(node, scope, name)
            if is_class:
                bases.extend(member.bases(node, name))
                outer = [*node.decorator_list, *node.bases, *node.keywords]
                inner = [(c, name, True, None) for c in node.body]
            else:
                outer = [*node.decorator_list, node.args, node.returns]
                body_cls = qual if in_class else cls
                inner = [(c, name, False, body_cls) for c in node.body]
                refs.define(name, node.args)
                pnames[name] = {a.arg for a in _arg_nodes(node.args)}
                for pname, lam in symbols_refs.defaults(node.args):
                    # a default lambda is a value bound to its parameter, not code of the
                    # scope that declares the def (see symbols_stored)
                    lq = f"{name}.__default_{pname}"
                    defs.append([lq, "function", lam.lineno, lam.end_lineno or lam.lineno])
                    inner.append((lam, lq, False, body_cls))
                    skipped.add(id(lam))
                if in_class:
                    types.extend(member.property_type(node, qual))
                ext.function(name, node)
                refs.annotation(node.returns)
                for a in _arg_nodes(node.args):
                    refs.annotation(a.annotation)
                    add_type(name, a.arg, member.type_ref(a.annotation))
                    ext.annotated(name, a.arg, a.annotation)
            if not is_class:
                outer = [c for c in outer if c is not node.args]
                outer += [c for c in ast.iter_child_nodes(node.args) if id(c) not in skipped]
            stack.extend((c, qual, in_class, cls) for c in reversed(outer) if c is not None)
            stack.extend(reversed(inner))
            continue
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.asname:
                    binds.append(["i", a.asname, a.name])
                else:
                    binds.append(["i", a.name.split(".")[0], a.name.split(".")[0]])
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                if a.name != "*":
                    binds.append(["f", a.asname or a.name, node.level, node.module or "", a.name])
        elif isinstance(node, ast.Call):
            fn = node.func
            surface.call(node, scope, cls)
            before = len(calls)
            if isinstance(fn, ast.Name):
                calls.append([scope, "n", fn.id, "", node.lineno])
            elif isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name):
                base = fn.value.id
                if cls is not None and base in ("self", "cls"):
                    calls.append([scope, "s", cls, fn.attr, node.lineno])
                else:
                    calls.append([scope, "a", base, fn.attr, node.lineno])
            elif isinstance(fn, ast.Attribute) and (
                rec := chains.call(fn, scope, cls, node.lineno)
            ):
                calls.append(rec)
            else:
                other += 1
            refs.call(node, scope, cls, before if len(calls) > before else -1)
        elif isinstance(node, ast.Return):
            refs.returned(node.value, scope, cls)
        elif isinstance(node, ast.ExceptHandler):
            refs.skip(node.type)
        elif isinstance(node, ast.Compare):
            refs.compared(node)
        elif isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
            refs.stray(node, scope, cls)
        elif isinstance(node, ast.Assign):
            refs.assigned(node.value, scope, cls)
            stores.extend(_stored(node.targets, node.value, scope, cls, pnames))
            types.extend(member.field_types(node, cls))
            types.extend(ext.assign(node, scope, cls))
            for t in node.targets:
                paths.derived(t, node.value, scope)
                if isinstance(t, ast.Name):
                    add_type(scope, t.id, member.type_ref(member.ctor(node.value)))
        elif isinstance(node, ast.AnnAssign):
            refs.annotation(node.annotation)
            refs.assigned(node.value, scope, cls)
            stores.extend(_stored([node.target], node.value, scope, cls, pnames))
            types.extend(member.field_types(node, cls))
            if isinstance(node.target, ast.Name):
                add_type(scope, node.target.id, member.type_ref(node.annotation))
                ext.annotated(scope, node.target.id, node.annotation)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                ext.with_item(item, scope, cls)
                if isinstance(item.optional_vars, ast.Name):
                    add_type(
                        scope,
                        item.optional_vars.id,
                        member.type_ref(member.ctor(item.context_expr)),
                    )
        elif isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load):
            consts.use(node, scope)
        children = list(ast.iter_child_nodes(node))
        stack.extend((c, qual, in_class, cls) for c in reversed(children))
    found = {
        "defs": defs,
        "binds": binds,
        "calls": calls,
        "types": types,
        "bases": bases,
        "consts": surface.consts,
        "refs": refs.refs,
        "params": refs.params,
        "other": other + refs.dropped,
        "entries": surface.entries,
        "sql": surface.sql,
        "mounts": surface.mounts,
        "vars": surface.vars,
        "ext": ext.records,
        "sqlk": consts.records,
        "sqlu": consts.used,
        "own": surface.own,
        "stores": stores,
    }
    return {k: v for k, v in found.items() if v or k not in OPTIONAL}
