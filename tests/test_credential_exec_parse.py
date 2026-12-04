"""`credential exec` units: the ``--env`` grammar and all-or-nothing resolution.

The CLI end to end, and every leak path, is in ``test_credential_exec.py``.
Resolution reads this machine's keychain (here the ``fake_keyring`` fixture)
and fails closed: one bad ref and nothing is returned, and the error names the
ref, never a value.
"""

from __future__ import annotations

import keyring
import keyring.errors
import pytest

from gingugu.credential_exec import EnvRef, parse_env_spec, resolve
from gingugu.credentials import CredentialVault
from gingugu.database import Database

SECRET = "sk-kraken-SECRET-0451"
OTHER = "gh-OTHER-SECRET-9913"


@pytest.fixture
def vault(tmp_path) -> CredentialVault:
    v = CredentialVault(Database(tmp_path / "vault.db").connect())
    v.store(
        service_name="kraken-api",
        fields={
            "api_token": {"value": SECRET, "is_secret": True},
            "region": {"value": "us-east-1", "is_secret": False},
        },
    )
    v.store(service_name="aws/prod", fields={"secret_key": {"value": OTHER}})
    return v


# --- parse_env_spec ---------------------------------------------------------


def test_a_spec_parses_into_var_service_and_field():
    assert parse_env_spec("KRAKEN_TOKEN=kraken-api/api_token") == EnvRef(
        "KRAKEN_TOKEN", "kraken-api", "api_token"
    )


def test_the_ref_splits_at_its_last_slash_so_a_service_may_hold_one():
    assert parse_env_spec("AWS_SECRET=aws/prod/secret_key") == EnvRef(
        "AWS_SECRET", "aws/prod", "secret_key"
    )


def test_an_underscore_leading_var_is_a_valid_name():
    assert parse_env_spec("_T1=kraken-api/api_token").var == "_T1"


@pytest.mark.parametrize(
    "spec",
    [
        "NOEQUALS",
        "=kraken-api/api_token",  # no var
        "KRAKEN_TOKEN=",  # no ref
        "KRAKEN_TOKEN=kraken-api",  # no field
        "KRAKEN_TOKEN=/api_token",  # no service
        "KRAKEN_TOKEN=kraken-api/",  # no field
        "1TOKEN=kraken-api/api_token",  # not a portable env name
        "MY TOKEN=kraken-api/api_token",
        "MY-TOKEN=kraken-api/api_token",
        "",
    ],
)
def test_a_malformed_spec_is_a_value_error_naming_it(spec):
    with pytest.raises(ValueError) as info:
        parse_env_spec(spec)
    if spec:
        assert spec in str(info.value)


# --- resolve ----------------------------------------------------------------


def test_resolve_returns_every_value_keyed_by_var(vault):
    refs = [
        EnvRef("KRAKEN_TOKEN", "kraken-api", "api_token"),
        EnvRef("AWS_SECRET", "aws/prod", "secret_key"),
    ]
    assert resolve(vault, refs) == {"KRAKEN_TOKEN": SECRET, "AWS_SECRET": OTHER}


def test_a_multiline_secret_comes_back_byte_for_byte(vault):
    pem = "-----BEGIN KEY-----\nabc\né\n-----END KEY-----\n"
    vault.store(service_name="tls", fields={"pem": {"value": pem}})
    assert resolve(vault, [EnvRef("PEM", "tls", "pem")]) == {"PEM": pem}


@pytest.mark.parametrize(
    "bad, named",
    [
        (EnvRef("X", "nope", "api_token"), "nope"),
        (EnvRef("X", "kraken-api", "nope"), "kraken-api/nope"),
    ],
)
def test_an_unknown_service_or_field_is_a_lookup_error_naming_the_ref(vault, bad, named):
    good = EnvRef("KRAKEN_TOKEN", "kraken-api", "api_token")
    with pytest.raises(LookupError) as info:
        resolve(vault, [good, bad])
    assert named in str(info.value)
    assert SECRET not in str(info.value)


def test_a_locked_keychain_is_a_runtime_error_and_no_value(vault, monkeypatch):
    def locked(*_a, **_k):
        raise keyring.errors.KeyringLocked("locked")

    monkeypatch.setattr(keyring, "get_password", locked)
    with pytest.raises(RuntimeError) as info:
        resolve(vault, [EnvRef("KRAKEN_TOKEN", "kraken-api", "api_token")])
    assert "kraken-api/api_token" in str(info.value)


def test_a_secret_with_no_stored_value_is_a_runtime_error(vault):
    keyring.delete_password("gingugu", "kraken-api/api_token")
    with pytest.raises(RuntimeError) as info:
        resolve(vault, [EnvRef("KRAKEN_TOKEN", "kraken-api", "api_token")])
    assert "kraken-api/api_token" in str(info.value)
