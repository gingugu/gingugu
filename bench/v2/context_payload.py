"""Session-start payload benchmark: replay real ``memory_context`` calls.

Measures the two things the resume field + size budget change exists to move,
on the frozen snapshot, before and after:

- **size**: characters of the JSON payload the client receives. Claude Code saves
  an MCP text result over 50,000 characters to a file instead of showing it
  (code.claude.com/docs/en/mcp, "MCP output limits and warnings").
- **resume position**: for each loaded namespace that has one, where the
  newest live ``resume``-tagged memory lands (1-based), and how many *older*
  resume notes are presented above it.

Deterministic and free: no LLM. The snapshot is copied first because the
handler writes (touches, query log, activation), and calls replay in the order
they were made.

    python -m bench.v2.context_payload --db bench/local/v2/brain-bench-2026-12-15.db \
        --out bench/local/v2/context-baseline.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sqlite3
import statistics
import tempfile
from pathlib import Path

SPILL_CHARS = 50_000
RESUME_TAG = "resume"
# A memory is a resume note when it carries ALL of these. ``resume`` alone is
# noisy (measured 2026-12-17: it also tags job-search resumes, rules about
# resumes, reflections and on-hold notes); session-end notes add ``start-here``.
RESUME_TAGS = (RESUME_TAG, "start-here")


def real_calls(db: Path) -> list[tuple[str, str]]:
    """Distinct (namespaces, task_hint) context calls, oldest first."""
    conn = sqlite3.connect(f"file:{db}?immutable=1", uri=True)
    rows = conn.execute(
        "SELECT namespaces, query, MIN(created_at) FROM query_log WHERE tool = 'context' "
        "GROUP BY namespaces, query ORDER BY MIN(created_at)"
    ).fetchall()
    conn.close()
    out = []
    for ns, query, _ in rows:
        names = json.loads(ns) if ns.startswith("[") else ns.split(",")
        out.append((",".join(n.strip() for n in names), query))
    return out


def newest_resumes(conn: sqlite3.Connection) -> dict[str, tuple[str, str]]:
    """Namespace name -> (id, title) of its current resume note.

    Candidates carry every tag in ``RESUME_TAGS``; each is resolved to the
    newest live head of its supersedes chain, because the head need not keep the
    tags (measured: gingugu's 12-11 head of a resume chain carries neither).
    The newest head by ``created_at`` wins per namespace.
    """
    from gingugu.supersession import resolve_heads

    ids = [
        r[0]
        for r in conn.execute(
            f"SELECT m.id FROM memories m WHERE {_has_all_tags('m')} "
            "AND m.confidence != 'deprecated'",
            RESUME_TAGS,
        )
    ]
    heads = resolve_heads(conn, ids)
    head_ids = {heads.get(i, i) for i in ids}
    best: dict[str, tuple[str, str, str]] = {}
    for hid in head_ids:
        name, created, title = conn.execute(
            "SELECT n.name, m.created_at, m.title FROM memories m "
            "JOIN namespaces n ON n.id = m.namespace_id WHERE m.id = ?",
            (hid,),
        ).fetchone()
        if name not in best or created > best[name][1]:
            best[name] = (hid, created, title)
    return {name: (hid, title) for name, (hid, _, title) in best.items()}


def _has_all_tags(alias: str) -> str:
    marks = ",".join("?" * len(RESUME_TAGS))
    return (
        f"(SELECT COUNT(DISTINCT t.name) FROM memory_tags mt JOIN tags t ON t.id = mt.tag_id "
        f"WHERE mt.memory_id = {alias}.id AND t.name IN ({marks})) = {len(RESUME_TAGS)}"
    )


def resume_ids(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(f"SELECT m.id FROM memories m WHERE {_has_all_tags('m')}", RESUME_TAGS)
    return {r[0] for r in rows}


def measure(payload: dict, ns_names: list[str], newest: dict, all_resume: set[str]) -> dict:
    text = json.dumps(payload)
    mems = payload.get("memories", [])
    ids = [m["id"] for m in mems]
    # Pins never enter the ranking, so they are the memories with no score.
    pins = [m for m in mems if "score" not in m]
    row: dict = {
        "chars": len(text),
        "count": len(mems),
        "pin_chars": sum(len(json.dumps(m)) for m in pins),
        "spill": len(text) > SPILL_CHARS,
        "resume": {},
    }
    for name in ns_names:
        if name not in newest:
            continue
        rid, _ = newest[name]
        pos = ids.index(rid) + 1 if rid in ids else None
        above = ids[: pos - 1] if pos else ids
        served = (payload.get("resume") or {}).get(name) or {}
        row["resume"][name] = {
            # After the resume field shipped the note is served by identity,
            # so "delivered" is the pass criterion and position should be None.
            "delivered": served.get("id") == rid,
            "position": pos,
            "older_resumes_above": sum(1 for i in above if i in all_resume and i != rid),
        }
    return row


def summarize(rows: list[dict]) -> dict:
    chars = sorted(r["chars"] for r in rows)
    res = [v for r in rows for v in r["resume"].values()]
    found = [v["position"] for v in res if v["position"]]

    def pct(xs, p):
        return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None

    return {
        "calls": len(rows),
        "chars_median": statistics.median(chars),
        "chars_p90": pct(chars, 0.9),
        "chars_max": chars[-1],
        "spill_rate": sum(r["spill"] for r in rows) / len(rows),
        "over_24k_rate": sum(r["chars"] > 24_000 for r in rows) / len(rows),
        "pin_chars_median": statistics.median(r["pin_chars"] for r in rows),
        "resume_cases": len(res),
        "resume_delivered_rate": (sum(v["delivered"] for v in res) / len(res) if res else None),
        "older_resumes_in_ranked": sum(v["older_resumes_above"] for v in res),
        "resume_found_rate": len(found) / len(res) if res else None,
        "resume_top3_rate": sum(p <= 3 for p in found) / len(res) if res else None,
        "resume_position_median": statistics.median(found) if found else None,
        "older_resumes_above_mean": (
            sum(v["older_resumes_above"] for v in res) / len(res) if res else None
        ),
    }


async def replay(
    db_copy: Path, calls: list[tuple[str, str]], compact: bool
) -> tuple[list[dict], dict]:
    os.environ["MEMORY_DB_PATH"] = str(db_copy)
    from gingugu.server import build

    server, ctx = build()
    newest = newest_resumes(ctx.conn)
    all_resume = resume_ids(ctx.conn)
    rows = []
    for ns, hint in calls:
        result = await server.call_tool(
            "memory_context", {"namespace": ns, "task_hint": hint, "compact": compact}
        )
        payload = json.loads(result.content[0].text)
        row = measure(payload, ns.split(","), newest, all_resume)
        row.update(namespaces=ns, task_hint=hint)
        rows.append(row)
    return rows, {k: v[1][:120] for k, v in newest.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--full", action="store_true", help="compact=false (default: compact)")
    args = ap.parse_args()
    calls = real_calls(args.db)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "brain.db"
        shutil.copy(args.db, copy)
        rows, picked = asyncio.run(replay(copy, calls, compact=not args.full))
    report = {"compact": not args.full, "summary": summarize(rows), "resume_picked": picked}
    args.out.write_text(json.dumps({**report, "rows": rows}, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
