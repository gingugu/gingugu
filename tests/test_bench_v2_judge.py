"""bench v2: the LLM relevance judge - prompt, parsing, cache, batching.

No test here calls a model: the caller is injected. ``claude_cli_call`` is the
only code that spawns ``claude -p`` and it is exercised by hand, not in CI.
"""

from __future__ import annotations

import json
import re

import pytest

from bench.v2.judge import (
    CONTENT_CHARS,
    Candidate,
    JudgeCache,
    JudgeError,
    Judgment,
    build_prompt,
    judge_question,
    parse_grades,
)
from bench.v2.judge_prompt import PROMPT_VERSION
from bench.v2.schema import Question

Q = Question(
    id="A-1", track="A", query="how is the release cut", asked_at="2026-12-01T00:00:00+00:00"
)


def _cand(i: int, content: str = "body") -> Candidate:
    return Candidate(
        memory_id=f"mem-{i}",
        title=f"title {i}",
        content=content,
        namespace="gingugu",
        created_at="2026-11-01T00:00:00+00:00",
        type="workflow",
    )


def _grader(grade_for):
    """A fake model: grades every alias in the prompt with grade_for(alias, prompt)."""
    calls: list[str] = []

    def call(prompt: str) -> str:
        calls.append(prompt)
        aliases = re.findall(r"^\[(m\d+)\]", prompt, flags=re.M)
        return json.dumps({"grades": {a: grade_for(a, prompt) for a in aliases}})

    call.calls = calls  # type: ignore[attr-defined]
    return call


# --- prompt ----------------------------------------------------------------


def test_build_prompt_aliases_in_order_and_hides_ids():
    prompt, aliases = build_prompt(Q, [_cand(1), _cand(2)])
    assert aliases == {"m1": "mem-1", "m2": "mem-2"}
    assert "mem-1" not in prompt and "mem-2" not in prompt
    assert prompt.index("[m1]") < prompt.index("[m2]")
    assert "how is the release cut" in prompt
    assert "2026-12-01" in prompt


def test_build_prompt_truncates_content():
    prompt, _ = build_prompt(Q, [_cand(1, content="x" * (CONTENT_CHARS + 500))])
    assert "x" * CONTENT_CHARS in prompt
    assert "x" * (CONTENT_CHARS + 1) not in prompt


def test_build_prompt_uses_track_specific_asker_text():
    qb = Question(id="B-1", track="B", query="thanks matey")
    prompt, _ = build_prompt(qb, [_cand(1)])
    assert "A human sent this message" in prompt
    assert "unknown" in prompt  # no asked_at


# --- parsing ---------------------------------------------------------------

ALIASES = {"m1": "mem-1", "m2": "mem-2"}


def test_parse_grades_plain_and_fenced():
    assert parse_grades('{"grades": {"m1": 2, "m2": 0}}', ALIASES) == {"mem-1": 2, "mem-2": 0}
    fenced = 'Sure.\n```json\n{"grades": {"m1": 1, "m2": 0}}\n```'
    assert parse_grades(fenced, ALIASES) == {"mem-1": 1, "mem-2": 0}


@pytest.mark.parametrize(
    "text",
    [
        '{"grades": {"m1": 2}}',  # missing m2
        '{"grades": {"m1": 2, "m2": 3}}',  # out of range
        '{"grades": {"m1": 2, "m2": "1"}}',  # not an int
        '{"grades": {"m1": 2, "m2": 0, "m9": 1}}',  # unknown alias
        '{"grades": {"m1": true, "m2": 0}}',  # bool is not a grade
        "no json at all",
    ],
)
def test_parse_grades_rejects(text):
    with pytest.raises(ValueError):
        parse_grades(text, ALIASES)


# --- cache -----------------------------------------------------------------


def test_cache_persists_and_last_write_wins(tmp_path):
    path = tmp_path / "judgments.jsonl"
    cache = JudgeCache(path)
    cache.put(Judgment("A-1", "mem-1", 1, "sonnet", PROMPT_VERSION))
    cache.put(Judgment("A-1", "mem-1", 2, "sonnet", PROMPT_VERSION))
    again = JudgeCache(path)
    assert again.get("A-1", "mem-1", "sonnet") == 2
    assert again.get("A-1", "mem-1", "haiku") is None


def test_cache_ignores_other_prompt_versions(tmp_path):
    path = tmp_path / "judgments.jsonl"
    path.write_text(
        json.dumps(
            {
                "question_id": "A-1",
                "memory_id": "mem-1",
                "grade": 2,
                "judge": "sonnet",
                "prompt_version": "v0-old",
            }
        )
        + "\n"
    )
    assert JudgeCache(path).get("A-1", "mem-1", "sonnet") is None


# --- judge_question --------------------------------------------------------


def test_judge_question_batches_and_caches(tmp_path):
    cache = JudgeCache(tmp_path / "j.jsonl")
    call = _grader(lambda a, p: 2 if a == "m1" else 0)
    cands = [_cand(i) for i in range(1, 6)]
    grades = judge_question(Q, cands, call=call, judge="sonnet", cache=cache, batch_size=2)
    assert len(call.calls) == 3  # 2 + 2 + 1
    assert set(grades) == {f"mem-{i}" for i in range(1, 6)}
    # Aliases restart per batch, so the first candidate of every batch got a 2.
    assert grades == {"mem-1": 2, "mem-2": 0, "mem-3": 2, "mem-4": 0, "mem-5": 2}

    # Second run: everything cached, the model is never called.
    call2 = _grader(lambda a, p: 0)
    again = judge_question(Q, cands, call=call2, judge="sonnet", cache=cache, batch_size=2)
    assert call2.calls == []
    assert again == grades


def test_judge_question_only_judges_uncached(tmp_path):
    cache = JudgeCache(tmp_path / "j.jsonl")
    cache.put(Judgment("A-1", "mem-1", 1, "sonnet", PROMPT_VERSION))
    call = _grader(lambda a, p: 0)
    grades = judge_question(Q, [_cand(1), _cand(2)], call=call, judge="sonnet", cache=cache)
    assert len(call.calls) == 1
    assert "title 1" not in call.calls[0]
    assert grades == {"mem-1": 1, "mem-2": 0}


def test_judge_question_retries_bad_output_then_raises(tmp_path):
    cache = JudgeCache(tmp_path / "j.jsonl")
    attempts = []

    def flaky(prompt: str) -> str:
        attempts.append(prompt)
        return "not json" if len(attempts) == 1 else '{"grades": {"m1": 2}}'

    grades = judge_question(Q, [_cand(1)], call=flaky, judge="sonnet", cache=cache, retries=1)
    assert grades == {"mem-1": 2}
    assert len(attempts) == 2

    def broken(prompt: str) -> str:
        return "never json"

    with pytest.raises(JudgeError):
        judge_question(Q, [_cand(2)], call=broken, judge="sonnet", cache=cache, retries=1)
    # Nothing half-written for the failed question.
    assert cache.get("A-1", "mem-2", "sonnet") is None


def test_judge_question_no_candidates_makes_no_call(tmp_path):
    call = _grader(lambda a, p: 0)
    out = judge_question(Q, [], call=call, judge="sonnet", cache=JudgeCache(tmp_path / "j.jsonl"))
    assert out == {} and call.calls == []


def test_judge_question_retry_reverses_batch_so_a_dropped_last_candidate_is_graded(tmp_path):
    """Seen live (A-65ef8d73-271): Sonnet omitted the LAST candidate's grade, run after run,
    and graded the same batch completely once reversed. A retry reorders, keeping the prompt."""
    prompts: list[str] = []

    def drops_last(prompt: str) -> str:
        prompts.append(prompt)
        aliases = re.findall(r"^\[(m\d+)\]", prompt, flags=re.M)
        titles = re.findall(r"^title (\d+)$", prompt, flags=re.M)
        grades = {a: int(t) % 3 for a, t in zip(aliases, titles, strict=True)}
        grades.pop(aliases[-1])
        return json.dumps({"grades": grades})

    cands = [_cand(i) for i in range(1, 4)]
    with pytest.raises(JudgeError):  # no retry: the dropped grade is fatal
        judge_question(Q, cands, call=drops_last, judge="sonnet",
                       cache=JudgeCache(tmp_path / "a.jsonl"), retries=0)  # fmt: skip

    prompts.clear()
    try:
        judge_question(Q, cands, call=drops_last, judge="sonnet",
                       cache=JudgeCache(tmp_path / "b.jsonl"), retries=1)  # fmt: skip
    except JudgeError:
        pass  # every order drops its own last item: still fatal, but the retry was reordered
    assert len(prompts) == 2
    first = re.findall(r"^title (\d+)$", prompts[0], flags=re.M)
    second = re.findall(r"^title (\d+)$", prompts[1], flags=re.M)
    assert second == first[::-1]


def test_judge_question_reordered_retry_maps_grades_to_the_right_memories(tmp_path):
    seen: list[str] = []

    def drops_mem3_when_last(prompt: str) -> str:
        seen.append(prompt)
        aliases = re.findall(r"^\[(m\d+)\]", prompt, flags=re.M)
        titles = re.findall(r"^title (\d+)$", prompt, flags=re.M)
        grades = {a: int(t) % 3 for a, t in zip(aliases, titles, strict=True)}
        if titles[-1] == "3":
            grades.pop(aliases[-1])
        return json.dumps({"grades": grades})

    cache = JudgeCache(tmp_path / "j.jsonl")
    cands = [_cand(i) for i in range(1, 4)]
    out = judge_question(Q, cands, call=drops_mem3_when_last, judge="sonnet", cache=cache,
                         retries=1)  # fmt: skip
    assert out == {"mem-1": 1, "mem-2": 2, "mem-3": 0}
    assert len(seen) == 2
    assert cache.get("A-1", "mem-3", "sonnet") == 0
