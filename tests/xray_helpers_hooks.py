"""Helpers (git repos and hook payloads) that the X-ray integration tests share.
The tests of X-ray itself live in the gingugu-xray repository."""

import subprocess
from pathlib import Path


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _repo(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    _git(repo, "init", "-q")
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "init")
    return repo


# core.py is imported by a.py and b.py; a.py by tests/test_a.py; leaf.py by nothing.
BASIC = {
    "pkg/__init__.py": "",
    "pkg/core.py": "X = 1\n",
    "pkg/a.py": "from pkg import core\n",
    "pkg/b.py": "import pkg.core\n",
    "pkg/leaf.py": "Y = 2\n",
    "tests/test_a.py": "from pkg import a\n",
}


def _payload(repo, rel, tool="Edit", session="cc-1", key="file_path", cwd=None):
    return {
        "session_id": session,
        "cwd": str(cwd or repo),
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": {key: str(repo / rel)},
    }


def _read(repo, rel, session="cc-1", cwd=None):
    out = _payload(repo, rel, tool="Read", session=session, cwd=cwd)
    out["hook_event_name"] = "PostToolUse"
    return out


def _bash(cwd, command="make gen", session="cc-1", tool_use_id="toolu_1", event="PreToolUse"):
    return {
        "session_id": session,
        "cwd": str(cwd),
        "hook_event_name": event,
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "tool_use_id": tool_use_id,
    }
