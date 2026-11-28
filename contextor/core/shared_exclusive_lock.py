"""Non-blocking shared/exclusive interprocess file locking."""

from __future__ import annotations

import errno
import os
from contextlib import contextmanager
from enum import Enum
from pathlib import Path
from typing import Iterator


class LockMode(Enum):
    SHARED = "shared"
    EXCLUSIVE = "exclusive"


class LockUnavailableError(RuntimeError):
    """The requested lock conflicts with an existing lock."""


def _acquire_posix(fd: int, mode: LockMode) -> None:
    import fcntl

    operation = (
        fcntl.LOCK_SH
        if mode is LockMode.SHARED
        else fcntl.LOCK_EX
    )

    try:
        fcntl.flock(
            fd,
            operation | fcntl.LOCK_NB,
        )
    except OSError as exc:
        if exc.errno in {errno.EACCES, errno.EAGAIN}:
            raise LockUnavailableError(
                "Requested file lock is unavailable"
            ) from exc
        raise


def _release_posix(fd: int) -> None:
    import fcntl

    fcntl.flock(fd, fcntl.LOCK_UN)


def _windows_lock_operation(
    fd: int,
    mode: LockMode,
    *,
    acquire: bool,
) -> None:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    LOCKFILE_FAIL_IMMEDIATELY = 0x00000001
    LOCKFILE_EXCLUSIVE_LOCK = 0x00000002
    ERROR_LOCK_VIOLATION = 33

    LOCK_RANGE_LENGTH = 1

    class OVERLAPPED(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_size_t),
            ("InternalHigh", ctypes.c_size_t),
            ("Offset", wintypes.DWORD),
            ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE),
        ]

    kernel32 = ctypes.WinDLL(
        "kernel32",
        use_last_error=True,
    )

    handle = msvcrt.get_osfhandle(fd)
    overlapped = OVERLAPPED()

    if acquire:
        operation = kernel32.LockFileEx
        operation.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(OVERLAPPED),
        ]
        operation.restype = wintypes.BOOL

        flags = LOCKFILE_FAIL_IMMEDIATELY

        if mode is LockMode.EXCLUSIVE:
            flags |= LOCKFILE_EXCLUSIVE_LOCK

        succeeded = operation(
            handle,
            flags,
            0,
            LOCK_RANGE_LENGTH,
            0,
            ctypes.byref(overlapped),
        )
    else:
        operation = kernel32.UnlockFileEx
        operation.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(OVERLAPPED),
        ]
        operation.restype = wintypes.BOOL

        succeeded = operation(
            handle,
            0,
            LOCK_RANGE_LENGTH,
            0,
            ctypes.byref(overlapped),
        )

    if succeeded:
        return

    error = ctypes.get_last_error()

    if acquire and error == ERROR_LOCK_VIOLATION:
        raise LockUnavailableError(
            "Requested file lock is unavailable"
        ) from ctypes.WinError(error)

    raise ctypes.WinError(error)


def _acquire(fd: int, mode: LockMode) -> None:
    if os.name == "nt":
        _windows_lock_operation(
            fd,
            mode,
            acquire=True,
        )
    elif os.name == "posix":
        _acquire_posix(fd, mode)
    else:
        raise NotImplementedError(
            "Unsupported file locking platform"
        )


def _release(fd: int, mode: LockMode) -> None:
    if os.name == "nt":
        _windows_lock_operation(
            fd,
            mode,
            acquire=False,
        )
    elif os.name == "posix":
        _release_posix(fd)
    else:
        raise NotImplementedError(
            "Unsupported file locking platform"
        )


@contextmanager
def acquire_file_lock(
    path: Path,
    mode: LockMode,
) -> Iterator[None]:
    """Acquire immediately or raise without entering the context.

    The caller owns path selection, directory provisioning,
    path trust and lock-file lifetime.

    The lock file must not be deleted or replaced while
    participating processes may use it.

    Independent acquisitions use independent file descriptors.
    Lock upgrades and inherited ownership are not supported.
    """
    if not isinstance(mode, LockMode):
        raise TypeError("mode must be a LockMode")

    if os.name not in {"nt", "posix"}:
        raise NotImplementedError(
            "Unsupported file locking platform"
        )

    flags = os.O_RDWR | os.O_CREAT

    if os.name == "nt":
        flags |= os.O_BINARY

    fd = os.open(path, flags, 0o600)

    try:
        _acquire(fd, mode)

        try:
            yield
        finally:
            _release(fd, mode)
    finally:
        os.close(fd)


__all__ = [
    "LockMode",
    "LockUnavailableError",
    "acquire_file_lock",
]
