"""The guard's key-file rule (.key/.pem): files block, jq paths and printed text pass.

Board report 2026-12-01: `\\w\\.key\\b` blocked every NESTED jq path ending in a
`key` field (`.fields.parent.key` - Jira issue keys, k8s secretKeyRef.key), and
`echo`/`printf` of text that merely names one. Run the way Claude Code runs it.
"""

from __future__ import annotations

import pytest

from tests.test_harness_hooks import _hook, repo  # noqa: F401 - fixture

K, P = "key", "pem"  # the hook scans command text; keep the literals out of ours


def _gate(repo, tool, tool_input):  # noqa: F811
    payload = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input}
    return _hook(repo, "pre_tool_use.py", payload).returncode


@pytest.mark.parametrize(
    "command",
    [
        f"cat server.{K}",
        f"cat ./certs/server.{K}",
        f"cat server.{K} | base64",
        f"openssl rsa -in tls.{P} -noout",
        f"cp my-server.{K} /tmp/",
        f"jq . server.{K}",  # a dotted filter does not launder a file operand
        f"echo $(cat server.{K})",
        f"echo x > server.{K}",
        f"printf x | tee a.{K}",
        f"echo ok; cat server.{K}",
        # dots inside a file name are still a file (security review)
        f"cat example.com.{K}",
        f"cat tls.cert.{P}",
        f"cat ~/certs/app.v2.{K}",
        f"base64 api.example.org.{P}",
        f"openssl rsa -in my.server.{K} -noout",
        f"cat ~/.config/tls.{P}",
    ],
)
def test_bash_key_files_still_block(repo, command):  # noqa: F811
    assert _gate(repo, "Bash", {"command": command}) == 2


@pytest.mark.parametrize(
    "command",
    [
        f"jq -r .fields.{K}",
        f"echo parent.{K}",
        f"printf 'x.{K}\\n'",
        f"jq .{K}",
        f'jq ".issues[].{K}"',
        f"jq -r '.[]|.{K}'",
        f"jq '.{K}_alias'",
        f"jq .{K}s",
        f"jq '{{id: .id, parent: .fields.parent.{K}}}' issue.json",
        f"curl -s https://x/issue | jq -r .fields.parent.{K}",
        f"kubectl get deploy x -o json | jq '.spec.secretKeyRef.{K}'",
        f"jq -r '.a[\"b\"].{K}, .[0].{K}'",
        f"jq .tls.cert.{P}",
    ],
)
def test_bash_json_paths_and_printed_text_pass(repo, command):  # noqa: F811
    assert _gate(repo, "Bash", {"command": command}) == 0


@pytest.mark.parametrize("path", [f"/srv/.server.{K}", f"/srv/tls.cert.{P}", f"C:\\certs\\a.{K}"])
def test_file_tools_keep_the_strict_rule(repo, path):  # noqa: F811
    assert _gate(repo, "Read", {"file_path": path}) == 2
