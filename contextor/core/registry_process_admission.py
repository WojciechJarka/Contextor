
"""Retain registry runtime admission for the process lifetime."""

from __future__ import annotations

import atexit
import os
import threading
from contextlib import ExitStack
from pathlib import Path

from contextor.core.registry_admission import (
    RegistryAdmissionError,
    registry_runtime_admission,
)
from contextor.core.registry_migration_inventory import (
    RegistryMigrationError,
)
from contextor.core.registry_migration_routing import (
    _read_published_registry_root,
)


def _read_authoritative_root(directory: Path) -> Path:
    root = _read_published_registry_root(directory)

    if root is None:
        raise RegistryMigrationError(
            "Registry storage is not published; "
            "explicit initialization or migration is required"
        )

    return root


def _verify_legacy_retirement() -> None:
    from contextor.core.registry_storage_transition import (
        _legacy_coordination_directory,
        _read_legacy_retirement,
    )

    directory = _legacy_coordination_directory()

    if _read_legacy_retirement(directory) is None:
        raise RegistryMigrationError(
            "Legacy registry authority is not retired"
        )


class _ProcessRegistryAdmission:
    """Own one shared admission context for a process."""

    def __init__(self) -> None:
        self._owner_pid = os.getpid()
        self._guard = threading.Lock()
        self._stack: ExitStack | None = None
        self._closed = False
        self._directory: Path | None = None
        self._root: Path | None = None

    def ensure(self) -> Path:
        if os.getpid() != self._owner_pid:
            raise RegistryAdmissionError(
                "Inherited registry admission is unsupported"
            )

        with self._guard:
            if self._closed:
                raise RegistryAdmissionError(
                    "Process registry admission is closed"
                )

            if self._stack is not None:
                if self._directory is None or self._root is None:
                    raise RegistryAdmissionError(
                        "Process registry admission is inconsistent"
                    )

                current = _read_authoritative_root(
                    self._directory
                )

                if current != self._root:
                    raise RegistryMigrationError(
                        "Registry authority changed during process admission"
                    )

                return self._root

            with ExitStack() as pending:
                directory = pending.enter_context(
                    registry_runtime_admission()
                )

                root = _read_authoritative_root(directory)

                _verify_legacy_retirement()

                self._directory = directory
                self._root = root
                self._stack = pending.pop_all()

                return root

    def _close_at_exit(self) -> None:
        if os.getpid() != self._owner_pid:
            return

        with self._guard:
            if self._closed:
                return

            self._closed = True

            stack = self._stack
            self._stack = None
            self._directory = None
            self._root = None

        if stack is not None:
            stack.close()


_process_admission = _ProcessRegistryAdmission()

atexit.register(
    _process_admission._close_at_exit
)


def ensure_process_registry_admission() -> Path:
    """Return the registry authority admitted for this process."""
    return _process_admission.ensure()


__all__ = [
    "ensure_process_registry_admission",
]

