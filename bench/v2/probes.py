"""Track D: the unique-phrase probes from ``bench/probes.py``, in the v2 pipeline.

A probe asks for a phrase that occurs in exactly one memory of its namespace,
and the generator proves that by scanning every row. So the label is a fact,
not a judgment, and the track runs with no LLM: it is scored CLOSED-WORLD.
Every memory a retriever returns other than the target counts as grade 0, so
``unjudged@10`` is always 0 and nothing is ever lazily judged.

Closed-world is a deliberate trade. A sibling that happens to mention the same
topic scores 0 here even if a judge would call it partly relevant. That makes
the track a strict "find THIS memory" test, which is what the probe means.

Rows are split by ``kind`` (head, middle, tail: where in the target the phrase
was taken). The embedder truncates at 512 tokens, so a falling tail row against
a steady head row is that defect, not a ranking change. Read the per-kind rows.

Track D lives in its own files (``d_questions.jsonl``, ``d_labels.json``,
``report-d.json``) so adding it never rewrites the judged A/B/C set.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Mapping, Sequence
from pathlib import Path

from bench import probes as v1_probes
from gingugu.supersession import superseded_clause

from .ci import paired_bootstrap
from .metrics import mrr, recall_at_k
from .pool import Retriever
from .schema import Question, load_questions, save_questions
from .score import aggregate

QUESTIONS_FILE = "d_questions.jsonl"
LABELS_FILE = "d_labels.json"
REPORT_FILE = "report-d.json"
KINDS = tuple(v1_probes.POSITIONS)


def kind_of(q: Question) -> str:
    """The probe position (head, middle, tail) recorded in ``source``."""
    parts = (q.source or "").split(":")
    if len(parts) != 3 or parts[0] != "probe" or parts[1] not in KINDS:
        raise ValueError(f"{q.id}: not a track D probe source ({q.source!r})")
    return parts[1]


def make_questions(
    conn: sqlite3.Connection, *, n: int | None, seed: str
) -> list[tuple[Question, dict[str, int]]]:
    """Generate probes from the corpus: every one (``n=None``, the default since
    2026-12-17 - they cost nothing, and 200 left a 0.03 MRR gap inside the noise),
    or a deterministic sample of ``n``.

    A probe whose target a live memory supersedes is not asked: production serves
    the newest version (since 0.64.0), so the probe would score the right answer
    as a miss. Measured on the 2026-12-15 snapshot: 284 of 1,006 probes."""
    superseded = {
        r[0]
        for r in conn.execute(
            f"SELECT memories.id FROM memories WHERE {superseded_clause('memories')}"
        )
    }
    made: list[tuple[Question, dict[str, int]]] = []
    for raw in v1_probes.generate(conn)["questions"]:
        (target,) = raw["relevant"]
        if target in superseded:
            continue
        kind = raw["kind"]
        q = Question(
            id=f"D-{target[:12]}-{kind[0]}",
            track="D",
            query=raw["query"],
            namespaces=tuple(raw["namespaces"]),
            asked_at=None,
            source=f"probe:{kind}:{target}",
        )
        made.append((q, {target: 2}))
    made.sort(key=lambda m: hashlib.sha256(f"{seed}:{m[0].id}".encode()).hexdigest())
    return made if n is None else made[:n]


def closed_world_grades(labels: Mapping[str, int], retrieved: Sequence[str]) -> dict[str, int]:
    """The proven labels, plus grade 0 for every other memory a retriever returned."""
    return {m: 0 for m in retrieved} | dict(labels)


def score_track(
    qs: Sequence[Question],
    labels: Mapping[str, Mapping[str, int]],
    ranked: Mapping[str, Sequence[str]],
) -> dict[str, dict[str, float]]:
    """{"all": block, "<kind>": block, ...} for the probe kinds present."""
    rows = [(q, closed_world_grades(labels[q.id], ranked[q.id]), ranked[q.id]) for q in qs]
    out = {"all": aggregate(rows)["all"]}
    for kind in KINDS:
        sub = [r for r in rows if kind_of(r[0]) == kind]
        if sub:
            out[kind] = aggregate(sub)["all"]
    return out


def stage_mine_d(conn: sqlite3.Connection, out: Path, n: int | None, seed: str) -> None:
    made = make_questions(conn, n=n, seed=seed)
    save_questions(out / QUESTIONS_FILE, [q for q, _ in made])
    (out / LABELS_FILE).write_text(json.dumps({q.id: lab for q, lab in made}, indent=1))
    print(f"mined {len(made)} track D probes")


def stage_score_d(out: Path, retrievers: Mapping[str, Retriever], k: int = 10) -> dict:
    """Rank every probe with every retriever and write ``report-d.json``."""
    qs = load_questions(out / QUESTIONS_FILE)
    labels = json.loads((out / LABELS_FILE).read_text())
    report: dict = {}
    ranked_by: dict[str, dict[str, Sequence[str]]] = {}
    for name, retrieve in retrievers.items():
        ranked_by[name] = {q.id: retrieve(q, k) for q in qs}
        report[name] = score_track(qs, labels, ranked_by[name])
        print(name, "D", json.dumps(report[name]["all"]))
    if "hybrid" in ranked_by:
        report["ci_vs_hybrid"] = paired_cis(qs, labels, ranked_by, base="hybrid")
    (out / REPORT_FILE).write_text(json.dumps(report, indent=1))
    return report


def paired_cis(
    qs: Sequence[Question],
    labels: Mapping[str, Mapping[str, int]],
    ranked_by: Mapping[str, Mapping[str, Sequence[str]]],
    *,
    base: str,
) -> dict[str, dict[str, list[float]]]:
    """{retriever: {metric: [delta, lo, hi]}} versus ``base``, paired by probe."""

    def per_q(name: str, metric) -> list[float]:
        return [metric(labels[q.id], ranked_by[name][q.id]) for q in qs]

    metrics = {"mrr": mrr, "recall@10": lambda g, r: recall_at_k(g, r, 10)}
    out = {}
    for name in ranked_by:
        if name == base:
            continue
        out[name] = {
            m: [round(x, 4) for x in paired_bootstrap(per_q(name, f), per_q(base, f))]
            for m, f in metrics.items()
        }
    return out
