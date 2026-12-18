"""The ``factories`` walk record of the TS/JS and Go symbol walks.

``[scope, label, form, x, y, line, method, route, recv]`` - a route registration
whose handler argument is a call (``app.get("/x", makeX(s))``,
``http.HandleFunc("/x", derive("s"))``): the call's callee is ``x`` (form "n"),
``x.y`` (form "a") or ``this.y`` (form "s", ``x`` the class, TS only), the other fields as
in an ``entries`` record of the same registration (``surface_records``).

The linker reads it two ways. When the same registration also has an entry (its
handler was found inside the wrappers), the callee is the outermost wrapper and
becomes one more start node of that entry. When it has none, the callee is a
factory: it becomes an entry whose handler is the callee, if it resolves to a repo
definition, and is dropped otherwise. Kept apart from ``entries`` because that
record's shape is pinned.
"""

from __future__ import annotations

from .. import surface_records as rec

FORMS = ("n", "a", "s")
MAX_PER_FILE = 2000


def is_factory(r: object, lang: str) -> bool:
    if not (isinstance(r, list) and len(r) == 9) or r[2] not in FORMS:
        return False
    return rec.is_entry([*r[:6], 0, 0, *r[6:]], lang)


def valid(raw: dict, lang: str) -> bool:
    found = raw.get("factories")
    return (
        isinstance(found, list)
        and len(found) <= MAX_PER_FILE
        and all(is_factory(r, lang) for r in found)
    )


def as_entry(r: list) -> list:
    """The entry record a promoted factory is: the callee as a handler by name."""
    return [*r[:6], 0, 0, *r[6:]]


def same_site(entry: list, r: list) -> bool:
    """Whether an ``entries`` record is the same registration as factory ``r``."""
    return [*entry[:2], *entry[5:6], *entry[8:]] == [*r[:2], *r[5:6], *r[6:]]
