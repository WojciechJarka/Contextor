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


def repository_registry_root() -> Path:
    """Return the central registry after runtime admission."""

    _ensure_registry_runtime_admission()

    return _resolve_repository_registry_root()


__all__ = ["repository_registry_root"]
