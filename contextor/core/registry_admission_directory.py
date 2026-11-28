
"""Provision the Windows registry migration admission directory."""

from __future__ import annotations

import stat
from pathlib import Path

from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
    _assert_trusted_parent_acl,
    create_private_directory,
    validate_private_directory,
)
from contextor.core.windows_user_profile import (
    current_windows_user_profile,
)


ADMISSION_DIRECTORY_NAME = ".contextor-admission"

ERROR_ALREADY_EXISTS = 183


def provision_registry_admission_directory() -> Path:
    """Create or validate the current user's admission directory.

    Existing directories are never repaired or modified.

    The location is independent of Contextor configuration,
    installation paths, repository identities and registry roots.

    This operation does not acquire admission or establish
    atomic protection against concurrent path replacement.
    """
    profile = current_windows_user_profile()

    try:
        metadata = profile.lstat()

        if (
            not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_file_attributes
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise PrivateDirectoryError(
                "System profile is not a plain directory"
            )

        _assert_trusted_parent_acl(
            profile,
            allow_system_owner=True,
        )

        target = profile / ADMISSION_DIRECTORY_NAME

        try:
            create_private_directory(
                profile,
                ADMISSION_DIRECTORY_NAME,
                allow_system_owner=True,
            )
        except PrivateDirectoryError:
            raise
        except OSError as exc:
            if (
                getattr(exc, "winerror", None)
                != ERROR_ALREADY_EXISTS
            ):
                raise

        return validate_private_directory(target)

    except PrivateDirectoryError:
        raise
    except Exception as exc:
        raise PrivateDirectoryError(
            "Cannot provision registry admission directory"
        ) from exc


__all__ = [
    "ADMISSION_DIRECTORY_NAME",
    "provision_registry_admission_directory",
]

