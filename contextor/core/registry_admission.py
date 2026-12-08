
"""Process-scoped admission for offline registry migration."""

from __future__ import annotations

import stat
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator

from contextor.core.registry_admission_directory import (
    provision_registry_admission_directory,
)
from contextor.core.shared_exclusive_lock import (
    LockMode,
    LockUnavailableError,
    acquire_file_lock,
)


ADMISSION_LOCK_NAME = "registry-admission.lock"


class RegistryAdmissionError(RuntimeError):
    """Registry admission could not be established."""


class RegistryAdmissionUnavailableError(
    RegistryAdmissionError
):
    """Another owner holds incompatible registry admission."""


def _validate_lock_file(path: Path) -> None:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return

    if (
        not stat.S_ISREG(metadata.st_mode)
        or metadata.st_file_attributes
        & stat.FILE_ATTRIBUTE_REPARSE_POINT
        or metadata.st_nlink != 1
    ):
        raise RegistryAdmissionError(
            "Registry admission lock is not a plain file"
        )


@contextmanager
def _registry_admission_at(
    directory: Path,
    mode: LockMode,
    *,
    validator: Callable[[Path], None] | None = None,
) -> Iterator[None]:
    """Hold admission at a caller-validated location."""
    validate = (
        _validate_lock_file
        if validator is None
        else validator
    )

    try:
        path = directory / ADMISSION_LOCK_NAME
        validate(path)

    except RegistryAdmissionError:
        raise
    except OSError as exc:
        raise RegistryAdmissionError(
            "Cannot establish registry admission location"
        ) from exc

    from contextlib import ExitStack

    with ExitStack() as stack:
        try:
            stack.enter_context(
                acquire_file_lock(path, mode)
            )

        except LockUnavailableError as exc:
            raise RegistryAdmissionUnavailableError(
                "Registry admission conflicts with an active owner"
            ) from exc

        except OSError as exc:
            raise RegistryAdmissionError(
                "Cannot acquire registry admission"
            ) from exc

        validate(path)

        yield


@contextmanager
def _registry_admission(
    mode: LockMode,
) -> Iterator[None]:
    try:
        directory = provision_registry_admission_directory()

    except RegistryAdmissionError:
        raise
    except OSError as exc:
        raise RegistryAdmissionError(
            "Cannot establish registry admission location"
        ) from exc

    with _registry_admission_at(directory, mode):
        yield


@contextmanager
def registry_runtime_admission() -> Iterator[None]:
    """Hold shared admission for a registry consumer's lifetime."""
    with _registry_admission(LockMode.SHARED):
        yield


@contextmanager
def registry_migration_admission() -> Iterator[None]:
    """Hold exclusive admission throughout offline migration."""
    with _registry_admission(LockMode.EXCLUSIVE):
        yield


__all__ = [
    "ADMISSION_LOCK_NAME",
    "RegistryAdmissionError",
    "RegistryAdmissionUnavailableError",
    "registry_runtime_admission",
    "registry_migration_admission",
]

