"""Re-run a CI run whose only trouble is a job GitHub never gave a machine.

    python scripts/rerun_unstarted.py --repo owner/name --run 123 [--dry-run]

GitHub is short of arm64 macOS runners (actions/runner-images#15291): a job that
waits 15 minutes for one is cancelled without running a step, and a workflow
cannot raise that limit. Run by ``.github/workflows/rerun-unstarted.yml`` after a
CI run ends badly.

A run is retried only when every job that did not pass is one GitHub says it
could not place. A real failure, or a run a person cancelled, is left alone. The
loop lives here, not in a chain of workflow runs: GitHub does not document
whether a re-run started with the workflow token triggers ``workflow_run`` again.

Standard library and the ``gh`` CLI only, so the job needs no install step.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable

MAX_ATTEMPTS = 6  # the first run and five retries, up to 15 minutes of queueing each
POLL_SECONDS = 30
_PASSED = {"success", "skipped", "neutral"}
_NOT_PLACED = "The job was not acquired by Runner"

Api = Callable[..., object]


def gh_api(path: str, method: str = "GET") -> object:
    """One call. A read is tried three times: over an hour of polling meets a blip.
    A re-run is not, since a lost reply would leave it unclear whether it began."""
    tries = 3 if method == "GET" else 1
    for left in reversed(range(tries)):
        done = subprocess.run(
            ["gh", "api", "--method", method, path], capture_output=True, text=True, timeout=60
        )
        if done.returncode == 0:
            return json.loads(done.stdout) if done.stdout.strip() else {}
        if left:
            time.sleep(10)
    raise RuntimeError(f"gh api {method} {path}: {done.stderr.strip()}")


def never_placed(job: dict, repo: str, api: Api) -> bool:
    """GitHub's own annotation says no runner took it. No steps alone is not
    enough: a job a person cancelled while it was queued looks the same."""
    if job.get("conclusion") != "cancelled" or job.get("steps"):
        return False
    notes = api(f"repos/{repo}/check-runs/{job['id']}/annotations")
    return any((note.get("message") or "").startswith(_NOT_PLACED) for note in notes)


def should_rerun(repo: str, run_id: int, api: Api) -> bool:
    """True when the unplaced jobs are all that stands between this run and green."""
    jobs = api(f"repos/{repo}/actions/runs/{run_id}/jobs?per_page=100")["jobs"]
    bad = [job for job in jobs if job.get("conclusion") not in _PASSED]
    return bool(bad) and all(never_placed(job, repo, api) for job in bad)


def watch(
    repo: str, run_id: int, api: Api = gh_api, sleep: Callable[[float], None] = time.sleep
) -> str:
    """Retry until the run passes, fails for a real reason, or attempts run out."""
    path = f"repos/{repo}/actions/runs/{run_id}"
    seen = 0  # the last attempt judged; GitHub shows the old one briefly after a re-run
    while True:
        run = api(path)
        attempt = run["run_attempt"]
        if run["status"] != "completed" or attempt == seen:
            sleep(POLL_SECONDS)
            continue
        if run["conclusion"] == "success":
            return f"attempt {attempt} passed"
        if not should_rerun(repo, run_id, api):
            return f"attempt {attempt} ended {run['conclusion']}, not for want of a runner"
        if attempt >= MAX_ATTEMPTS:
            return f"still no runner after {attempt} attempts, giving up"
        print(f"attempt {attempt}: a job never got a runner, re-running it", flush=True)
        api(f"{path}/rerun-failed-jobs", method="POST")
        seen = attempt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--run", type=int, required=True)
    parser.add_argument("--dry-run", action="store_true", help="say what it would do, once")
    args = parser.parse_args()
    if args.dry_run:
        print("would re-run" if should_rerun(args.repo, args.run, gh_api) else "would leave alone")
        return 0
    print(watch(args.repo, args.run))
    return 0


if __name__ == "__main__":
    sys.exit(main())
