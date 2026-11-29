
"""Read-only inventory of a complete central repository registry."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path

from contextor.core.registry_migration_inventory import (
    RegistryMigrationError,
    RegistryMigrationInventory,
    _assert_plain_directory_path,
    _read_stable_file,
    inspect_registry_for_migration,
)


@dataclass(frozen=True)
class RegistryRootInventory:
    directory: Path
    repositories: tuple[RegistryMigrationInventory, ...]


def _inventory_repository(
    directory: Path,
) -> RegistryMigrationInventory:
    directory = _assert_plain_directory_path(
        directory
    )

    metadata = _read_stable_file(
        directory / "repo.meta.json"
    )

    payload = json.loads(metadata)

    if not isinstance(payload, dict):
        raise RegistryMigrationError(
            "Repository metadata is not an object"
        )

    root_path = payload.get("root_path")

    if (
        not isinstance(root_path, str)
        or not root_path
        or not Path(root_path).is_absolute()
    ):
        raise RegistryMigrationError(
            "Repository metadata has an invalid root path"
        )

    inventory = inspect_registry_for_migration(
        root_path,
        directory,
    )

    metadata_evidence = next(
        item
        for item in inventory.files
        if item.name == "repo.meta.json"
    )

    if (
        metadata_evidence.size != len(metadata)
        or metadata_evidence.sha256
        != hashlib.sha256(metadata).hexdigest()
    ):
        raise RegistryMigrationError(
            "Repository metadata changed during root inventory"
        )

    return inventory


def inspect_registry_root_for_migration(
    registry_root: str | Path,
) -> RegistryRootInventory:
    """Inventory all identities without modifying the registry.

    The caller must separately establish migration admission
    and trust in the filesystem location.
    """
    try:
        directory = _assert_plain_directory_path(
            registry_root
        )

        entries = tuple(
            sorted(
                directory.iterdir(),
                key=lambda entry: entry.name,
            )
        )

        names = tuple(
            entry.name for entry in entries
        )

        repositories = []
        repository_ids = set()
        repository_roots = set()

        for entry in entries:
            inventory = _inventory_repository(entry)

            identity = inventory.identity

            root_key = os.path.normcase(
                str(
                    Path(identity.root_path).resolve()
                )
            )

            if identity.repo_id in repository_ids:
                raise RegistryMigrationError(
                    "Duplicate repository identity identifier"
                )

            if root_key in repository_roots:
                raise RegistryMigrationError(
                    "Duplicate repository root"
                )

            repository_ids.add(identity.repo_id)
            repository_roots.add(root_key)

            repositories.append(inventory)

        final_names = tuple(
            sorted(
                entry.name
                for entry in directory.iterdir()
            )
        )

        if final_names != names:
            raise RegistryMigrationError(
                "Central registry entries changed during inventory"
            )

        _assert_plain_directory_path(
            registry_root
        )

        return RegistryRootInventory(
            directory=directory,
            repositories=tuple(repositories),
        )

    except RegistryMigrationError:
        raise

    except (OSError, ValueError, TypeError) as exc:
        raise RegistryMigrationError(
            "Cannot inspect central registry for migration"
        ) from exc


def registry_root_payload_matches(
    first: RegistryRootInventory,
    second: RegistryRootInventory,
) -> bool:
    """Compare registry identities and payload evidence.

    Physical central registry locations are intentionally
    excluded from the comparison.
    """
    return tuple(
        (
            item.directory.name,
            item.identity,
            item.files,
        )
        for item in first.repositories
    ) == tuple(
        (
            item.directory.name,
            item.identity,
            item.files,
        )
        for item in second.repositories
    )


__all__ = [
    "RegistryRootInventory",
    "inspect_registry_root_for_migration",
    "registry_root_payload_matches",
]

