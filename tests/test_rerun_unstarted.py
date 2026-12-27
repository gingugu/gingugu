"""scripts/rerun_unstarted.py: retry a job GitHub never placed, and nothing else."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "_script_rerun_unstarted", _ROOT / "scripts" / "rerun_unstarted.py"
)
rerun = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rerun)

PASS = {"id": 1, "conclusion": "success", "steps": [{}]}
SKIP = {"id": 2, "conclusion": "skipped", "steps": []}
UNPLACED = {"id": 3, "conclusion": "cancelled", "steps": []}
BY_HAND = {"id": 4, "conclusion": "cancelled", "steps": []}
FAILED = {"id": 5, "conclusion": "failure", "steps": [{}]}
STOPPED = {"id": 6, "conclusion": "cancelled", "steps": [{}]}

NOTES = {
    3: "The job was not acquired by Runner of type hosted even after multiple attempts",
    4: "Canceled: a group named 'The job was not acquired by Runner' superseded it.",
}


class FakeGitHub:
    """One entry per attempt; a POST moves on, after one poll that still shows the old."""

    def __init__(self, *attempts):
        self.attempts, self.now, self.lag, self.posts = attempts, 0, False, []

    def __call__(self, path, method="GET"):
        if method == "POST":
            self.posts.append(path)
            self.lag = True
            return {}
        if "/annotations" in path:
            return [{"message": NOTES.get(int(path.split("/")[-2]))}]
        if "/jobs" in path:
            return {"jobs": self.attempts[self.now]}
        shown = self.now + 1
        if self.lag:
            self.lag, self.now = False, self.now + 1
        green = all(j["conclusion"] in ("success", "skipped") for j in self.attempts[shown - 1])
        return {
            "status": "completed",
            "run_attempt": shown,
            "conclusion": "success" if green else "failure",
        }


@pytest.mark.parametrize(
    "jobs,expected",
    [
        ([PASS, SKIP, UNPLACED], True),
        ([PASS], False),
        ([PASS, FAILED], False),
        ([UNPLACED, FAILED], False),  # a real failure needs a person either way
        ([PASS, BY_HAND], False),
        ([PASS, STOPPED], False),
    ],
)
def test_only_an_unplaced_job_is_worth_a_retry(jobs, expected):
    assert rerun.should_rerun("o/r", 9, FakeGitHub(jobs)) is expected


def _watch(github):
    return rerun.watch("o/r", 9, github, sleep=lambda _: None)


def test_it_retries_until_a_runner_turns_up():
    github = FakeGitHub([UNPLACED], [UNPLACED], [PASS])
    assert _watch(github) == "attempt 3 passed"
    assert github.posts == ["repos/o/r/actions/runs/9/rerun-failed-jobs"] * 2


def test_a_real_failure_on_the_retry_stops_it():
    github = FakeGitHub([UNPLACED], [FAILED])
    assert "not for want of a runner" in _watch(github)
    assert len(github.posts) == 1


def test_it_gives_up():
    github = FakeGitHub(*[[UNPLACED]] * (rerun.MAX_ATTEMPTS + 1))
    assert "giving up" in _watch(github)
    assert len(github.posts) == rerun.MAX_ATTEMPTS - 1


@pytest.mark.parametrize("method,calls", [("GET", 3), ("POST", 1)])
def test_a_read_survives_a_blip_and_a_rerun_is_sent_once(monkeypatch, method, calls):
    seen = []

    def run(args, **_):
        seen.append(args)
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="bad gateway")

    monkeypatch.setattr(rerun.subprocess, "run", run)
    monkeypatch.setattr(rerun.time, "sleep", lambda _: None)
    with pytest.raises(RuntimeError, match="bad gateway"):
        rerun.gh_api("x", method=method)
    assert len(seen) == calls


def test_the_workflow_never_checks_out_the_run_it_judges():
    """workflow_run has a write token; the run's own commit may be a stranger's."""
    text = (_ROOT / ".github/workflows/rerun-unstarted.yml").read_text(encoding="utf-8")
    code = "\n".join(line.split(" #")[0] for line in text.splitlines())
    assert "workflows: [CI]" in code
    assert "ref:" not in code and "head_sha" not in code and "head_branch" not in code
    assert "head_repository.full_name == github.repository" in code  # and no fork's run at all
