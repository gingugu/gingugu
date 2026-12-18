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
from functools import lru_cache

from . import sqlconst_walk as sqlc
from . import symbols_ext_walk as extw
from . import symbols_member as member
from . import symbols_path, symbols_refs
from .surface_mount_py import is_own
from .surface_walk_py import Surface

MODULE = "<module>"
_KINDS = {"function", "method", "class"}
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _str_at(rec: list, *idx: int) -> bool:
    return all(isinstance(rec[i], str) for i in idx)


def is_qual(name: object, module_ok: bool = False) -> bool:
    """A dotted identifier, as a walk writes a qualified name (or the module
    caller), in any language X-ray parses: Python and Go identifiers, plus the
    ``$`` TS/JS allows. Names are rendered into the agent's context, and a cache
    that could hold a newline could hold an instruction."""
    if type(name) is str:  # a cache repeats a name thousands of times: judge it once
        return _is_qual_str(name, module_ok)
    return _is_qual_raw(name, module_ok)


def _is_qual_raw(name: object, module_ok: bool) -> bool:
    if not isinstance(name, str):
        return False
    if module_ok and name == MODULE:
        return True
    return all(_is_ident(part) for part in name.split("."))


_is_qual_str = lru_cache(maxsize=1 << 18)(_is_qual_raw)


def _is_ident(part: str) -> bool:
    if part.isidentifier():
        return True
    # "$" is a letter in a JS name; "_" stands in so isidentifier judges the rest.
    return "$" in part and part.replace("$", "_").isidentifier()


def _is_def(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 4
        and _str_at(rec, 0, 1)
        and is_qual(rec[0])
        and rec[1] in _KINDS
        and _is_int(rec[2])
        and _is_int(rec[3])
    )


def _is_bind(rec: object) -> bool:
    if not isinstance(rec, list) or not rec or not isinstance(rec[0], str):
        return False
    if rec[0] == "i":
        return len(rec) == 3 and _str_at(rec, 1, 2)
    return rec[0] == "f" and len(rec) == 5 and _str_at(rec, 1, 3, 4) and _is_int(rec[2])


def _is_call(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 5
        and _str_at(rec, 0, 1, 2, 3)
        and is_qual(rec[0], module_ok=True)
        and rec[1] in ("n", "a", "s", "f", "t")
        and _is_int(rec[4])
        and (rec[1] not in ("f", "t") or member.is_member_call(rec))
    )


def _is_type(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 5
        and _str_at(rec, 0, 1, 2, 3, 4)
        and is_qual(rec[0], module_ok=True)
        and rec[2] in ("n", "a", "o")
    )


def _is_var(rec: object) -> bool:
    return (
        isinstance(rec, list)
        and len(rec) == 3
        and _str_at(rec, 0, 1, 2)
        and is_qual(rec[0], module_ok=True)
        and is_qual(rec[1])
        and "." not in rec[1]
        and is_qual(rec[2], module_ok=True)
    )


OPTIONAL = frozenset({"ext", "sqlk", "sqlu", "own"})  # left out of a file's records when empty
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


def walk(tree: ast.Module) -> dict:
    """Definitions, bindings, call sites and instance types, in source order."""
    defs: list[list] = []
    binds: list[list] = []
    calls: list[list] = []
    types: list[list] = []
    bases: list[list] = []
    other = 0
    surface = Surface(tree)
    refs = symbols_refs.Refs()
    ext, consts = extw.ExtWalk(), sqlc.SqlConsts(tree)
    paths = symbols_path.PathWalk(ext.records)

    def add_type(scope: str, var: str, ref: tuple[str, str, str] | None) -> None:
        if ref is not None:
            types.append([scope, var, *ref])
            ext.typed(scope, var, ref)

    # Frame: node, qual of the innermost def/class ("" at module level), whether
    # that qual is a class body, and the class whose method we are in (or None).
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
                ext.function(name, node)
                for a in _arg_nodes(node.args):
                    add_type(name, a.arg, member.type_ref(a.annotation))
                    ext.annotated(name, a.arg, a.annotation)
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
                rec := member.member_call(fn, scope, cls, node.lineno)
            ):
                calls.append(rec)
            elif isinstance(fn, ast.Attribute) and (pv := paths.receiver(fn, scope)):
                calls.append([scope, "a", pv, fn.attr, node.lineno])  # Path(x).write_text()
            else:
                other += 1
            refs.call(node, scope, cls, before if len(calls) > before else -1)
        elif isinstance(node, ast.Return):
            refs.returned(node.value, scope, cls)
        elif isinstance(node, ast.ExceptHandler):
            refs.skip(node.type)
        elif isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
            refs.stray(node, scope, cls)
        elif isinstance(node, ast.Assign):
            refs.assigned(node.value, scope, cls)
            types.extend(member.field_types(node, cls))
            types.extend(ext.assign(node, scope, cls))
            for t in node.targets:
                paths.derived(t, node.value, scope)
                if isinstance(t, ast.Name):
                    add_type(scope, t.id, member.type_ref(member.ctor(node.value)))
        elif isinstance(node, ast.AnnAssign):
            refs.assigned(node.value, scope, cls)
            types.extend(member.field_types(node, cls))
            if isinstance(node.target, ast.Name):
                add_type(scope, node.target.id, member.type_ref(node.annotation))
                ext.annotated(scope, node.target.id, node.annotation)
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                ext.with_item(item, scope)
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
    }
    return {k: v for k, v in found.items() if v or k not in OPTIONAL}
