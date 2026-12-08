"""Canonical Windows location for protected application storage."""

from __future__ import annotations

import os
from pathlib import Path

from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
    _assert_trusted_parent_acl,
    ensure_private_directory,
)
from contextor.core.registry_migration_inventory import (
    _assert_plain_directory_path,
)


APPLICATION_DIRECTORY_NAME = "Contextor"
PRIVATE_STORAGE_DIRECTORY_NAME = "private"


def windows_application_data_directory() -> Path:
    """Resolve existing application data for the current process user."""
    if os.name != "nt":
        raise PrivateDirectoryError(
            "Private Windows storage requires Windows"
        )

    try:
        import win32api
        import win32con
        import win32security

        from win32com.shell import shell

        token = win32security.OpenProcessToken(
            win32api.GetCurrentProcess(),
            win32con.TOKEN_QUERY
            | win32con.TOKEN_IMPERSONATE
            | win32con.TOKEN_DUPLICATE,
        )

        try:
            value = shell.SHGetKnownFolderPath(
                shell.FOLDERID_RoamingAppData,
                0,
                token,
            )
        finally:
            token.Close()

        if not isinstance(value, str) or not value:
            raise PrivateDirectoryError(
                "System application data path is empty"
            )

        path = Path(value)

        if not path.is_absolute():
            raise PrivateDirectoryError(
                "System application data path is not absolute"
            )

        return _assert_plain_directory_path(path)

    except PrivateDirectoryError:
        raise
    except Exception as exc:
        raise PrivateDirectoryError(
            "Cannot resolve system application data directory"
        ) from exc


def private_storage_path() -> Path:
    """Resolve storage without creating or adopting it."""
    return (
        windows_application_data_directory()
        / APPLICATION_DIRECTORY_NAME
        / PRIVATE_STORAGE_DIRECTORY_NAME
    )


def provision_private_storage() -> Path:
    """Provision the canonical private application directory.

    Does not authorize migration or runtime admission.
    The caller must independently establish ancestor trust.
    """
    base = windows_application_data_directory()

    application = base / APPLICATION_DIRECTORY_NAME

    try:
        _assert_trusted_parent_acl(
            base,
            allow_system_owner=True,
        )

        try:
            application.lstat()
        except FileNotFoundError:
            application = ensure_private_directory(
                base,
                APPLICATION_DIRECTORY_NAME,
                allow_system_owner=True,
            )

        application = _assert_plain_directory_path(
            application
        )

        _assert_trusted_parent_acl(
            application,
            allow_system_owner=True,
        )

        return ensure_private_directory(
            application,
            PRIVATE_STORAGE_DIRECTORY_NAME,
            allow_system_owner=True,
        )

    except PrivateDirectoryError:
        raise
    except Exception as exc:
        raise PrivateDirectoryError(
            "Cannot provision private application storage"
        ) from exc


__all__ = [
    "windows_application_data_directory",
    "private_storage_path",
    "provision_private_storage",
]
