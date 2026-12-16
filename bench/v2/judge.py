"""The LLM relevance judge: prompt building, strict parsing, cache, batching.

Memory ids are replaced by short aliases (m1..mN) in the prompt so the model
cannot lean on id strings and the output stays small. Parsing is strict: a
partial or out-of-range answer is rejected rather than guessed at, because a
bad grade silently corrupts the answer key. Grades are cached on disk keyed by
(question, memory, judge) and tagged with the prompt version, so a rerun only
pays for new candidates and a prompt edit never mixes standards.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from .judge_prompt import ASKER, CANDIDATE, PROMPT_VERSION, TEMPLATE
from .schema import Question

CONTENT_CHARS = 700


class JudgeError(Exception):
    """The judge could not produce a usable answer."""


@dataclass(frozen=True)
class Candidate:
    memory_id: str
    title: str
    content: str
    namespace: str
    created_at: str
    type: str


@dataclass
class Judgment:
    question_id: str
    memory_id: str
    grade: int
    judge: str
    prompt_version: str


def build_prompt(question: Question, candidates: list[Candidate]) -> tuple[str, dict[str, str]]:
    """Render the judge prompt; returns (prompt, alias -> memory_id)."""
    aliases = {f"m{i}": c.memory_id for i, c in enumerate(candidates, 1)}
    blocks = [
        CANDIDATE.format(
            alias=alias,
            type=c.type,
            namespace=c.namespace,
            created_at=c.created_at,
            title=c.title,
            content=c.content[:CONTENT_CHARS],
        )
        for alias, c in zip(aliases, candidates, strict=True)
    ]
    example = ", ".join(f'"{a}": {i % 3}' for i, a in enumerate(list(aliases)[:2]))
    if len(aliases) > 2:
        example += ", ..."
    prompt = TEMPLATE.format(
        asker=ASKER.get(question.track, ASKER["A"]),
        asked_at=question.asked_at or "unknown",
        query=question.query,
        candidates="\n".join(blocks),
        example=example,
    )
    return prompt, aliases


def _first_object(text: str) -> dict:
    start = text.find("{")
    while start != -1:
        try:
            obj, _ = json.JSONDecoder().raw_decode(text[start:])
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
            continue
        if isinstance(obj, dict):
            return obj
        start = text.find("{", start + 1)
    raise ValueError("no JSON object in judge output")


def parse_grades(text: str, aliases: dict[str, str]) -> dict[str, int]:
    """Parse the judge reply into {memory_id: grade}; ValueError unless complete and valid."""
    grades = _first_object(text).get("grades")
    if not isinstance(grades, dict):
        raise ValueError("missing 'grades' object")
    if set(grades) != set(aliases):
        raise ValueError("grades do not cover exactly the candidate aliases")
    out: dict[str, int] = {}
    for alias, g in grades.items():
        if isinstance(g, bool) or not isinstance(g, int) or not 0 <= g <= 2:
            raise ValueError(f"bad grade for {alias}: {g!r}")
        out[aliases[alias]] = g
    return out


class JudgeCache:
    """Append-only JSONL of judgments; the last write for a key wins."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._grades: dict[tuple[str, str, str], int] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self._remember(json.loads(line))

    def _remember(self, row: dict) -> None:
        key = (row["question_id"], row["memory_id"], row["judge"])
        if row.get("prompt_version") == PROMPT_VERSION:
            self._grades[key] = row["grade"]
        else:
            self._grades.pop(key, None)

    def get(self, question_id: str, memory_id: str, judge: str) -> int | None:
        return self._grades.get((question_id, memory_id, judge))

    def put(self, j: Judgment) -> None:
        row = asdict(j)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        self._remember(row)


def _judge_batch(
    question: Question, batch: list[Candidate], call: Callable[[str], str], retries: int
) -> dict[str, int]:
    # Each retry flips the order: the model was seen to drop the LAST candidate's grade
    # every time, and to grade the same batch in full once reversed. Aliases are rebuilt
    # per order, so grades still map to the right memories; the template is unchanged.
    last: ValueError | None = None
    for attempt in range(retries + 1):
        prompt, aliases = build_prompt(question, batch if attempt % 2 == 0 else batch[::-1])
        try:
            return parse_grades(call(prompt), aliases)
        except ValueError as exc:
            last = exc
    raise JudgeError(f"unusable judge output for {question.id}: {last}")


def judge_question(
    question: Question,
    candidates: list[Candidate],
    *,
    call: Callable[[str], str],
    judge: str,
    cache: JudgeCache,
    batch_size: int = 25,
    retries: int = 1,
) -> dict[str, int]:
    """Grade every candidate, calling the model only for ones not already cached."""
    grades: dict[str, int] = {}
    todo: list[Candidate] = []
    for c in candidates:
        cached = cache.get(question.id, c.memory_id, judge)
        if cached is None:
            todo.append(c)
        else:
            grades[c.memory_id] = cached
    for i in range(0, len(todo), batch_size):
        got = _judge_batch(question, todo[i : i + batch_size], call, retries)
        for mid, g in got.items():
            cache.put(Judgment(question.id, mid, g, judge, PROMPT_VERSION))
        grades.update(got)
    return {c.memory_id: grades[c.memory_id] for c in candidates}


def claude_cli_call(model: str, timeout: int = 300) -> Callable[[str], str]:
    """A caller backed by ``claude -p``: no tools, no hooks, no session, JSON output."""
    argv = ["claude", "-p", "--model", model, "--no-session-persistence", "--tools", ""]
    argv += ["--strict-mcp-config", "--settings", '{"disableAllHooks":true}']
    argv += ["--output-format", "json"]

    def call(prompt: str) -> str:
        proc = subprocess.run(argv, input=prompt, capture_output=True, text=True, timeout=timeout)
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise JudgeError(f"claude -p gave non-JSON output (rc={proc.returncode})") from exc
        if proc.returncode != 0 or data.get("terminal_reason") != "completed":
            raise JudgeError(f"claude -p failed (rc={proc.returncode})")
        return data["result"]

    return call
