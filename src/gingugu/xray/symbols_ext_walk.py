"""The Python walk's records about what an external class instance is (ORM sinks).

``symbols_walk`` types a variable from an annotation or a constructor; the database
forms need more, and each rides in ``ext``: ``[kind, scope, name, form, x, y]`` with
``(form, x, y)`` a type reference as ``type_ref`` makes it (``n`` ``x``, ``a`` ``x.y``):

- ``alias``: module-level ``NAME = Annotated[T, ...]`` - the name stands for ``T``
  (``SessionDep = Annotated[Session, Depends(get_db)]``).
- ``targ``: ``name`` is annotated ``G[T, ...]`` - its first type argument is ``T``
  (``factory: sessionmaker[Session]``).
- ``ret``: function ``scope`` is annotated ``(Async)Generator/Iterator/ContextManager
  [T, ...]`` - what a ``with`` on a call of it yields is ``T``. ``name`` is "".
- ``derived``: ``with <call> as name`` - ``name`` is what that call yields: form "n"
  the call ``x()``, form "a" the call ``x.y()``.
- ``made``: ``name = <call>`` - ``name`` is what that call returns (``surface_orm.RETURNS``
  or a repo function's ``rtype``): forms "n" ``x()``, "a" ``x.y()``, "c" ``x(...)()``, "s"
  ``self.x()``, "t" ``self.x.y()``, and "d" the field ``y`` of variable ``x`` (a chain hop).
  A ``with <call> as name`` writes one too, beside its ``derived``.
- ``rtype``: function ``scope`` is annotated ``-> T`` (not a generator); ``name`` is "".

Beside them, ``Assign`` adds type records through ``assign``: ``self.f = v`` where ``v``
is typed in the scope (a field from a typed parameter), and Django's
``v = Model.objects.get(...)`` / ``v, _ = Model.objects.get_or_create(...)`` as form
``o`` (``x`` the model, ``y`` the manager method). Like the rest of the walk this reads
one file's bytes alone.
"""

from __future__ import annotations

import ast

from . import surface_orm as orm
from .symbols_member import Ref, type_ref

MODULE = "<module>"
KINDS = ("alias", "targ", "ret", "derived", "pathy", "made", "rtype")
MAX_EXT = 2_000


def _last(expr: ast.expr) -> str | None:
    if isinstance(expr, ast.Name):
        return expr.id
    return expr.attr if isinstance(expr, ast.Attribute) else None


def _first_arg(expr: ast.expr | None) -> ast.expr | None:
    if not isinstance(expr, ast.Subscript):
        return None
    inner = expr.slice
    return inner.elts[0] if isinstance(inner, ast.Tuple) and inner.elts else inner


def targ(annotation: ast.expr | None) -> Ref | None:
    """The first type argument of a generic annotation (not Annotated/Optional)."""
    if isinstance(annotation, ast.Subscript) and _last(annotation.value) not in (
        "Annotated",
        "Optional",
    ):
        arg = _first_arg(annotation)
        return type_ref(arg) if arg is not None else None
    return None


def ret(annotation: ast.expr | None) -> Ref | None:
    """``T`` of a Generator/Iterator/ContextManager return annotation."""
    if isinstance(annotation, ast.Subscript) and _last(annotation.value) in orm.GENERATORS:
        return type_ref(_first_arg(annotation))
    return None


class ExtWalk:
    def __init__(self) -> None:
        self.records: list[list] = []
        self._known: dict[tuple[str, str], Ref] = {}

    def _add(self, kind: str, scope: str, name: str, ref: Ref | tuple) -> None:
        if len(self.records) < MAX_EXT:
            self.records.append([kind, scope, name, *ref])

    def typed(self, scope: str, var: str, ref: Ref) -> None:
        self._known[(scope, var)] = ref

    def function(self, qual: str, node: ast.AST) -> None:
        ref = ret(getattr(node, "returns", None))
        if ref is not None:
            self._add("ret", qual, "", ref)
        elif (ref := type_ref(getattr(node, "returns", None))) is not None:
            self._add("rtype", qual, "", ref)

    def annotated(self, scope: str, var: str, annotation: ast.expr | None) -> None:
        ref = targ(annotation)
        if ref is not None:
            self._add("targ", scope, var, ref)

    def with_item(self, item: ast.withitem, scope: str, cls: str | None = None) -> None:
        var, call = item.optional_vars, item.context_expr
        if not (isinstance(var, ast.Name) and isinstance(call, ast.Call)):
            return
        ref = callee(call.func, cls)
        if ref is None:
            return
        if ref[0] in ("n", "a"):
            self._add("derived", scope, var.id, ref)
        self._add("made", scope, var.id, ref)  # typed by ``rtypes`` (``with f() as s``, f -> T)

    def made(self, var: ast.expr, value: ast.expr, scope: str, cls: str | None = None) -> None:
        """``var = f()`` / ``x.f()`` / ``x(...)()``: ``var`` is what the call returns."""
        call = value.value if isinstance(value, ast.Await) else value
        if not (isinstance(var, ast.Name) and isinstance(call, ast.Call)):
            return
        fn = call.func
        if ref := callee(fn, cls):
            self._add("made", scope, var.id, ref)
        elif isinstance(fn, ast.Call) and isinstance(fn.func, ast.Name):
            self._add("made", scope, var.id, ("c", fn.func.id, ""))

    def _typed_operand(self, value: ast.expr, scope: str) -> Ref | None:
        """The one type of ``v`` or ``a or b`` when each name in it is typed in ``scope``."""
        ops = (
            value.values
            if isinstance(value, ast.BoolOp) and isinstance(value.op, ast.Or)
            else [value]
        )
        refs = {self._known.get((scope, o.id)) for o in ops if isinstance(o, ast.Name)}
        refs.discard(None)
        return refs.pop() if len(refs) == 1 else None

    def assign(self, node: ast.Assign, scope: str, cls: str | None) -> list[list]:
        """Type records an assignment adds beyond ``symbols_walk``'s own."""
        value, found = node.value, []
        first = node.targets[0] if len(node.targets) == 1 else None
        if first is not None:
            self.made(first, value, scope, cls)
        if scope == MODULE and isinstance(first, ast.Name):
            if isinstance(value, ast.Subscript) and _last(value.value) == "Annotated":
                ref = type_ref(value)
                if ref is not None:
                    self._add("alias", MODULE, first.id, ref)
        for t in node.targets:
            if cls and isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name):
                if t.value.id in ("self", "cls") and (ref := self._typed_operand(value, scope)):
                    found.append([cls, t.attr, *ref])
        return found + _getter(node, scope)


def _getter(node: ast.Assign, scope: str) -> list[list]:
    """``v = X.objects.get(...)``: ``v`` holds an ``X`` (form ``o``)."""
    call = node.value
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)):
        return []
    mgr = call.func.value
    if not (isinstance(mgr, ast.Attribute) and mgr.attr == "objects"):
        return []
    if not isinstance(mgr.value, ast.Name) or len(node.targets) != 1:
        return []
    target, meth, var = node.targets[0], call.func.attr, None
    if isinstance(target, ast.Name) and meth in orm.PY_GETTERS:
        var = target.id
    elif isinstance(target, ast.Tuple) and meth in orm.PY_PAIR_GETTERS:
        head = target.elts[0] if target.elts else None
        var = head.id if isinstance(head, ast.Name) else None
    return [] if var is None else [[scope, var, "o", mgr.value.id, meth]]


def callee(fn: ast.expr, cls: str | None) -> Ref | None:
    """The callee of a call a ``made`` record names: ``f()`` n, ``mod.f()`` a, ``self.f()`` s
    (``x`` the field), ``self.f.m()`` t (``x`` the field, ``y`` ``m``)."""
    if isinstance(fn, ast.Name):
        return "n", fn.id, ""
    if not isinstance(fn, ast.Attribute):
        return None
    inner = fn.value
    own = ("self", "cls")
    if isinstance(inner, ast.Name):
        return ("s", fn.attr, "") if cls and inner.id in own else ("a", inner.id, fn.attr)
    if cls and isinstance(inner, ast.Attribute) and isinstance(inner.value, ast.Name):
        return ("t", inner.attr, fn.attr) if inner.value.id in own else None
    return None


def is_ext(rec: object) -> bool:
    from .symbols_walk import is_qual

    if not (isinstance(rec, list) and len(rec) == 6 and rec[0] in KINDS):
        return False
    kind, scope, name, form, x, y = rec
    if not (isinstance(scope, str) and is_qual(scope, module_ok=True)):
        return False
    if not (
        isinstance(name, str) and (name == "" if kind in ("ret", "rtype") else name.isidentifier())
    ):
        return False
    if not (isinstance(x, str) and x.isidentifier() and len(x) <= 512):
        return False
    if kind == "pathy" and form == "v":  # a variable the value derives from (symbols_path)
        return y == ""
    if kind == "pathy" and form == "f":  # a field ``x.y`` of a variable
        return isinstance(y, str) and y.isidentifier()
    if form == "c":  # ``x(...)()``: only a ``made`` has it
        return kind == "made" and y == ""
    if form in ("s", "t", "d"):  # only a ``made`` has them: see ``callee`` and ``Chains``
        ok = kind == "made" and isinstance(y, str)
        return ok and (y == "" if form == "s" else y.isidentifier())
    return (form == "n" and y == "") or (form == "a" and isinstance(y, str) and y.isidentifier())
