"""One writer at a time for the serve-token file.

``gingugu token``, ``gingugu crew`` and an SSH mint are separate processes that
each read the token file, change their copy and replace the file. Unlocked, the
slower one writes back what it read: a revoke that landed in between is undone
and the revoked client keeps a working token.

The lock is an OS lock on a sibling file (``flock`` on POSIX, a byte-range lock
on Windows), not the existence of a lockfile: the OS drops it when its holder
exits, however it exits, so a crashed CLI never leaves the file locked. The
sibling is never deleted - removing a lock file while another process waits on
it hands two holders two different files.
"""

from __future__ import annotations

import errno
import functools
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

WAIT_S = 10.0
_POLL_S = 0.05
# What a non-blocking lock attempt reports when the lock is simply taken.
_HELD = frozenset({errno.EAGAIN, errno.EACCES, errno.EDEADLK})


def lock_path(path: Path) -> Path:
    return path.with_name(path.name + ".lock")


def _try_lock(fd: int) -> bool:
    """True when the lock was taken, False when another process holds it.

    Any other failure - a filesystem with no lock support - raises ``OSError``:
    waiting would never help, and "another process" would be the wrong cause.
    """
    try:
        if os.name == "nt":  # pragma: no cover - exercised on the Windows runners
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        if exc.errno in _HELD:
            return False
        raise
    return True


def _unlock(fd: int) -> None:
    if os.name == "nt":  # pragma: no cover - exercised on the Windows runners
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        return
    import fcntl

    fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def held(path: Path, *, wait_s: float | None = None) -> Iterator[None]:
    """Hold the lock for the token file at ``path`` for the length of the block.

    Raises ``ValueError`` - what every token command already reports cleanly -
    when another process still holds it after ``wait_s`` (default ``WAIT_S``).
    """
    wait = WAIT_S if wait_s is None else wait_s
    lock = lock_path(path)
    # Errors name no path: an SSH mint prints them to a crew mate, who has no
    # business learning where the brain keeps its files.
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        raise ValueError(f"cannot open the token lock file ({type(exc).__name__})") from None
    try:
        deadline = time.monotonic() + wait
        while True:
            try:
                if _try_lock(fd):
                    break
            except OSError as exc:
                raise ValueError(
                    f"cannot lock the token file ({type(exc).__name__}): "
                    "its directory does not support file locks"
                ) from None
            if time.monotonic() >= deadline:
                raise ValueError(
                    "the token file is being changed by another gingugu process "
                    f"(waited {wait:g}s); try again"
                )
            time.sleep(_POLL_S)
        try:
            yield
        finally:
            _unlock(fd)
    finally:
        os.close(fd)


def exclusive(method):
    """Decorate a ``TokenStore`` method that reads, changes and replaces the file."""

    @functools.wraps(method)
    def locked(self, *args, **kwargs):
        with held(self.path):
            return method(self, *args, **kwargs)

    return locked
