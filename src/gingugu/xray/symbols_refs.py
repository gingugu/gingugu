"""The Python symbol walk's value-use records: a def or class used as a value.

``symbols_walk`` records calls only; a callback handed to a call, a dict of
handlers, a returned closure or a called parameter leave no call edge. Two more
records say what the call graph cannot (see ``symbols_flow`` for the linker):

- refs: ``[scope, form, x, y, line, ctx, site, pos, kw]`` - a name (form "n"),
  ``x.y`` on a bare name ("a") or ``self.y``/``cls.y`` in a method ("s", ``x`` the
  class) used as a value, never as a call's callee. ``ctx`` is "arg" (an argument,
  or inside a dict/list/tuple/set literal that is one), "elem" (in such a literal
  elsewhere), "ret" (a return value), "assign" (right side of an assignment) or "new"
  (the callee of a call that is itself an argument: ``register(Widget())``, with the
  outer call's site/pos/kw. Never a call or value edge; the linker reads it only to
  see an instance of a class reach an external call).
  ``site`` is the index into this file's ``calls`` of the call it is an argument
  of, else -1; ``pos`` its positional index (-1 for a keyword); ``kw`` the keyword.
- stores: ``[class, attr, param]`` - ``self.attr = param`` in ``class.__init__``
- params: ``[qual, [names...]]`` - a def's positional parameters in order (posonly,
  args, then kwonly; ``self``/``cls`` included), so the linker can map ``pos``/``kw``.

At most ``MAX_REFS`` refs a file; past that they are dropped and ``other`` counts them.
"""

from __future__ import annotations

import ast

MAX_REFS = 5_000
CTXS = ("arg", "elem", "ret", "assign", "new")
_LITERALS = (ast.List, ast.Tuple, ast.Set, ast.Dict)
NOWHERE = (-1, -1, "")  # (site, pos, kw) of a value that is not a call's argument


def _ident(v: object) -> bool:
    return isinstance(v, str) and len(v) <= 512 and v.isidentifier()


def is_ref(rec: object) -> bool:
    from .symbols_walk import _is_int, is_qual

    if not (isinstance(rec, list) and len(rec) == 9):
        return False
    scope, form, x, y, line, ctx, site, pos, kw = rec
    if not (isinstance(scope, str) and is_qual(scope, module_ok=True) and ctx in CTXS):
        return False
    if form == "n":
        ok = _ident(x) and y == ""
    elif form == "a":
        ok = _ident(x) and _ident(y)
    else:
        ok = form == "s" and isinstance(x, str) and is_qual(x) and _ident(y)
    ints = _is_int(line) and all(
        isinstance(v, int) and not isinstance(v, bool) for v in (site, pos)
    )
    return ok and ints and site >= -1 and pos >= -1 and (kw == "" or _ident(kw))


def is_params(rec: object) -> bool:
    from .symbols_walk import is_qual

    return (
        isinstance(rec, list)
        and len(rec) == 2
        and isinstance(rec[0], str)
        and is_qual(rec[0])
        and isinstance(rec[1], list)
        and 0 < len(rec[1]) <= 255
        and all(_ident(n) for n in rec[1])
    )


def is_store(rec: object) -> bool:
    """``[class, attr, param]``: ``self.attr = param`` in ``class.__init__``."""
    from .symbols_walk import is_qual

    return (
        isinstance(rec, list)
        and len(rec) == 3
        and isinstance(rec[0], str)
        and is_qual(rec[0])
        and _ident(rec[1])
        and _ident(rec[2])
    )


def defaults(args: ast.arguments) -> list[tuple[str, ast.Lambda]]:
    """The lambdas that are a parameter's default, with the parameter's name."""
    pos = [*args.posonlyargs, *args.args]
    pairs = list(zip(pos[len(pos) - len(args.defaults) :], args.defaults, strict=False))
    pairs += list(zip(args.kwonlyargs, args.kw_defaults, strict=False))
    return [(a.arg, d) for a, d in pairs if isinstance(d, ast.Lambda)]


def sites_in_range(raw: dict) -> bool:
    """Every ref's ``site`` names a call of the same file (or -1)."""
    return all(r[6] < len(raw["calls"]) for r in raw["refs"]) and len(raw["refs"]) <= MAX_REFS


class Refs:
    """Collects ``refs`` and ``params`` as ``symbols_walk.walk`` visits the tree."""

    def __init__(self) -> None:
        self.refs: list[list] = []
        self.params: list[list] = []
        self.dropped = 0
        self._done: set[int] = set()  # literals already read through their parent

    def define(self, qual: str, args: ast.arguments) -> None:
        names = [a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs)]
        if names:
            self.params.append([qual, names])

    def annotation(self, node: ast.AST | None) -> None:
        """A type annotation is never a value: its literals (``tuple[App, str]``,
        ``Callable[[A], B]``) are not read as value uses. A call inside one is
        (``Annotated[str, Depends(get_db)]``), and what is inside it stays read."""
        if node is None or isinstance(node, ast.Call):
            return
        if isinstance(node, _LITERALS):
            self._done.add(id(node))
        for child in ast.iter_child_nodes(node):
            self.annotation(child)

    def call(self, node: ast.Call, scope: str, cls: str | None, site: int) -> None:
        if isinstance(node.func, ast.Name) and node.func.id in ("isinstance", "issubclass"):
            for arg in node.args:  # a type check names a class, it does not use it
                self.skip(arg)
            return
        for i, arg in enumerate(node.args):
            if not isinstance(arg, ast.Starred):
                self.value(arg, "arg", scope, cls, (site, i, ""))
        for kw in node.keywords:
            if kw.arg is not None:
                self.value(kw.value, "arg", scope, cls, (site, -1, kw.arg))

    def assigned(self, value: ast.expr | None, scope: str, cls: str | None) -> None:
        if value is not None:
            self.value(value, "assign", scope, cls, NOWHERE)

    def returned(self, value: ast.expr | None, scope: str, cls: str | None) -> None:
        if value is not None:
            self.value(value, "ret", scope, cls, NOWHERE)

    def skip(self, node: ast.AST | None) -> None:
        """A tuple that is not a value (``except (A, B)``)."""
        if node is not None:
            self._done.add(id(node))

    def compared(self, node: ast.Compare) -> None:
        """A comparison reads its operands, it does not use them: a list display
        compared against (``m in [a, b]``) is not a value either."""
        for operand in (node.left, *node.comparators):
            if isinstance(operand, (ast.List, ast.Tuple, ast.Set)):
                self._done.add(id(operand))

    def stray(self, node: ast.AST, scope: str, cls: str | None) -> None:
        """A literal no call, return or assignment took: its elements are ``elem``."""
        stored = isinstance(getattr(node, "ctx", None), ast.Store)
        if id(node) not in self._done and not stored:
            self.value(node, "elem", scope, cls, NOWHERE)  # type: ignore[arg-type]

    def value(self, expr: ast.expr, ctx: str, scope: str, cls: str | None, at: tuple) -> None:
        if isinstance(expr, _LITERALS):
            self._done.add(id(expr))
            items = (
                [*(k for k in expr.keys if k), *expr.values]
                if isinstance(expr, ast.Dict)
                else expr.elts
            )
            for item in items:
                self.value(item, "arg" if ctx == "arg" else "elem", scope, cls, at)
        elif isinstance(expr, ast.Call) and ctx == "arg":
            self.value(expr.func, "new", scope, cls, at)
        elif isinstance(expr, ast.IfExp):
            self.value(expr.body, ctx, scope, cls, at)
            self.value(expr.orelse, ctx, scope, cls, at)
        elif isinstance(expr, ast.Name):
            self._add(scope, "n", expr.id, "", expr, ctx, at)
        elif isinstance(expr, ast.Attribute) and isinstance(expr.value, ast.Name):
            base = expr.value.id
            if cls is not None and base in ("self", "cls"):
                self._add(scope, "s", cls, expr.attr, expr, ctx, at)
            else:
                self._add(scope, "a", base, expr.attr, expr, ctx, at)

    def _add(self, scope: str, form: str, x: str, y: str, node: ast.expr, ctx: str, at: tuple):
        if len(x) > 512 or len(y) > 512:
            return  # a name the cache would refuse
        if len(self.refs) >= MAX_REFS:
            self.dropped += 1
        else:
            self.refs.append([scope, form, x, y, node.lineno, ctx, *at])
