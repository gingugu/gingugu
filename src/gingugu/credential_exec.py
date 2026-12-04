"""`gingugu credential exec`: run a command with vault secrets in its environment.

``gingugu credential exec --env VAR=service/field [--env ...] -- cmd [args...]``

Board row 6 (local credential exec), built in place of a network secrets broker
(design: the 2026-12-03 secrets broker review, slice S1). Each ``--env`` names a
vault field; its value is read from THIS machine's keychain and handed only to
the child process's environment. Nothing new is exposed: it is what
``credential_get(into=)`` already does, with the child's environment in place
of a file. No MCP tool, no network: the vault is always this machine's, also
in remote mode.

Contract (pinned by tests/test_credential_exec.py and
tests/test_credential_exec_parse.py):

- ``parse_env_spec("VAR=service/field")`` -> ``EnvRef``. ``VAR`` is a portable
  env name (``[A-Za-z_][A-Za-z0-9_]*``); the ref splits at its LAST ``/``, both
  sides non-empty. Anything else raises ``ValueError`` naming the spec.
- ``resolve(vault, refs)`` -> ``{VAR: value}``, all or nothing. An unknown
  service or field raises ``LookupError``; a locked/unavailable keychain or a
  secret field with no stored value raises ``RuntimeError``. Messages name the
  ref (``service/field``), never a value.
- ``run(cmd, values)`` runs ``cmd`` as an argv list (never through a shell)
  with ``os.environ`` plus ``values`` (``values`` win), inherits stdin, stdout
  and stderr, leaves ``os.environ`` untouched, and returns the child's exit
  code; a command that cannot be found returns 127.
- ``main(argv)`` is the CLI: usage errors (bad or duplicate ``--env``, no
  ``--env``, no ``--`` or no command) exit 2 before the vault is opened; a
  resolution failure exits non-zero before the child is started; otherwise it
  returns the child's exit code. No value is ever printed or logged.
"""

from __future__ import annotations

from typing import NamedTuple


class EnvRef(NamedTuple):
    """One ``--env VAR=service/field``."""

    var: str
    service: str
    field: str


def parse_env_spec(spec: str) -> EnvRef:
    """Parse one ``VAR=service/field``; ``ValueError`` on anything else."""
    raise NotImplementedError("credential exec: parse_env_spec")


def resolve(vault, refs: list[EnvRef]) -> dict[str, str]:
    """Every ref's value from this machine's keychain, or an error naming the ref."""
    raise NotImplementedError("credential exec: resolve")


def run(cmd: list[str], values: dict[str, str]) -> int:
    """Run ``cmd`` with ``values`` added to a copy of the environment; its exit code."""
    raise NotImplementedError("credential exec: run")


def main(argv: list[str]) -> int:
    """Entry point for ``gingugu credential exec``; returns the process exit code."""
    raise NotImplementedError("credential exec: main")
