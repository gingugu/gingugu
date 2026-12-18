"""X7d, Go: route-registering closures held in variables (``go_surface_walk``).

``addX := func() { m.Group("/x", ...) }`` takes the prefix of the group it is CALLED
in, not the one it is defined in. Rules:

- ``closures(fn)``: the single-assignment closure variables of ``fn`` that the function
  also uses, by name, as a call ``addX(...)`` or as a group body ``m.Group("/p", addX)``.
  A name assigned twice is ambiguous and left out; a closure never used keeps its
  definition-site walk (the caller skips only the literals returned here).
- ``call_env``: the env the body runs under at a call site. A parameter handed a tracked
  router takes that router's prefix and root; any other parameter shadows its outer name.
- Bounded: a closure already being expanded is not expanded again (recursion), and one
  function expands at most ``MAX_EXPAND`` call sites; past either the call adds nothing.
"""

from __future__ import annotations

from . import go_surface_route as route
from .go_surface_route import Env, args, chain, root_of, track, txt

MAX_EXPAND = 128
_ACTIVE = "~"  # env key: start bytes of the closure bodies being expanded


def closures(fn) -> dict[str, object]:
    """name -> function literal, for the closure variables of ``fn`` that are used."""
    found: dict[str, object] = {}
    dup: set[str] = set()
    uses: set[str] = set()
    stack = [fn]
    while stack:
        n = stack.pop()
        stack.extend(n.children)
        if n.type in ("short_var_declaration", "assignment_statement", "var_spec"):
            for name, val in _pairs(n):
                if val is not None and val.type == "func_literal" and name not in found:
                    found[name] = val
                else:
                    dup.add(name)
        elif n.type == "call_expression":
            f = n.child_by_field_name("function")
            if f is not None and f.type == "identifier":
                uses.add(txt(f))
            a = args(n)
            if len(a) > 1 and a[1].type == "identifier" and _is_group(f):
                uses.add(txt(a[1]))
    return {k: v for k, v in found.items() if k in uses and k not in dup}


def _is_group(f) -> bool:
    return (
        f is not None
        and f.type == "selector_expression"
        and txt(f.child_by_field_name("field")) == "Group"
    )


def _pairs(node) -> list[tuple[str, object]]:
    if node.type == "var_spec":
        names = list(node.children_by_field_name("name"))
        value = node.child_by_field_name("value")
        vals = list(value.named_children) if value is not None else []
    else:
        left, right = node.child_by_field_name("left"), node.child_by_field_name("right")
        names = list(left.named_children) if left is not None else []
        vals = list(right.named_children) if right is not None else []
    return [
        (txt(nm), vals[i] if len(vals) == len(names) else None)
        for i, nm in enumerate(names)
        if nm.type == "identifier"
    ]


def _begin(lit, env: Env, budget: list[int]) -> Env | None:
    """A copy of ``env`` marked as expanding ``lit``; None when it must not expand."""
    key = str(lit.start_byte)
    if budget[0] <= 0 or len(env) > route.MAX_ENV or key in env.get(_ACTIVE, "").split(","):
        return None
    budget[0] -= 1
    inner = dict(env)
    inner[_ACTIVE] = (env.get(_ACTIVE, "") + "," + key).lstrip(",")
    return inner


def _params(lit) -> list:
    """The parameter name nodes of ``lit`` in order (None for an unnamed one)."""
    ps = lit.child_by_field_name("parameters")
    out: list = []
    for p in ps.named_children if ps is not None else []:
        out.extend(list(p.children_by_field_name("name")) or [None])
    return out


def call_env(lit, call, env: Env, budget: list[int]) -> Env | None:
    """The env for ``lit``'s body at the call ``addX(args...)``, or None (no expansion)."""
    inner = _begin(lit, env, budget)
    if inner is None:
        return None
    given = args(call)
    for i, nm in enumerate(_params(lit)):
        if nm is None or nm.type != "identifier":
            continue
        name = txt(nm)
        for key in (name, "@" + name, "^" + name, "%" + name):
            inner.pop(key, None)
        a = given[i] if i < len(given) else None
        src = chain(a) if a is not None else None
        if src is not None and ("^" + src in env or "@" + src in env):
            track(inner, name, root_of(src, env), env.get(src, ""))
    return inner


def group_env(lit, call, env: Env, budget: list[int]) -> Env | None:
    """The env for ``lit``'s body when ``call`` is ``R.Group("/x", addX, mw...)``."""
    f = call.child_by_field_name("function")
    recv = chain(f.child_by_field_name("operand")) if _is_group(f) else None
    if recv is None:
        return None
    base = _begin(lit, env, budget)
    if base is None:
        return None
    a = args(call)
    prefix = env.get(recv, "")
    if route.depth(env) < route.MAX_DEPTH:
        prefix = route.group_prefix(recv, a, env)
    return route.scoped_env(recv, lit, prefix, True, base)
