"""``gingugu dream bands`` - the governance-band table from a shell.

Slice 1 of governance bands exists to show the table before anything acts on
it, so this reads the brain the machine actually uses: the local database when
it is local, the remote brain's ``memory_dream(action="bands")`` when it is not
(``dream_remote.fetch``, the same path as ``gingugu dream``). Both produce the
tool's payload, and one renderer prints it, so the shell and the tool cannot
disagree. Nothing here writes.
"""

from __future__ import annotations

import json
import sys

from . import bands, dream_remote, remote
from .config import load_config, setup_logging

PROG = "gingugu dream bands"

USAGE = """\
gingugu dream bands - the governance-band table for the dream proposal queue

Usage:
  gingugu dream bands [namespace] [--json]

One row per proposal class: its band, its accept/reject record and the 90%
Wilson interval of its accept rate. Read-only: nothing is suppressed, reordered
or pre-filled yet. On a machine whose brain is remote, the brain answers.

Arguments:
  namespace   Only proposals staged in this namespace. Omit for the whole store.

Options:
  --json      Emit the memory_dream bands payload instead of the table.
  -h, --help  Show this help and exit.
"""

# Rows a later slice would act on come first: suppress, then pre-fill, then rank.
_ORDER = {bands.SUPPRESS: 0, bands.B2: 1, bands.B1: 2, bands.B0: 3}
_COLUMNS = ("BAND", "DECIDED", "ACC", "REJ", "PEND", "STREAK", "RATE (90%)", "CLASS")


def legend(params: dict) -> list[str]:
    """The band rules, worded from the live parameters."""
    n_up, n_min = params["n_up"], params["n_min"]
    return [
        f"B0 review: the default, and every class under {n_min} decided.",
        f"B1 ranked: {n_up} straight accepts since the last reject.",
        f"B2 pre-fill: {2 * n_up} straight accepts since the last reject.",
        f"S suppress: {params['suppress_n_min']}+ decided, the latest a reject, and the "
        f"accept rate's upper bound at or below {params['suppress_upper']:.2f}.",
        "RATE is the 90% Wilson interval of the accept rate.",
    ]


def render(payload: dict) -> str:
    """The table for ``payload``: the memory_dream bands answer."""
    classes = payload.get("classes") or []
    if not classes:
        return (
            "governance bands: no proposals yet. `gingugu dream` stages them; "
            "decide them with the memory_dream tool."
        )
    decided = sum(c["decided"] for c in classes)
    pending = sum(c["pending"] for c in classes)
    head = (
        f"governance bands: {len(classes)} classes, {decided} decided, {pending} pending "
        "- read-only: nothing is suppressed, reordered or pre-filled yet"
    )
    rows = [
        (
            dream_remote.told(c["band"]),
            str(c["decided"]),
            str(c["accepted"]),
            str(c["rejected"]),
            str(c["pending"]),
            str(c["streak"]),
            f"{c['wilson_lower']:.2f}-{c['wilson_upper']:.2f}",
            dream_remote.told(c["class"]),
        )
        for c in sorted(
            classes, key=lambda c: (_ORDER.get(c["band"], 9), -c["decided"], c["class"])
        )
    ]
    widths = [max(len(r[i]) for r in [_COLUMNS, *rows]) for i in range(len(_COLUMNS) - 1)]
    table = [
        "  ".join([*(cell.ljust(w) for cell, w in zip(r[:-1], widths, strict=True)), r[-1]])
        for r in [_COLUMNS, *rows]
    ]
    return "\n".join([head, "", *table, "", *legend(payload["params"])])


def _usage_error(message: str) -> int:
    print(f"{PROG}: {message}\n", file=sys.stderr)
    print(USAGE, file=sys.stderr)
    return 2


def _local(config, namespace: str | None) -> dict | None:
    from .database import Database
    from .namespaces import NamespaceManager

    conn = Database(config.db_path).connect()
    namespace_id = None
    if namespace:
        ns = NamespaceManager(conn, config).get(namespace)
        if ns is None:
            print(f"{PROG}: namespace {namespace!r} not found", file=sys.stderr)
            return None
        namespace_id = ns.id
    return {
        "ok": True,
        "classes": bands.compute(conn, namespace_id=namespace_id),
        "params": bands.PARAMS,
    }


def main(args: list[str]) -> int:
    """``args`` are what follows ``gingugu dream bands``."""
    if "-h" in args or "--help" in args:
        print(USAGE)
        return 0
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    if unknown := [a for a in args if a.startswith("-")]:
        return _usage_error(f"unknown option {unknown[0]!r}")
    if len(args) > 1:
        return _usage_error(f"unexpected arguments {args[1:]}")
    namespace = args[0] if args else None

    config = load_config()
    setup_logging(config.log_level)
    try:
        target = remote.active()
    except ValueError as exc:
        print(f"{PROG}: {exc}", file=sys.stderr)
        return 1
    if target is not None:
        arguments = {"action": "bands", **({"namespace": namespace} if namespace else {})}
        payload = dream_remote.fetch(target.url, config, arguments, prog=PROG)
    else:
        payload = _local(config, namespace)
    if payload is None:
        return 1
    print(json.dumps(payload, indent=2) if as_json else render(payload))
    return 0
