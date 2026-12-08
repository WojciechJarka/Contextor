"""Dependency-neutral location of Contextor's central repository registry."""

from __future__ import annotations

import os
from pathlib import Path


PRIVATE_REGISTRY_DIRECTORY_NAME = ".contextor-registry"


def _configured_registry_root() -> Path | None:
    """Return the configured path without following links."""

    configured = os.environ.get(
        "CONTEXTOR_REGISTRY_DIR", ""
    ).strip()

    if not configured:
        return None

    return Path(configured).expanduser()


def _default_windows_registry_path() -> Path:
    """Resolve the default registry using the process token."""
    from contextor.core.windows_user_profile import (
        current_windows_user_profile,
    )

    return (
        current_windows_user_profile()
        / PRIVATE_REGISTRY_DIRECTORY_NAME
    )


def _legacy_installation_registry_path() -> Path:
    """Return the former installation-scoped registry path."""
    return (
        Path(__file__).absolute().parents[2]
        / ".contextor"
        / "repositories"
    )


def _assert_legacy_registry_reset() -> None:
    """Require removal of the old registry before fresh initialization."""
    if _legacy_installation_registry_path().exists():
        raise RuntimeError(
            "Legacy installation registry still exists; "
            "explicit fresh reset requires its removal"
        )


def _registry_root_before_resolution() -> Path:
    """Resolve the registry path without creating storage."""

    configured = _configured_registry_root()

    if configured is not None:
        return configured.absolute()

    if os.name == "nt":
        _assert_legacy_registry_reset()
        return _default_windows_registry_path()

    return _legacy_installation_registry_path()


def _resolve_repository_registry_root() -> Path:
    """Resolve the single authoritative registry."""
    if os.name != "nt":
        configured = _configured_registry_root()

        if configured is not None:
            return configured.resolve()

        return _legacy_installation_registry_path()

    from contextor.core.registry_process_admission import (
        ensure_process_registry_admission,
    )
    from contextor.core.registry_migration_inventory import (
        RegistryMigrationError,
    )

    published = ensure_process_registry_admission()

    configured = _configured_registry_root()

    if configured is not None:
        if (
            not configured.is_absolute()
            or ".." in configured.parts
            or configured != published
        ):
            raise RegistryMigrationError(
                "Registry override conflicts with published routing"
            )

    return published


def repository_registry_root() -> Path:
    """Return the authoritative registry after runtime admission."""
    return _resolve_repository_registry_root()


__all__ = ["repository_registry_root"]
