
"""Explicit offline migration of the central Windows registry."""

from __future__ import annotations

import os
from pathlib import Path

from contextor.core import registry_admission

from contextor.core.private_registry_provisioning import (
    provision_private_registry_root,
)
from contextor.core.registry_migration_copy import (
    _assert_disjoint_roots,
    _copy_registry_payload,
)
from contextor.core.registry_migration_inventory import (
    RegistryMigrationError,
    _assert_plain_directory_path,
)
from contextor.core.registry_migration_routing import (
    _new_registry_generation_name,
    _publish_registry_root,
    _read_published_registry_root,
)
from contextor.core.registry_root_inventory import (
    inspect_registry_root_for_migration,
)
from contextor.core.registry_storage_transition import (
    _publish_legacy_retirement,
    _read_legacy_retirement,
    registry_storage_transition_admission,
)
from contextor.core.repository_storage import (
    _configured_registry_root,
    _default_windows_registry_path,
    _legacy_installation_registry_path,
    _registry_root_before_resolution,
)
from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
)


def migrate_registry_offline(
    *,
    accept_unverified_legacy_payload: bool = False,
) -> Path:
    """Migrate the configured registry and publish its new location.

    Requires explicit acceptance of legacy payload whose historical
    authenticity cannot be established by this migration.

    Acceptance is an operator decision, not an authentication
    or integrity attestation of historical source data.

    Requires all participating runtime processes to release their
    shared admission before migration can begin.

    Existing source data is preserved. Failed unpublished
    generations are never automatically adopted or deleted.
    """
    if os.name != "nt":
        raise RegistryMigrationError(
            "Offline registry migration requires Windows"
        )

    if accept_unverified_legacy_payload is not True:
        raise RegistryMigrationError(
            "Historical registry authenticity is unverified; "
            "explicit legacy payload acceptance is required"
        )

    with registry_admission.registry_migration_admission():
        try:
            directory = (
                registry_admission
                .provision_registry_admission_directory()
            )

            if (
                _read_published_registry_root(directory)
                is not None
            ):
                raise RegistryMigrationError(
                    "Registry routing is already published"
                )

            source = _assert_plain_directory_path(
                _registry_root_before_resolution()
            )

            _assert_disjoint_roots(
                source,
                directory,
            )

            inspect_registry_root_for_migration(
                source
            )

            generation = (
                _new_registry_generation_name()
            )

            destination = (
                provision_private_registry_root(
                    directory / generation
                )
            )

            _copy_registry_payload(
                source,
                destination,
            )

            return _publish_registry_root(
                directory,
                generation,
            )

        except RegistryMigrationError:
            raise

        except (
            OSError,
            ValueError,
            TypeError,
            PrivateDirectoryError,
        ) as exc:
            raise RegistryMigrationError(
                "Cannot migrate central registry"
            ) from exc


def _migrate_registry_storage_offline(
    *,
    accept_unverified_legacy_payload: bool = False,
) -> Path:
    """Transition an unpublished legacy registry to private storage."""
    if os.name != "nt":
        raise RegistryMigrationError(
            "Offline registry migration requires Windows"
        )

    if accept_unverified_legacy_payload is not True:
        raise RegistryMigrationError(
            "Historical registry authenticity is unverified; "
            "explicit legacy payload acceptance is required"
        )

    with registry_storage_transition_admission() as (
        legacy,
        directory,
    ):
        try:
            if _read_published_registry_root(directory) is not None:
                raise RegistryMigrationError(
                    "Registry routing is already published"
                )

            retirement = _read_legacy_retirement(
                legacy
            )

            if (
                retirement is not None
                and retirement.source is None
            ):
                raise RegistryMigrationError(
                    "Empty storage initialization is pending; "
                    "legacy payload migration is not authorized"
                )

            source = _assert_plain_directory_path(
                _registry_root_before_resolution()
                if retirement is None
                else retirement.source
            )

            _assert_disjoint_roots(source, legacy)
            _assert_disjoint_roots(source, directory)

            inspect_registry_root_for_migration(source)

            generation = _new_registry_generation_name()

            destination = provision_private_registry_root(
                directory / generation
            )

            _copy_registry_payload(
                source,
                destination,
            )

            _publish_legacy_retirement(
                legacy,
                source,
            )

            return _publish_registry_root(
                directory,
                generation,
            )

        except RegistryMigrationError:
            raise

        except (
            OSError,
            ValueError,
            TypeError,
            PrivateDirectoryError,
        ) as exc:
            raise RegistryMigrationError(
                "Cannot transition registry storage"
            ) from exc


def _assert_no_legacy_registry_payload() -> None:
    """Reject ambiguous or existing legacy storage."""
    if _configured_registry_root() is not None:
        raise RegistryMigrationError(
            "Registry override prevents empty storage initialization"
        )

    for candidate in (
        _default_windows_registry_path(),
        _legacy_installation_registry_path(),
    ):
        try:
            candidate.lstat()
        except FileNotFoundError:
            continue

        raise RegistryMigrationError(
            f"Legacy registry exists: {candidate}; "
            "explicit migration is required"
        )


def _initialize_empty_registry_storage(
    *,
    confirm_no_legacy_payload: bool = False,
) -> Path:
    """Publish a new empty registry under exclusive admission."""
    if os.name != "nt":
        raise RegistryMigrationError(
            "Private registry initialization requires Windows"
        )

    if confirm_no_legacy_payload is not True:
        raise RegistryMigrationError(
            "Explicit empty registry initialization is required"
        )

    try:
        _assert_no_legacy_registry_payload()

        with registry_storage_transition_admission(
            initialize_empty=True,
        ) as (legacy, directory):

            if _read_published_registry_root(directory) is not None:
                raise RegistryMigrationError(
                    "Registry routing is already published"
                )

            retirement = _read_legacy_retirement(legacy)

            if (
                retirement is not None
                and retirement.source is not None
            ):
                raise RegistryMigrationError(
                    "Legacy payload migration is pending"
                )

            _assert_no_legacy_registry_payload()

            generation = _new_registry_generation_name()

            destination = provision_private_registry_root(
                directory / generation
            )

            inventory = inspect_registry_root_for_migration(
                destination
            )

            if inventory.repositories:
                raise RegistryMigrationError(
                    "New registry generation is not empty"
                )

            _publish_legacy_retirement(
                legacy,
                None,
            )

            return _publish_registry_root(
                directory,
                generation,
            )

    except RegistryMigrationError:
        raise

    except (
        OSError,
        ValueError,
        TypeError,
        PrivateDirectoryError,
    ) as exc:
        raise RegistryMigrationError(
            "Cannot initialize empty registry storage"
        ) from exc


__all__ = [
    "migrate_registry_offline",
]

