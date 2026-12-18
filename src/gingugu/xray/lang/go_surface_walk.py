"""X7d, Go: the entry and built-SQL records of one parsed file (``surface_records``).

A second pass over the tree ``go_symbols_walk`` already walked, so it reuses that
walk's names for functions (``scopes``: node span -> qual, ``None`` for a function
the symbol graph does not name). Rules:

- ``func main`` in package ``main`` is an entry (form "d", on its own line).
- A call whose callee is a selector chain over identifiers (``http.HandleFunc``,
  ``s.mux.HandleFunc``) that ``entry_kind`` knows registers handlers: every function
  literal argument after the first (form "i"), plus the last argument when it is a
  name (``h``) or ``x.y`` on a bare name.
- A query method (``SQL_METHODS["go"]``) handed a built string is flagged
  (``go_surface_sql``).
- ``m.Combo(path).Get(h).Post(h2)`` is one entry per chained verb (same path and line),
  each with that verb's last argument as handler; a closure variable that is called is walked
  at each call site, under that site's group (``go_surface_closures``).
"""

from __future__ import annotations

from .. import surface_catalog as cat
from .. import surface_records as rec
from ..symbols_walk import MODULE
from . import factory_records
from . import go_surface_closures as clo
from . import go_surface_mounts as mnt
from . import go_surface_recv as recv_types
from . import go_surface_route as route
from . import go_surface_sql as sqlm
from .go_surface_route import args as _args
from .go_surface_route import chain as _chain
from .go_surface_route import txt as _txt

_FUNCS = ("function_declaration", "method_declaration")
_WRAP_DEPTH = 4


def _line(n) -> int:
    return n.start_point[0] + 1


def _wrapped(call) -> tuple | None:
    """The handler a wrapping call holds: its first argument, through at most 4
    nested calls. (form, x, y, start line, end line), or None."""
    for _ in range(_WRAP_DEPTH):
        a = _args(call)[:1]
        h = a[0] if a else None
        if h is None:
            return None
        if h.type == "identifier":
            return "n", _txt(h), "", 0, 0
        if h.type == "selector_expression":
            op = h.child_by_field_name("operand")
            if op is not None and op.type == "identifier":
                return "a", _txt(op), _txt(h.child_by_field_name("field")), 0, 0
            return None
        if h.type == "func_literal":
            return "i", "", "", _line(h), h.end_point[0] + 1
        if h.type != "call_expression":
            return None
        call = h
    return None


def _callee(call) -> tuple[str, str, str] | None:
    """``(form, x, y)`` of what ``call`` calls: ``f`` or ``x.f`` on a bare name."""
    f = call.child_by_field_name("function")
    if f is not None and f.type == "identifier":
        return "n", _txt(f), ""
    op = f.child_by_field_name("operand") if f is not None else None
    if f is not None and f.type == "selector_expression" and op is not None:
        if op.type == "identifier":
            return "a", _txt(op), _txt(f.child_by_field_name("field"))
    return None


_COMBO_VERBS = frozenset(("Get", "Post", "Put", "Patch", "Delete", "Head", "Options"))


def _combo_verbs(call) -> list[tuple[str, list]]:
    """(verb, its arguments) per verb chained onto ``m.Combo(path)``, in order."""
    out: list[tuple[str, list]] = []
    node = call
    while len(out) < 8:
        sel = node.parent
        if sel is None or sel.type != "selector_expression":
            break
        if sel.child_by_field_name("operand") != node:
            break
        outer = sel.parent
        verb = _txt(sel.child_by_field_name("field"))
        if outer is None or outer.type != "call_expression" or verb not in _COMBO_VERBS:
            break
        if outer.child_by_field_name("function") != sel:
            break
        out.append((verb, _args(outer)))
        node = outer
    return out


def _handlers(
    call, label: str, scope: str, env: route.Env, found: list[list], fn=None, tables=None
) -> list[list]:
    """The entry records of one registering call; its wrapping callee, if the last
    argument is a call, goes to ``found`` (``factory_records``)."""
    args = _args(call)
    first = args[0] if args else None

    def barred() -> bool:
        return recv_types.is_context(fn, first) or (
            tables is not None and recv_types.non_router(fn, label, tables)
        )

    if not route.is_route(label, args, barred):
        return []
    method, path = route.entry_route(label, args, env)
    if label.rsplit(".", 1)[-1] != "Combo":
        return _emit(call, label, scope, env, found, args, args, method, path)
    out: list[list] = []  # one entry per chained verb, each with its own handler
    for verb, vargs in _combo_verbs(call):
        out += _emit(call, label, scope, env, found, args, [None, *vargs], verb.upper(), path)
    return out


def _emit(call, label, scope, env, found, args, hargs, method, path) -> list[list]:
    """The entry records for handler arguments ``hargs`` (``args`` itself, or a Combo
    verb's own arguments behind a placeholder); the verb's LAST argument is its handler."""
    line = _line(call)
    out: list[list] = []
    for a in hargs[1:] if hargs is args else hargs[-1:]:
        if a.type == "func_literal":
            out.append([scope, label, "i", "", "", line, _line(a), a.end_point[0] + 1])
    last = hargs[-1] if len(hargs) > 1 else None
    if last is not None and last.type == "identifier":
        out.append([scope, label, "n", _txt(last), "", line, 0, 0])
    elif last is not None and last.type == "selector_expression":
        op = last.child_by_field_name("operand")
        if op is not None and op.type == "identifier":
            fld = _txt(last.child_by_field_name("field"))
            out.append([scope, label, "a", _txt(op), fld, line, 0, 0])
    if last is not None and last.type == "call_expression":
        wrapped = _wrapped(last)
        if wrapped is not None:
            out.append([scope, label, *wrapped[:3], line, *wrapped[3:]])
    recv = mnt.recv_of(label, env)
    if last is not None and last.type == "call_expression" and _callee(last) is not None:
        made = [scope, label, *_callee(last), line, method, path, recv]
        found.extend([made] if factory_records.is_factory(made, "go") else [])
    out = [r + [method, path, recv] for r in out]
    return [r for r in out if rec.is_entry(r, "go")]


def _once(records: list[list]) -> list[list]:
    """``records`` without exact repeats (a closure walked at two call sites of one group)."""
    return list({tuple(r): r for r in records}.values())


def _closure_calls(call, f, held: dict, env: route.Env, budget: list[int]) -> list[tuple]:
    """(body literal, env) per closure variable ``call`` calls or takes as a group body."""
    out: list[tuple] = []
    if f is not None and f.type == "identifier" and _txt(f) in held:
        lit = held[_txt(f)]
        inner = clo.call_env(lit, call, env, budget)
        if inner is not None:
            out.append((lit, inner))
    a = _args(call)
    if len(a) > 1 and a[1].type == "identifier" and a[1].text.decode() in held:
        lit = held[_txt(a[1])]
        inner = clo.group_env(lit, call, env, budget)
        if inner is not None:
            out.append((lit, inner))
    return out


def surface(root, pkg: str, scopes: dict) -> dict:
    """``{"entries": [...], "sql": [...], "mounts": [...]}`` in source order; ``scopes`` maps each
    function node's ``(start_byte, end_byte)`` to the qual the symbol walk gave it."""
    entries: list[list] = []
    factories: list[list] = []
    sql: list[list] = []
    mounts: list[list] = []
    tables = recv_types.file_tables(root)
    cache: dict[tuple, sqlm.Assigns] = {}
    lit_env: dict[tuple, route.Env] = {}  # chi closure span -> env its body runs under
    stack: list[tuple[object, str | None, object, route.Env]] = [(root, MODULE, None, {})]
    held: dict[int, dict] = {}  # function start -> its used closure variables
    skip: set[tuple] = set()  # spans of closure bodies walked at their call sites instead
    budget = [0]  # call sites the current function may still expand
    while stack:
        node, scope, fn, env = stack.pop()
        if node.type in _FUNCS:
            scope, fn, env = scopes.get((node.start_byte, node.end_byte)), node, {}
            held[node.start_byte] = clo.closures(node)
            skip.update((v.start_byte, v.end_byte) for v in held[node.start_byte].values())
            budget[0] = clo.MAX_EXPAND
            mnt.bind_params(node, env)
            is_main = node.type == "function_declaration" and pkg == "main"
            if scope is not None and is_main and _txt(node.child_by_field_name("name")) == "main":
                entries.append([MODULE, "main", "d", "main", "", _line(node), 0, 0, "", "", ""])
        elif node.type == "func_literal":
            if (node.start_byte, node.end_byte) in skip:
                continue
            env = lit_env.pop((node.start_byte, node.end_byte), env)
        elif node.type in ("short_var_declaration", "assignment_statement", "var_spec"):
            route.bind(node, env)
        elif node.type == "call_expression" and scope is not None:
            scoped = route.literal_env(node, env)
            if scoped is not None:
                lit_env[scoped[0]] = scoped[1]
            mounts.extend(mnt.mounts(node, scope, env))
            f = node.child_by_field_name("function")
            for body, inner in _closure_calls(
                node, f, held.get(fn.start_byte if fn is not None else -1, {}), env, budget
            ):
                stack.extend((c, scope, fn, inner) for c in reversed(body.children))
            if f is not None and f.type == "selector_expression":
                label = _chain(f)
                if label and cat.entry_kind("go", label):
                    entries.extend(_handlers(node, label, scope, env, factories, fn, tables))
                if _txt(f.child_by_field_name("field")) in cat.SQL_METHODS["go"]:
                    key = (fn.start_byte, fn.end_byte) if fn is not None else ()
                    if key not in cache:
                        cache[key] = sqlm.assigns(fn) if fn is not None else {}
                    if sqlm.flag(node, cache[key]):
                        sql.append([scope, _line(node)])
        stack.extend((c, scope, fn, env) for c in reversed(node.children))
    return {
        "entries": _once(entries),
        "sql": _once(sql),
        "mounts": _once(mounts),
        "factories": factories[: factory_records.MAX_PER_FILE],
    }
