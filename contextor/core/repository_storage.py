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


def _ensure_default_windows_registry_root() -> Path:
    """Create or validate the private default registry."""
    from contextor.core.windows_private_directory import (
        create_private_directory,
        validate_private_directory,
    )

    _assert_legacy_registry_reset()

    directory = _default_windows_registry_path()

    try:
        create_private_directory(
            directory.parent,
            directory.name,
            allow_system_owner=True,
        )
    except OSError as exc:
        if getattr(exc, "winerror", None) != 183:
            raise

    return validate_private_directory(directory)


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
    """Resolve the configured or default registry root."""

    configured = _configured_registry_root()

    if configured is not None:
        return configured.resolve()

    if os.name == "nt":
        return _ensure_default_windows_registry_root()

    return _legacy_installation_registry_path()


def _ensure_registry_runtime_admission() -> None:
    """Establish process admission on supported platforms."""

    if os.name == "nt":
        from contextor.core.registry_process_admission import (
            ensure_process_registry_admission,
        )

        ensure_process_registry_admission()


def _published_registry_root() -> Path | None:
    """Resolve published Windows migration routing, if present."""

    if os.name != "nt":
        return None

    from contextor.core import registry_admission
    from contextor.core.registry_migration_routing import (
        _read_published_registry_root,
    )

    directory = (
        registry_admission
        .provision_registry_admission_directory()
    )

    return _read_published_registry_root(
        directory
    )


def repository_registry_root() -> Path:
    """Return the authoritative registry after runtime admission."""

    _ensure_registry_runtime_admission()

    published = _published_registry_root()

    if published is None:
        return _resolve_repository_registry_root()

    configured = os.environ.get(
        "CONTEXTOR_REGISTRY_DIR", ""
    ).strip()

    if configured:
        from contextor.core.registry_migration_inventory import (
            RegistryMigrationError,
        )

        configured_root = (
            Path(configured)
            .expanduser()
            .resolve()
        )

        if configured_root != published.resolve():
            raise RegistryMigrationError(
                "Registry override conflicts with published routing"
            )

    return published


__all__ = ["repository_registry_root"]
