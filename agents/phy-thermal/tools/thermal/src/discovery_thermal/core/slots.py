"""Machine-wide concurrency cap: N lock files, one held per executing solve."""

from __future__ import annotations

import os
import stat
import time
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Iterator

from .locking import private_path

if os.name == "nt":
    import msvcrt

    def _try_lock(fh: IO) -> bool:
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False
else:
    import fcntl

    def _try_lock(fh: IO) -> bool:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False


class QueueTimeout(RuntimeError):
    pass


def _check_file(path: Path, fh: IO, before: os.stat_result | None = None) -> None:
    current = private_path(path).lstat()
    opened = os.fstat(fh.fileno())
    if (not stat.S_ISREG(opened.st_mode) or not stat.S_ISREG(current.st_mode)
            or not os.path.samestat(opened, current)
            or (before is not None and not os.path.samestat(before, opened))):
        raise OSError("execution slot file identity changed while opening or acquiring it")


@contextmanager
def _slot_file(path: Path) -> Iterator[IO]:
    path = private_path(path)
    try:
        before = path.lstat()
    except FileNotFoundError:
        before = None
    if before is not None and not stat.S_ISREG(before.st_mode):
        raise OSError("execution slot must be a regular file, not a symlink")
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "r+b") as fh:
        _check_file(path, fh, before)
        yield fh


@contextmanager
def slot(directory: Path, capacity: int, timeout_s: float, on_wait=None, poll_s: float = 2.0) -> Iterator[int]:
    """Hold one of ``capacity`` slots; the OS releases it if the process dies."""
    directory = private_path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    private_path(directory)
    deadline = time.monotonic() + timeout_s
    waited = False
    while True:
        for i in range(capacity):
            path = directory / f"slot-{i}.lock"
            with _slot_file(path) as fh:
                if _try_lock(fh):
                    _check_file(path, fh)
                    yield i
                    return
        if not waited and on_wait:
            on_wait()
        waited = True
        if time.monotonic() > deadline:
            raise QueueTimeout(f"no execution slot free within {timeout_s:.0f} s (capacity {capacity})")
        time.sleep(poll_s)
