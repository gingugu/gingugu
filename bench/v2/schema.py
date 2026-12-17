"""The v2 question record and its JSONL file format.

One JSON object per line so question sets diff cleanly and can be appended to.
Loading validates hard: a silently malformed question would poison every
metric computed from it.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

TRACKS = ("A", "B", "C", "D", "E")


@dataclass(frozen=True)
class Question:
    id: str
    track: str
    query: str
    namespaces: tuple[str, ...] = ()
    asked_at: str | None = None
    source: str | None = None


def save_questions(path: Path, questions: list[Question]) -> None:
    """Write questions as JSONL, one per line."""
    lines = [json.dumps(asdict(q), ensure_ascii=False) for q in questions]
    Path(path).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def load_questions(path: Path) -> list[Question]:
    """Read and validate a JSONL question file; ValueError on any bad row."""
    out: list[Question] = []
    seen: set[str] = set()
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
            q = Question(
                id=raw["id"],
                track=raw["track"],
                query=raw["query"],
                namespaces=tuple(raw.get("namespaces") or ()),
                asked_at=raw.get("asked_at"),
                source=raw.get("source"),
            )
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError(f"line {n}: bad question row ({exc})") from exc
        if q.track not in TRACKS:
            raise ValueError(f"line {n}: unknown track {q.track!r}")
        if not q.query.strip():
            raise ValueError(f"line {n}: blank query")
        if q.id in seen:
            raise ValueError(f"line {n}: duplicate id {q.id!r}")
        seen.add(q.id)
        out.append(q)
    return out
