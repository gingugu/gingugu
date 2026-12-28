"""Helpers (after-edit and ledger payloads) that the X-ray integration tests share.
The tests of X-ray itself live in the gingugu-xray repository."""

from tests.xray_helpers_hooks import _payload


def _after(repo, rel, tool="Edit", session="cc-1", **tool_input):
    out = _payload(repo, rel, tool=tool, session=session)
    out["hook_event_name"] = "PostToolUse"
    out["tool_input"].update(tool_input)
    return out


CALLS = {
    "pkg/__init__.py": "",
    "pkg/core.py": (
        "def f():\n"  # 1
        "    return 1\n"  # 2
        "\n"  # 3
        "def g():\n"  # 4
        "    return f()\n"  # 5
        "\n"  # 6
        "def lonely():\n"  # 7
        "    return 0\n"  # 8
    ),
    "pkg/svc.py": "from pkg.core import f\n\ndef serve():\n    return f()\n",
    "pkg/cli.py": "from pkg import svc\n\ndef main():\n    svc.serve()\n",
    "tests/test_svc.py": "from pkg import svc\n\ndef test_serve():\n    svc.serve()\n",
    "tests/test_core.py": "from pkg.core import f\n\ndef test_f():\n    f()\n",
}


def _bash(repo, command, stdout="", stderr="", session="cc-1", interrupted=False):
    return {
        "session_id": session,
        "cwd": str(repo),
        "hook_event_name": "PostToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "tool_response": {
            "stdout": stdout,
            "stderr": stderr,
            "interrupted": interrupted,
            "isImage": False,
        },
    }


PYTEST_FAIL = (
    "....F.\n"
    "=========================== short test summary info ============================\n"
    "FAILED tests/test_svc.py::test_serve - AssertionError: assert 1 == 2\n"
    "FAILED tests/test_svc.py::test_other - KeyError\n"
    "ERROR tests\\test_cli.py::test_main - ImportError\n"
    "2 failed, 3 passed, 1 error in 0.12s\n"
)
