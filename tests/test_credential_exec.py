"""`gingugu credential exec`: vault secrets into a child's environment, and nowhere else.

Board row 6, slice S1 of the 2026-12-03 secrets broker review. The child here
is a real Python process that writes what it received (its argv and selected
env vars) to a report file, so each test sees exactly what crossed the process
boundary. Every leak path the review names is pinned: stdout/stderr (what an
agent's transcript holds), logs, the DB, argv and the parent's own environment.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import sys

import pytest

from gingugu import credential_cli
from gingugu.credentials import CredentialVault
from gingugu.database import Database

SECRET = "sk-kraken-SECRET-0451"
OTHER = "gh-OTHER-SECRET-9913"

CHILD = """\
import json, os, sys
out, names, code = sys.argv[1], sys.argv[2], int(sys.argv[3])
print("child-says-hi")
with open(out, "w", encoding="utf-8") as fh:
    json.dump({"argv": sys.argv, "env": {n: os.environ.get(n) for n in names.split(",")}}, fh)
sys.exit(code)
"""


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "vault" / "vault.db"
    path.parent.mkdir()
    monkeypatch.setenv("MEMORY_DB_PATH", str(path))
    monkeypatch.delenv("MEMORY_CREDENTIALS_ENABLED", raising=False)
    monkeypatch.setenv("MEMORY_REMOTE_URL", "off")
    for var in ("KRAKEN_TOKEN", "AWS_SECRET", "REGION"):
        monkeypatch.delenv(var, raising=False)
    vault = CredentialVault(Database(path).connect())
    vault.store(
        service_name="kraken-api",
        fields={
            "api_token": {"value": SECRET, "is_secret": True},
            "region": {"value": "us-east-1", "is_secret": False},
        },
    )
    vault.store(service_name="aws/prod", fields={"secret_key": {"value": OTHER}})
    return path


@pytest.fixture
def child(tmp_path):
    script = tmp_path / "child.py"
    script.write_text(CHILD, encoding="utf-8")
    report = tmp_path / "report.json"

    def cmd(names: str = "KRAKEN_TOKEN,AWS_SECRET,INHERITED", code: int = 0) -> list[str]:
        return [sys.executable, str(script), str(report), names, str(code)]

    cmd.report = report  # type: ignore[attr-defined]
    return cmd


def _exec(*envs: str, cmd: list[str]) -> int:
    argv = ["exec"]
    for spec in envs:
        argv += ["--env", spec]
    return credential_cli.main([*argv, "--", *cmd])


def _seen(child) -> dict:
    return json.loads(child.report.read_text(encoding="utf-8"))


def _assert_no_value_in(text: str) -> None:
    assert SECRET not in text and OTHER not in text


# --- the happy path ---------------------------------------------------------


def test_values_reach_the_child_env(db, child):
    rc = _exec("KRAKEN_TOKEN=kraken-api/api_token", "AWS_SECRET=aws/prod/secret_key", cmd=child())
    assert rc == 0
    env = _seen(child)["env"]
    assert env["KRAKEN_TOKEN"] == SECRET and env["AWS_SECRET"] == OTHER


@pytest.mark.parametrize("code", [0, 1, 3, 42])
def test_the_childs_exit_code_is_the_exit_code(db, child, code):
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=child(code=code)) == code


def test_the_parent_env_is_inherited_and_the_vault_wins_a_clash(db, child, monkeypatch):
    monkeypatch.setenv("INHERITED", "from-parent")
    monkeypatch.setenv("KRAKEN_TOKEN", "stale-parent-value")
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=child()) == 0
    env = _seen(child)["env"]
    assert env["INHERITED"] == "from-parent"
    assert env["KRAKEN_TOKEN"] == SECRET


def test_the_parent_environment_is_left_untouched(db, child):
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=child()) == 0
    assert "KRAKEN_TOKEN" not in os.environ


def test_the_command_runs_as_argv_never_through_a_shell(db, child):
    cmd = child()
    cmd[3] = "KRAKEN_TOKEN;echo $KRAKEN_TOKEN"  # one argv word, shell syntax inside
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=cmd) == 0
    assert _seen(child)["argv"][2] == "KRAKEN_TOKEN;echo $KRAKEN_TOKEN"


def test_the_childs_own_output_still_reaches_the_terminal(db, child, capfd):
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=child()) == 0
    assert "child-says-hi" in capfd.readouterr().out


# --- leak paths -------------------------------------------------------------


def test_no_value_in_stdout_stderr_or_logs(db, child, capfd, caplog):
    caplog.set_level(logging.DEBUG)
    _exec("KRAKEN_TOKEN=kraken-api/api_token", "AWS_SECRET=aws/prod/secret_key", cmd=child())
    out = capfd.readouterr()
    _assert_no_value_in(out.out + out.err + caplog.text)


def test_no_value_in_the_childs_argv(db, child):
    _exec("KRAKEN_TOKEN=kraken-api/api_token", "AWS_SECRET=aws/prod/secret_key", cmd=child())
    _assert_no_value_in(json.dumps(_seen(child)["argv"]))


def test_no_value_written_to_the_db(db, child):
    _exec("KRAKEN_TOKEN=kraken-api/api_token", "AWS_SECRET=aws/prod/secret_key", cmd=child())
    for f in db.parent.iterdir():
        raw = f.read_bytes()
        assert SECRET.encode() not in raw and OTHER.encode() not in raw, f.name


# --- fail closed ------------------------------------------------------------


@pytest.mark.parametrize(
    "bad, named",
    [("X=nope/api_token", "nope"), ("X=kraken-api/nope", "kraken-api/nope")],
)
def test_an_unknown_ref_fails_before_the_child_runs(db, child, capfd, caplog, bad, named):
    caplog.set_level(logging.DEBUG)
    rc = _exec("KRAKEN_TOKEN=kraken-api/api_token", bad, cmd=child())
    assert rc != 0
    assert not child.report.exists()
    out = capfd.readouterr()
    assert named in out.err
    _assert_no_value_in(out.out + out.err + caplog.text)


def test_a_locked_keychain_fails_before_the_child_runs(db, child, capfd, monkeypatch):
    import keyring
    import keyring.errors

    def locked(*_a, **_k):
        raise keyring.errors.KeyringLocked("locked")

    monkeypatch.setattr(keyring, "get_password", locked)
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=child()) != 0
    assert not child.report.exists()
    assert "kraken-api/api_token" in capfd.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["exec", "--env", "NOEQUALS", "--", "true"],
        ["exec", "--env", "1X=kraken-api/api_token", "--", "true"],
        ["exec", "--env", "A=kraken-api/api_token", "--env", "A=aws/prod/secret_key", "--", "x"],
        ["exec", "--", "true"],  # no --env at all
        ["exec", "--env", "A=kraken-api/api_token"],  # no -- and no command
        ["exec", "--env", "A=kraken-api/api_token", "--"],  # no command
    ],
)
def test_a_usage_error_exits_2_before_the_vault_is_opened(tmp_path, monkeypatch, capfd, argv):
    fresh = tmp_path / "untouched" / "vault.db"
    monkeypatch.setenv("MEMORY_DB_PATH", str(fresh))
    assert credential_cli.main(argv) == 2
    assert not fresh.exists()
    assert capfd.readouterr().err


def test_a_command_that_cannot_be_found_exits_127(db, capfd):
    rc = _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=["gingugu-no-such-command-x9"])
    assert rc == 127
    out = capfd.readouterr()
    assert "gingugu-no-such-command-x9" in out.err
    _assert_no_value_in(out.out + out.err)


def test_a_vault_turned_off_refuses_exec(db, child, monkeypatch):
    monkeypatch.setenv("MEMORY_CREDENTIALS_ENABLED", "false")
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=child()) == 2
    assert not child.report.exists()


# --- local only -------------------------------------------------------------


def test_remote_mode_still_reads_this_machines_vault_and_opens_no_socket(db, child, monkeypatch):
    monkeypatch.setenv("MEMORY_REMOTE_URL", "https://brain.invalid:8765")

    def no_network(*_a, **_k):
        raise AssertionError("credential exec opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=child()) == 0
    assert _seen(child)["env"]["KRAKEN_TOKEN"] == SECRET


@pytest.mark.asyncio
@pytest.mark.parametrize("transport", ["stdio", "http"])
async def test_exec_has_no_mcp_tool(tmp_path, monkeypatch, transport):
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "mcp.db"))
    monkeypatch.delenv("MEMORY_CREDENTIALS_ENABLED", raising=False)
    from gingugu.server import build_server

    names = [t.name for t in await build_server(transport).list_tools()]
    assert "credential_get" in names  # the vault is on; exec is still absent
    assert not [n for n in names if "exec" in n]


def test_help_names_exec(capsys):
    assert credential_cli.main(["--help"]) == 0
    assert "exec" in capsys.readouterr().out


def test_an_unexpected_keychain_error_exits_125_naming_only_its_type(db, child, capfd, monkeypatch):
    import keyring

    class BackendBoom(Exception):
        pass

    def boom(*_a, **_k):
        raise BackendBoom(f"backend dump: {SECRET}")  # a backend that echoes too much

    monkeypatch.setattr(keyring, "get_password", boom)
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=child()) == 125
    assert not child.report.exists()
    err = capfd.readouterr().err
    assert "BackendBoom" in err and "kraken-api/api_token" in err
    assert SECRET not in err and "Traceback" not in err


def test_a_value_holding_a_nul_byte_exits_125_before_the_child_runs(db, child, capfd):
    vault = CredentialVault(Database(db).connect())
    vault.store(service_name="nul-svc", fields={"tok": {"value": "a\x00b", "is_secret": True}})
    assert _exec("TOK=nul-svc/tok", cmd=child()) == 125
    assert not child.report.exists()
    err = capfd.readouterr().err
    assert "nul-svc/tok" in err and "Traceback" not in err


def test_no_vault_on_this_machine_exits_125_and_creates_nothing(tmp_path, monkeypatch, capfd):
    fresh = tmp_path / "none" / "vault.db"
    monkeypatch.setenv("MEMORY_DB_PATH", str(fresh))
    monkeypatch.delenv("MEMORY_CREDENTIALS_ENABLED", raising=False)
    assert credential_cli.main(["exec", "--env", "A=svc/f", "--", "true"]) == 125
    assert not fresh.exists() and not fresh.parent.exists()
    assert "no vault" in capfd.readouterr().err


def test_help_warns_that_the_command_can_print_what_it_gets(capsys):
    assert credential_cli.main(["--help"]) == 0
    assert "anything the command prints" in " ".join(capsys.readouterr().out.split())


def test_a_file_the_os_cannot_execute_exits_126(db, tmp_path, capfd):
    junk = tmp_path / "junk"
    junk.write_bytes(b"\x00\x01not a program\n")
    junk.chmod(0o755)
    assert _exec("KRAKEN_TOKEN=kraken-api/api_token", cmd=[str(junk)]) == 126
    err = capfd.readouterr().err
    assert "Traceback" not in err and SECRET not in err
