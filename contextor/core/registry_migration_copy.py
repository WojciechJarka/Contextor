
"""Verified, non-destructive registry payload copying."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from contextor.core.registry_migration_inventory import (
    RegistryMigrationError,
    RegistryFileEvidence,
    _assert_plain_directory_path,
    _read_stable_file,
)
from contextor.core.registry_root_inventory import (
    RegistryRootInventory,
    inspect_registry_root_for_migration,
    registry_root_payload_matches,
)
from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
    create_private_directory,
    validate_private_directory,
)


def _assert_disjoint_roots(
    source: Path,
    destination: Path,
) -> None:
    if (
        source == destination
        or source in destination.parents
        or destination in source.parents
        or source.samefile(destination)
    ):
        raise RegistryMigrationError(
            "Registry migration roots overlap"
        )


def _copy_verified_file(
    source: Path,
    destination: Path,
    evidence: RegistryFileEvidence,
) -> None:
    data = _read_stable_file(source)

    if (
        len(data) != evidence.size
        or hashlib.sha256(data).hexdigest()
        != evidence.sha256
    ):
        raise RegistryMigrationError(
            f"Source registry payload changed: "
            f"{evidence.name}"
        )

    with destination.open("xb") as stream:
        written = stream.write(data)

        if written != len(data):
            raise RegistryMigrationError(
                f"Incomplete registry payload write: "
                f"{evidence.name}"
            )

        stream.flush()
        os.fsync(stream.fileno())


def _copy_registry_payload(
    source_root: str | Path,
    destination_root: str | Path,
) -> RegistryRootInventory:
    """Copy and verify registry payload without changing routing.

    The caller must hold exclusive migration admission throughout
    this operation and any subsequent publication of the new root.

    Both locations must already exist. The destination must be
    an empty private directory.

    Failures preserve the source and may leave an incomplete
    destination. An incomplete destination is never authorized
    for runtime use by this function.
    """
    try:
        source = _assert_plain_directory_path(
            source_root
        )

        destination = _assert_plain_directory_path(
            destination_root
        )

        _assert_disjoint_roots(
            source,
            destination,
        )

        validate_private_directory(
            destination
        )

        if any(destination.iterdir()):
            raise RegistryMigrationError(
                "Destination registry is not empty"
            )

        source_inventory = (
            inspect_registry_root_for_migration(
                source
            )
        )

        for repository in source_inventory.repositories:
            target = create_private_directory(
                destination,
                repository.directory.name,
            )

            validate_private_directory(
                target
            )

            for evidence in repository.files:
                _copy_verified_file(
                    repository.directory / evidence.name,
                    target / evidence.name,
                    evidence,
                )

        final_source = (
            inspect_registry_root_for_migration(
                source
            )
        )

        if not registry_root_payload_matches(
            source_inventory,
            final_source,
        ):
            raise RegistryMigrationError(
                "Source registry changed during copy"
            )

        final_destination = (
            inspect_registry_root_for_migration(
                destination
            )
        )

        if not registry_root_payload_matches(
            source_inventory,
            final_destination,
        ):
            raise RegistryMigrationError(
                "Copied registry payload does not match source"
            )

        validate_private_directory(
            destination
        )

        for repository in final_destination.repositories:
            validate_private_directory(
                repository.directory
            )

        return final_destination

    except RegistryMigrationError:
        raise

    except (
        OSError,
        ValueError,
        TypeError,
        PrivateDirectoryError,
    ) as exc:
        raise RegistryMigrationError(
            "Cannot copy registry payload"
        ) from exc

