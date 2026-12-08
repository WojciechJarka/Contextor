
"""Persistent routing for a completed Windows registry migration."""

from __future__ import annotations

import json
import os
import stat
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path

from contextor.core.registry_migration_inventory import (
    RegistryMigrationError,
    _assert_plain_directory_path,
    _read_stable_file,
)
from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
    validate_private_directory,
)


ROUTING_FILE_NAME = "registry-routing.json"
ROUTING_SCHEMA_VERSION = 1
REGISTRY_GENERATION_PREFIX = "registry-data-"


def _new_registry_generation_name() -> str:
    return (
        REGISTRY_GENERATION_PREFIX
        + uuid.uuid4().hex
    )


def _generation_name_is_valid(name: object) -> bool:
    if not isinstance(name, str):
        return False

    if not name.startswith(
        REGISTRY_GENERATION_PREFIX
    ):
        return False

    identifier = name[
        len(REGISTRY_GENERATION_PREFIX):
    ]

    try:
        return uuid.UUID(hex=identifier).hex == identifier
    except ValueError:
        return False


def _validate_generation_root(
    directory: Path,
    generation: str,
) -> Path:
    if not _generation_name_is_valid(generation):
        raise RegistryMigrationError(
            "Invalid registry generation name"
        )

    state = directory / generation

    _assert_plain_directory_path(state)

    validate_private_directory(state)

    root = state / "repositories"

    _assert_plain_directory_path(root)

    validate_private_directory(root)

    return root


def _read_published_registry_root(
    directory: Path,
) -> Path | None:
    """Read published routing without repairing invalid state."""
    if os.name != "nt":
        raise RegistryMigrationError(
            "Registry migration routing requires Windows"
        )

    try:
        directory = _assert_plain_directory_path(
            directory
        )

        validate_private_directory(directory)

        path = directory / ROUTING_FILE_NAME

        try:
            metadata = path.lstat()
        except FileNotFoundError:
            return None

        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_file_attributes
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or metadata.st_nlink != 1
        ):
            raise RegistryMigrationError(
                "Invalid registry routing file"
            )

        payload = json.loads(
            _read_stable_file(path)
        )

        if (
            not isinstance(payload, dict)
            or set(payload) != {
                "schema_version",
                "generation",
            }
            or type(payload["schema_version"]) is not int
            or payload["schema_version"]
            != ROUTING_SCHEMA_VERSION
        ):
            raise RegistryMigrationError(
                "Invalid registry routing record"
            )

        return _validate_generation_root(
            directory,
            payload["generation"],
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
            "Cannot read registry routing"
        ) from exc


def _publish_routing_record(
    directory: Path,
    record: dict,
    *,
    validator: Callable[[Path], None] | None = None,
) -> None:
    """Publish a record once using an atomic same-directory rename."""
    temporary: Path | None = None

    try:
        payload = json.dumps(
            record,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=directory,
            prefix=f".{ROUTING_FILE_NAME}.",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)

            written = stream.write(payload)

            if written != len(payload):
                raise RegistryMigrationError(
                    "Incomplete registry routing write"
                )

            stream.flush()
            os.fsync(stream.fileno())

        if validator is not None:
            validator(temporary)

        os.rename(
            temporary,
            directory / ROUTING_FILE_NAME,
        )

        temporary = None

    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def _publish_registry_root(
    directory: Path,
    generation: str,
) -> Path:
    """Publish routing once, without replacing existing routing.

    The caller must hold exclusive migration admission and
    must have completed verified registry copying.

    This operation does not authorize or verify the payload.
    """
    if os.name != "nt":
        raise RegistryMigrationError(
            "Registry migration routing requires Windows"
        )

    try:
        directory = _assert_plain_directory_path(
            directory
        )

        validate_private_directory(directory)

        if (
            _read_published_registry_root(directory)
            is not None
        ):
            raise RegistryMigrationError(
                "Registry routing is already published"
            )

        destination = _validate_generation_root(
            directory,
            generation,
        )

        _publish_routing_record(
            directory,
            {
                "schema_version": ROUTING_SCHEMA_VERSION,
                "generation": generation,
            },
        )

        return destination

    except RegistryMigrationError:
        raise

    except (
        OSError,
        ValueError,
        TypeError,
        PrivateDirectoryError,
    ) as exc:
        raise RegistryMigrationError(
            "Cannot publish registry routing"
        ) from exc


