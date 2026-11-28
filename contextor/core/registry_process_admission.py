
"""Retain registry runtime admission for the process lifetime."""

from __future__ import annotations

import atexit
import os
import threading
from contextlib import ExitStack

from contextor.core.registry_admission import (
    RegistryAdmissionError,
    registry_runtime_admission,
)


class _ProcessRegistryAdmission:
    """Own one shared admission context for a process."""

    def __init__(self) -> None:
        self._owner_pid = os.getpid()
        self._guard = threading.Lock()
        self._stack: ExitStack | None = None
        self._closed = False

    def ensure(self) -> None:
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
                return

            with ExitStack() as pending:
                pending.enter_context(
                    registry_runtime_admission()
                )

                self._stack = pending.pop_all()

    def _close_at_exit(self) -> None:
        if os.getpid() != self._owner_pid:
            return

        with self._guard:
            if self._closed:
                return

            self._closed = True

            stack = self._stack
            self._stack = None

        if stack is not None:
            stack.close()


_process_admission = _ProcessRegistryAdmission()

atexit.register(
    _process_admission._close_at_exit
)


def ensure_process_registry_admission() -> None:
    """Acquire shared admission once for the current process."""
    _process_admission.ensure()


__all__ = [
    "ensure_process_registry_admission",
]

