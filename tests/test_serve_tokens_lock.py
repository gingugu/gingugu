"""Two processes changing the token file take turns.

The CLI (``gingugu crew remove``) and an SSH mint are separate processes, each
reading the file, changing its copy and replacing the file. Without a lock the
slower one writes back what it read, and a revoke that landed in between is gone.
"""

from __future__ import annotations

import threading

import pytest

from gingugu import token_lock
from gingugu.serve_tokens import TokenStore


def test_a_revoke_during_a_rotation_is_not_undone(tmp_path):
    path = tmp_path / "serve_tokens.json"
    old = TokenStore(path).add("mate", {"crew": "write"}, crew=True)

    mint = TokenStore(path)  # the mate's ssh-mint
    reading, real_write = threading.Event(), mint._write

    def slow_write(entries):
        reading.set()  # the mint has read the file and holds its copy
        threading.Event().wait(0.4)
        real_write(entries)

    mint._write = slow_write
    minted: list[str] = []
    minting = threading.Thread(target=lambda: minted.append(mint.rotate_crew("mate")))
    minting.start()
    assert reading.wait(5)
    assert TokenStore(path).revoke("mate") is True  # the captain's `crew remove`, mid-mint
    minting.join(5)

    fresh = TokenStore(path)
    assert fresh.resolve(old) is None
    assert minted and fresh.resolve(minted[0]) is None
    assert [(e["name"], e["retired"]) for e in fresh.list()] == [("mate", True)]


def test_every_writer_takes_the_lock(tmp_path, monkeypatch):
    path = tmp_path / "serve_tokens.json"
    store, taken = TokenStore(path), []
    real = token_lock.held

    def spy(target, **kw):
        taken.append(target)
        return real(target, **kw)

    monkeypatch.setattr(token_lock, "held", spy)
    store.add("mate", {"crew": "write"}, crew=True)
    store.rotate_crew("mate")
    store.add_owner("laptop")
    store.revoke("mate")
    assert taken == [path] * 4


def test_a_held_lock_is_an_error_after_the_wait_not_a_hang(tmp_path):
    path = tmp_path / "serve_tokens.json"
    with token_lock.held(path):
        with pytest.raises(ValueError, match="another gingugu process"):
            with token_lock.held(path, wait_s=0.2):
                pass
    with token_lock.held(path, wait_s=0.2):  # released: the next holder gets it at once
        pass


def test_the_lock_file_is_private_and_holds_no_token(tmp_path):
    path = tmp_path / "serve_tokens.json"
    token = TokenStore(path).add("mate", {"crew": "write"}, crew=True)
    lock = token_lock.lock_path(path)
    assert lock.exists() and token not in lock.read_text()
    import os
    import stat

    if os.name != "nt":
        assert stat.S_IMODE(lock.stat().st_mode) == 0o600


def test_a_filesystem_that_cannot_lock_says_so_at_once(tmp_path, monkeypatch):
    def unsupported(fd):
        raise OSError(45, "Operation not supported")  # what flock answers on such a mount

    monkeypatch.setattr(token_lock, "_try_lock", unsupported)
    with pytest.raises(ValueError, match="does not support file locks"):
        with token_lock.held(tmp_path / "serve_tokens.json", wait_s=30):
            pass  # raised without waiting the 30s out


def test_lock_errors_never_name_the_brains_paths(tmp_path, monkeypatch):
    path = tmp_path / "private-dir" / "serve_tokens.json"
    with token_lock.held(path):
        with pytest.raises(ValueError) as held_twice:
            with token_lock.held(path, wait_s=0.1):
                pass
    monkeypatch.setattr(
        token_lock.os,
        "open",
        lambda *a, **k: (_ for _ in ()).throw(PermissionError(13, "denied", str(path))),
    )
    with pytest.raises(ValueError) as unopenable:
        with token_lock.held(path):
            pass
    for err in (held_twice, unopenable):
        assert "private-dir" not in str(err.value)
