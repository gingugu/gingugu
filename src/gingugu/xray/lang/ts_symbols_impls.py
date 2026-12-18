"""The TS/JS walk's ``impls`` records: the interfaces a type declares it implements.

``[type, form, x, y]``, shaped like ``bases`` (form "n" ``x``, or "a" ``x.y``): one per
name in a class's ``implements A, B`` and per name in an interface's ``extends A, B``.
``ts_dispatch`` reads them with ``bases`` (``extends`` of a class) to find, for an
interface or abstract class, every repo type below it. A name that is not a plain
identifier or a namespace member (a call, an intersection) is not guessed.
"""

from __future__ import annotations

from .ts_symbols_orm_walk import is_base
from .ts_symbols_types import type_ref

MAX_IMPLS = 16
_CLAUSES = ("implements_clause", "extends_type_clause")


def impls(node, qual: str) -> list[list]:
    """The ``impls`` records of the class or interface ``node``."""
    found: list[list] = []
    clauses = []
    for part in node.children:
        if part.type == "class_heritage":
            clauses.extend(c for c in part.named_children if c.type in _CLAUSES)
        elif part.type in _CLAUSES:
            clauses.append(part)
    for clause in clauses:
        for t in clause.named_children:
            ref = type_ref(t)
            rec = [qual, *ref] if ref is not None and ref[0] in ("n", "a") else None
            if rec is not None and is_base(rec) and len(found) < MAX_IMPLS:
                found.append(rec)
    return found


is_impl = is_base
