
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
from contextor.core.repository_storage import (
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


__all__ = [
    "migrate_registry_offline",
]

