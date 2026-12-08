"""Exclusive coordination of a registry storage transition."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from contextor.core.registry_admission import (
    RegistryAdmissionError,
    _registry_admission_at,
    _validate_lock_file,
)
from contextor.core.registry_admission_directory import (
    ADMISSION_DIRECTORY_NAME,
)
from contextor.core.registry_migration_copy import (
    _assert_disjoint_roots,
)
from contextor.core.registry_migration_inventory import (
    _assert_plain_directory_path,
)
from contextor.core.shared_exclusive_lock import (
    LockMode,
)
from contextor.core.windows_private_directory import (
    _assert_filesystem_object_acl,
    _assert_trusted_parent_acl,
    ensure_private_directory,
)
from contextor.core.windows_private_storage import (
    _assert_storage_ancestor_chain,
    provision_private_storage,
)
from contextor.core.windows_user_profile import (
    current_windows_user_profile,
)


REGISTRY_STORAGE_DIRECTORY_NAME = "registry"


def _legacy_coordination_directory() -> Path:
    """Locate existing legacy coordination without adopting storage."""
    profile = _assert_storage_ancestor_chain(
        current_windows_user_profile()
    )

    directory = _assert_plain_directory_path(
        profile / ADMISSION_DIRECTORY_NAME
    )

    _assert_trusted_parent_acl(directory)

    return directory


def _validate_legacy_coordination_lock(path: Path) -> None:
    """Require an existing plain lock protected against mutation."""
    try:
        path.lstat()
    except FileNotFoundError as exc:
        raise RegistryAdmissionError(
            "Legacy coordination lock is missing"
        ) from exc

    _validate_lock_file(path)

    _assert_filesystem_object_acl(path)


def provision_registry_storage_directory() -> Path:
    """Provision the new private registry coordination directory."""
    return ensure_private_directory(
        provision_private_storage(),
        REGISTRY_STORAGE_DIRECTORY_NAME,
    )


@contextmanager
def registry_storage_transition_admission(
) -> Iterator[tuple[Path, Path]]:
    """Hold both exclusive locks during a storage transition.

    Legacy coordination is not an authentication of legacy data.
    This context does not migrate or publish registry routing.
    """
    if os.name != "nt":
        raise RegistryAdmissionError(
            "Registry storage transition requires Windows"
        )

    legacy = _legacy_coordination_directory()

    with _registry_admission_at(
        legacy,
        LockMode.EXCLUSIVE,
        validator=_validate_legacy_coordination_lock,
    ):
        destination = provision_registry_storage_directory()

        _assert_disjoint_roots(
            legacy,
            destination,
        )

        with _registry_admission_at(
            destination,
            LockMode.EXCLUSIVE,
        ):
            yield legacy, destination


__all__ = [
    "provision_registry_storage_directory",
    "registry_storage_transition_admission",
]
