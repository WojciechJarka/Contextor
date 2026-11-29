"""Dependency-neutral location of Contextor's central repository registry."""

from __future__ import annotations

import os
from pathlib import Path


def _resolve_repository_registry_root() -> Path:
    """Resolve the configured registry location without admission."""

    configured = os.environ.get(
        "CONTEXTOR_REGISTRY_DIR", ""
    ).strip()

    if configured:
        return Path(configured).expanduser().resolve()

    installation_root = Path(__file__).resolve().parents[2]

    return installation_root / ".contextor" / "repositories"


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
