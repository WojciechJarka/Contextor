"""Exclusive coordination of a registry storage transition."""

from __future__ import annotations

import os
import json
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from contextor.core.registry_admission import (
    ADMISSION_LOCK_NAME,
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
    RegistryMigrationError,
    _assert_plain_directory_path,
    _read_stable_file,
)
from contextor.core.registry_migration_routing import (
    ROUTING_FILE_NAME,
    _publish_routing_record,
)
from contextor.core.shared_exclusive_lock import (
    LockMode,
)
from contextor.core.windows_private_directory import (
    _assert_filesystem_object_acl,
    _assert_trusted_parent_acl,
    ensure_private_directory,
    validate_private_directory,
)
from contextor.core.windows_private_storage import (
    _assert_storage_ancestor_chain,
    provision_private_storage,
    validate_private_storage,
)
from contextor.core.windows_user_profile import (
    current_windows_user_profile,
)


REGISTRY_STORAGE_DIRECTORY_NAME = "registry"
RETIREMENT_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class _LegacyRetirement:
    source: Path | None


def _legacy_coordination_directory(
    *,
    allow_creation: bool = False,
) -> Path:
    """Locate legacy coordination without adopting its payload."""
    profile = _assert_storage_ancestor_chain(
        current_windows_user_profile()
    )

    directory = profile / ADMISSION_DIRECTORY_NAME

    if allow_creation:
        try:
            directory.lstat()
        except FileNotFoundError:
            directory = ensure_private_directory(
                profile,
                ADMISSION_DIRECTORY_NAME,
                allow_system_owner=True,
            )

    directory = _assert_plain_directory_path(directory)

    _assert_trusted_parent_acl(directory)

    return directory


def _ensure_legacy_coordination_lock(
    directory: Path,
) -> None:
    """Create an absent coordination lock without replacing it."""
    path = directory / ADMISSION_LOCK_NAME

    try:
        path.lstat()
    except FileNotFoundError:
        try:
            with path.open("xb"):
                pass
        except FileExistsError:
            pass

    _validate_legacy_coordination_lock(path)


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


def _validate_retirement_file(path: Path) -> None:
    """Check integrity of a legacy coordination record."""
    try:
        path.lstat()
        _validate_lock_file(path)
        _assert_filesystem_object_acl(path)
    except RegistryAdmissionError as exc:
        raise RegistryMigrationError(
            "Invalid legacy retirement file"
        ) from exc


def _read_legacy_retirement(
    directory: Path,
) -> _LegacyRetirement | None:
    """Read the pinned migration source from a retirement record."""
    path = directory / ROUTING_FILE_NAME

    try:
        path.lstat()
    except FileNotFoundError:
        return None

    try:
        _validate_retirement_file(path)

        record = json.loads(
            _read_stable_file(path)
        )

        if (
            not isinstance(record, dict)
            or set(record) != {
                "schema_version",
                "state",
                "source",
            }
            or type(record["schema_version"]) is not int
            or record["schema_version"]
            != RETIREMENT_SCHEMA_VERSION
            or record["state"] != "retired"
            or (
                record["source"] is not None
                and (
                    not isinstance(record["source"], str)
                    or not record["source"]
                )
            )
        ):
            raise RegistryMigrationError(
                "Unsupported legacy routing record; "
                "storage transition cannot continue"
            )

        if record["source"] is None:
            return _LegacyRetirement(source=None)

        source = Path(record["source"])

        if (
            not source.is_absolute()
            or ".." in source.parts
        ):
            raise RegistryMigrationError(
                "Invalid retirement source path"
            )

        return _LegacyRetirement(source=source)

    except RegistryMigrationError:
        raise

    except (
        OSError,
        ValueError,
        TypeError,
    ) as exc:
        raise RegistryMigrationError(
            "Cannot read legacy retirement record"
        ) from exc


def _publish_legacy_retirement(
    directory: Path,
    source: Path | None,
) -> None:
    """Retire the old authority under both exclusive locks."""
    if source is not None:
        source = _assert_plain_directory_path(source)

    expected = _LegacyRetirement(source=source)

    existing = _read_legacy_retirement(directory)

    if existing is not None:
        if existing != expected:
            raise RegistryMigrationError(
                "Retirement source conflicts with migration source"
            )
        return

    _publish_routing_record(
        directory,
        {
            "schema_version": RETIREMENT_SCHEMA_VERSION,
            "state": "retired",
            "source": (
                str(source)
                if source is not None
                else None
            ),
        },
        validator=_validate_retirement_file,
    )

    if _read_legacy_retirement(directory) != expected:
        raise RegistryMigrationError(
            "Legacy retirement publication verification failed"
        )


def provision_registry_storage_directory() -> Path:
    """Provision the new private registry coordination directory."""
    return ensure_private_directory(
        provision_private_storage(),
        REGISTRY_STORAGE_DIRECTORY_NAME,
    )


def validate_registry_storage_directory() -> Path:
    """Validate the existing registry coordination directory."""
    return validate_private_directory(
        _assert_plain_directory_path(
            validate_private_storage()
            / REGISTRY_STORAGE_DIRECTORY_NAME
        )
    )


@contextmanager
def registry_storage_transition_admission(
    *,
    initialize_empty: bool = False,
) -> Iterator[tuple[Path, Path]]:
    """Hold both exclusive locks during a storage transition.

    Legacy coordination is not an authentication of legacy data.
    This context does not migrate or publish registry routing.
    """
    if os.name != "nt":
        raise RegistryAdmissionError(
            "Registry storage transition requires Windows"
        )

    legacy = _legacy_coordination_directory(
        allow_creation=initialize_empty,
    )

    if initialize_empty:
        _ensure_legacy_coordination_lock(legacy)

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
    "validate_registry_storage_directory",
    "registry_storage_transition_admission",
]
