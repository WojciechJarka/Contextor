
"""Resolve the current Windows process user's system profile."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path


class WindowsUserProfileError(OSError):
    """The system user profile could not be established."""


def current_windows_user_profile() -> Path:
    """Return the existing profile directory of the process token.

    Environment variables and Contextor path overrides are
    not used. This function does not establish directory
    security or authorize use of the profile for storage.
    """
    if os.name != "nt":
        raise WindowsUserProfileError(
            "Windows user profile requires Windows"
        )

    TOKEN_QUERY = 0x0008
    ERROR_INSUFFICIENT_BUFFER = 122

    advapi = ctypes.WinDLL(
        "advapi32",
        use_last_error=True,
    )

    kernel = ctypes.WinDLL(
        "kernel32",
        use_last_error=True,
    )

    userenv = ctypes.WinDLL(
        "userenv",
        use_last_error=True,
    )

    kernel.GetCurrentProcess.argtypes = []
    kernel.GetCurrentProcess.restype = wintypes.HANDLE

    advapi.OpenProcessToken.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi.OpenProcessToken.restype = wintypes.BOOL

    kernel.CloseHandle.argtypes = [
        wintypes.HANDLE,
    ]
    kernel.CloseHandle.restype = wintypes.BOOL

    get_profile = userenv.GetUserProfileDirectoryW

    get_profile.argtypes = [
        wintypes.HANDLE,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    get_profile.restype = wintypes.BOOL

    token = wintypes.HANDLE()

    if not advapi.OpenProcessToken(
        kernel.GetCurrentProcess(),
        TOKEN_QUERY,
        ctypes.byref(token),
    ):
        raise WindowsUserProfileError(
            "Cannot open the current process token"
        ) from ctypes.WinError(
            ctypes.get_last_error()
        )

    try:
        required = wintypes.DWORD()

        ctypes.set_last_error(0)

        succeeded = get_profile(
            token,
            None,
            ctypes.byref(required),
        )

        error = ctypes.get_last_error()

        if (
            succeeded
            or error != ERROR_INSUFFICIENT_BUFFER
            or required.value == 0
        ):
            raise WindowsUserProfileError(
                "Cannot determine system profile buffer size"
            ) from ctypes.WinError(error)

        while True:
            capacity = required.value

            buffer = ctypes.create_unicode_buffer(
                capacity
            )

            if get_profile(
                token,
                buffer,
                ctypes.byref(required),
            ):
                break

            error = ctypes.get_last_error()

            if (
                error != ERROR_INSUFFICIENT_BUFFER
                or required.value <= capacity
            ):
                raise WindowsUserProfileError(
                    "Cannot retrieve system user profile"
                ) from ctypes.WinError(error)

        if not buffer.value:
            raise WindowsUserProfileError(
                "System user profile path is empty"
            )

        profile = Path(buffer.value)

        if not profile.is_absolute():
            raise WindowsUserProfileError(
                "System user profile path is not absolute"
            )

        if not profile.is_dir():
            raise WindowsUserProfileError(
                "System user profile is not an existing directory"
            )

        return profile

    finally:
        if not kernel.CloseHandle(token):
            raise WindowsUserProfileError(
                "Cannot close the current process token"
            ) from ctypes.WinError(
                ctypes.get_last_error()
            )


__all__ = [
    "WindowsUserProfileError",
    "current_windows_user_profile",
]

