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

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

_VAR = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class EnvRef(NamedTuple):
    """One ``--env VAR=service/field``."""

    var: str
    service: str
    field: str


def parse_env_spec(spec: str) -> EnvRef:
    """Parse one ``VAR=service/field``; ``ValueError`` on anything else."""
    var, eq, ref = spec.partition("=")
    service, slash, field = ref.rpartition("/")
    if not eq or not _VAR.fullmatch(var) or not slash or not service or not field:
        raise ValueError(f"bad --env {spec!r}: expected VAR=service/field")
    return EnvRef(var, service, field)


def resolve(vault, refs: list[EnvRef]) -> dict[str, str]:
    """Every ref's value from this machine's keychain, or an error naming the ref."""
    from .credentials import CredentialVault, expiry_status

    values: dict[str, str] = {}
    warned: set[str] = set()
    for ref in refs:
        name = f"{ref.service}/{ref.field}"
        row = vault.conn.execute(
            "SELECT id, expires_at FROM credential_services WHERE service_name = ?",
            (ref.service,),
        ).fetchone()
        if row is None:
            raise LookupError(f"service not found: {name}")
        field = vault.conn.execute(
            "SELECT is_secret, plain_value FROM credential_fields"
            " WHERE service_id = ? AND field_name = ?",
            (row["id"], ref.field),
        ).fetchone()
        if field is None:
            raise LookupError(f"field not found: {name}")
        if expiry_status(row["expires_at"]) == "expired" and ref.service not in warned:
            warned.add(ref.service)
            print(
                f"gingugu credential: warning: service {ref.service} has expired", file=sys.stderr
            )
        if not field["is_secret"]:
            value = field["plain_value"] or ""
        else:
            try:
                value, available = CredentialVault._safe_keyring_get(ref.service, ref.field)
            except Exception as exc:  # noqa: BLE001 - a backend's own error; its text may echo
                raise RuntimeError(f"keychain error ({type(exc).__name__}) for {name}") from None
            if not available:
                raise RuntimeError(f"keychain unavailable for {name}")
            if value is None:
                raise RuntimeError(f"keychain holds no value for {name}")
        if "\x00" in value:
            raise RuntimeError(f"value for {name} holds a NUL byte; no environment can carry it")
        values[ref.var] = value
    return values


def run(cmd: list[str], values: dict[str, str]) -> int:
    """Run ``cmd`` with ``values`` added to a copy of the environment; its exit code."""
    try:
        proc = subprocess.run(cmd, env={**os.environ, **values}, check=False)
    except FileNotFoundError:
        print(f"gingugu credential: command not found: {cmd[0]}", file=sys.stderr)
        return 127
    except OSError as exc:  # not executable: permissions, exec format, a bad interpreter
        print(f"gingugu credential: cannot execute {cmd[0]}: {exc.strerror}", file=sys.stderr)
        return 126
    rc = proc.returncode
    return 128 - rc if rc < 0 else rc


def _usage(message: str) -> int:
    from .credential_cli import USAGE

    print(f"gingugu credential: {message}\n\n{USAGE}", file=sys.stderr)
    return 2


def _parse_args(argv: list[str]) -> tuple[list[EnvRef], list[str]] | str:
    """``(refs, command)``, or a usage-error message."""
    if "--" not in argv:
        return "exec needs -- before the command"
    split = argv.index("--")
    opts, cmd = argv[:split], argv[split + 1 :]
    refs: list[EnvRef] = []
    i = 0
    while i < len(opts):
        if opts[i] != "--env" or i + 1 >= len(opts):
            return f"unexpected argument {opts[i]!r}; expected --env VAR=service/field"
        try:
            ref = parse_env_spec(opts[i + 1])
        except ValueError as exc:
            return str(exc)
        if any(r.var == ref.var for r in refs):
            return f"duplicate --env for {ref.var}"
        refs.append(ref)
        i += 2
    if not refs:
        return "exec needs at least one --env VAR=service/field"
    if not cmd:
        return "exec needs a command after --"
    return refs, cmd


def main(argv: list[str]) -> int:
    """Entry point for ``gingugu credential exec``; returns the process exit code."""
    parsed = _parse_args(argv)
    if isinstance(parsed, str):
        return _usage(parsed)
    refs, cmd = parsed

    from .config import load_config
    from .credentials import CredentialVault
    from .database import Database

    config = load_config()
    if not config.credentials_enabled:
        print(
            "gingugu credential: the vault is off on this machine"
            " (MEMORY_CREDENTIALS_ENABLED=false)",
            file=sys.stderr,
        )
        return 2
    if not Path(config.db_path).exists():  # never create a DB just to say "not found"
        print("gingugu credential: no vault on this machine yet", file=sys.stderr)
        return 125
    db = Database(config.db_path)
    try:
        values = resolve(CredentialVault(db.connect()), refs)
    except (LookupError, RuntimeError, OSError) as exc:
        msg = exc.args[0] if isinstance(exc, LookupError) and exc.args else str(exc)
        print(f"gingugu credential: {msg}", file=sys.stderr)
        return 125
    finally:
        db.close()
    return run(cmd, values)
