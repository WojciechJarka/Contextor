# P17-F3-I6-I1 — native shared/exclusive lock primitive

## FILES_CHANGED

- `contextor/core/shared_exclusive_lock.py` (nowy; dosłowny kod specyfikacji)
- `tests/test_shared_exclusive_lock.py` (nowy; 11 przypadków lokalnych i 5 międzyprocesowych z rzeczywistym OS lock)

## Wynik i minimalny reproducer

- Projektowy CPython 3.15.2 na Windows. Uruchomiono `.venv/Scripts/python.exe -m pytest -q tests/test_shared_exclusive_lock.py`; po licznych porażkach i długim oczekiwaniu testów workerów przebieg przerwano. Następnie uruchomiono pojedynczy celowany `test_shared_locks_coexist` z `-x -vv`: **FAILED**.
- Minimalny reproducer: `with acquire_file_lock(tmp_path / "gate.lock", LockMode.SHARED): pass`. Samo wejście może się udać, lecz wyjście zgłasza `TypeError: this function takes 4 arguments (5 given)` w `contextor/core/shared_exclusive_lock.py:118`.
- Dokładna przyczyna: `_windows_lock_operation(..., acquire=False)` ustawia `kernel32.UnlockFileEx.argtypes` na **cztery** parametry (`:109-114`), ale wywołuje funkcję z **pięcioma** (`:118-124`). Oficjalny kontrakt Win32 `UnlockFileEx(HANDLE, DWORD, DWORD, DWORD, LPOVERLAPPED)` ma pięć parametrów: [Microsoft UnlockFileEx](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-unlockfileex). Błąd powstaje w ctypes przed wywołaniem OS.
- `acquire_file_lock()` zamyka deskryptor w `finally`; nie jest to dowód, że `_release()` działa zgodnie z kontraktem. Nie zmieniono kodu dostarczonego w specyfikacji ani kontraktu testowego.

## Pokrycie i ograniczenia

- Współbieżność międzyprocesowa i zwolnienie po śmierci procesu **NIEPOTWIERDZONE**: pełny zestaw nie ukończył się po błędzie podstawowego wyjścia z kontekstu. Nie deklaruje się PASS dla żadnego z tych kontraktów.
- Rzeczywiście uruchomiona platforma: Windows/CPython 3.15.2. POSIX: **UNKNOWN / nie runtime-verified**.
- Celowana kontrola Contextor MCP nie została wykonana po ujawnieniu błędu ABI: warunek STOP nakazał zatrzymać zadanie i zgłosić konkretną niezgodność. Nie wykonano pełnego audytu.
- Prymityw nie został zintegrowany z runtime, registry root ani admission migracji.

## Status

**BLOCKED** — dostarczona implementacja jest niezgodna z sygnaturą Win32 `UnlockFileEx`; wymagany kontrakt release nie działa. Potrzebna poprawiona specyfikacja. Nie projektowano ani nie wdrażano poprawki.

## FULL_DIFFS

### contextor/core/shared_exclusive_lock.py

```diff
diff --git a/contextor/core/shared_exclusive_lock.py b/contextor/core/shared_exclusive_lock.py
new file mode 100644
index 0000000..1fa28e0
--- /dev/null
+++ b/contextor/core/shared_exclusive_lock.py
@@ -0,0 +1,215 @@
+"""Non-blocking shared/exclusive interprocess file locking."""
+
+from __future__ import annotations
+
+import errno
+import os
+from contextlib import contextmanager
+from enum import Enum
+from pathlib import Path
+from typing import Iterator
+
+
+class LockMode(Enum):
+    SHARED = "shared"
+    EXCLUSIVE = "exclusive"
+
+
+class LockUnavailableError(RuntimeError):
+    """The requested lock conflicts with an existing lock."""
+
+
+def _acquire_posix(fd: int, mode: LockMode) -> None:
+    import fcntl
+
+    operation = (
+        fcntl.LOCK_SH
+        if mode is LockMode.SHARED
+        else fcntl.LOCK_EX
+    )
+
+    try:
+        fcntl.flock(
+            fd,
+            operation | fcntl.LOCK_NB,
+        )
+    except OSError as exc:
+        if exc.errno in {errno.EACCES, errno.EAGAIN}:
+            raise LockUnavailableError(
+                "Requested file lock is unavailable"
+            ) from exc
+        raise
+
+
+def _release_posix(fd: int) -> None:
+    import fcntl
+
+    fcntl.flock(fd, fcntl.LOCK_UN)
+
+
+def _windows_lock_operation(
+    fd: int,
+    mode: LockMode,
+    *,
+    acquire: bool,
+) -> None:
+    import ctypes
+    import msvcrt
+    from ctypes import wintypes
+
+    LOCKFILE_FAIL_IMMEDIATELY = 0x00000001
+    LOCKFILE_EXCLUSIVE_LOCK = 0x00000002
+    ERROR_LOCK_VIOLATION = 33
+
+    LOCK_RANGE_LENGTH = 1
+
+    class OVERLAPPED(ctypes.Structure):
+        _fields_ = [
+            ("Internal", ctypes.c_size_t),
+            ("InternalHigh", ctypes.c_size_t),
+            ("Offset", wintypes.DWORD),
+            ("OffsetHigh", wintypes.DWORD),
+            ("hEvent", wintypes.HANDLE),
+        ]
+
+    kernel32 = ctypes.WinDLL(
+        "kernel32",
+        use_last_error=True,
+    )
+
+    handle = msvcrt.get_osfhandle(fd)
+    overlapped = OVERLAPPED()
+
+    if acquire:
+        operation = kernel32.LockFileEx
+        operation.argtypes = [
+            wintypes.HANDLE,
+            wintypes.DWORD,
+            wintypes.DWORD,
+            wintypes.DWORD,
+            wintypes.DWORD,
+            ctypes.POINTER(OVERLAPPED),
+        ]
+        operation.restype = wintypes.BOOL
+
+        flags = LOCKFILE_FAIL_IMMEDIATELY
+
+        if mode is LockMode.EXCLUSIVE:
+            flags |= LOCKFILE_EXCLUSIVE_LOCK
+
+        succeeded = operation(
+            handle,
+            flags,
+            0,
+            LOCK_RANGE_LENGTH,
+            0,
+            ctypes.byref(overlapped),
+        )
+    else:
+        operation = kernel32.UnlockFileEx
+        operation.argtypes = [
+            wintypes.HANDLE,
+            wintypes.DWORD,
+            wintypes.DWORD,
+            ctypes.POINTER(OVERLAPPED),
+        ]
+        operation.restype = wintypes.BOOL
+
+        succeeded = operation(
+            handle,
+            0,
+            LOCK_RANGE_LENGTH,
+            0,
+            ctypes.byref(overlapped),
+        )
+
+    if succeeded:
+        return
+
+    error = ctypes.get_last_error()
+
+    if acquire and error == ERROR_LOCK_VIOLATION:
+        raise LockUnavailableError(
+            "Requested file lock is unavailable"
+        ) from ctypes.WinError(error)
+
+    raise ctypes.WinError(error)
+
+
+def _acquire(fd: int, mode: LockMode) -> None:
+    if os.name == "nt":
+        _windows_lock_operation(
+            fd,
+            mode,
+            acquire=True,
+        )
+    elif os.name == "posix":
+        _acquire_posix(fd, mode)
+    else:
+        raise NotImplementedError(
+            "Unsupported file locking platform"
+        )
+
+
+def _release(fd: int, mode: LockMode) -> None:
+    if os.name == "nt":
+        _windows_lock_operation(
+            fd,
+            mode,
+            acquire=False,
+        )
+    elif os.name == "posix":
+        _release_posix(fd)
+    else:
+        raise NotImplementedError(
+            "Unsupported file locking platform"
+        )
+
+
+@contextmanager
+def acquire_file_lock(
+    path: Path,
+    mode: LockMode,
+) -> Iterator[None]:
+    """Acquire immediately or raise without entering the context.
+
+    The caller owns path selection, directory provisioning,
+    path trust and lock-file lifetime.
+
+    The lock file must not be deleted or replaced while
+    participating processes may use it.
+
+    Independent acquisitions use independent file descriptors.
+    Lock upgrades and inherited ownership are not supported.
+    """
+    if not isinstance(mode, LockMode):
+        raise TypeError("mode must be a LockMode")
+
+    if os.name not in {"nt", "posix"}:
+        raise NotImplementedError(
+            "Unsupported file locking platform"
+        )
+
+    flags = os.O_RDWR | os.O_CREAT
+
+    if os.name == "nt":
+        flags |= os.O_BINARY
+
+    fd = os.open(path, flags, 0o600)
+
+    try:
+        _acquire(fd, mode)
+
+        try:
+            yield
+        finally:
+            _release(fd, mode)
+    finally:
+        os.close(fd)
+
+
+__all__ = [
+    "LockMode",
+    "LockUnavailableError",
+    "acquire_file_lock",
+]
```

### tests/test_shared_exclusive_lock.py

```diff
diff --git a/tests/test_shared_exclusive_lock.py b/tests/test_shared_exclusive_lock.py
new file mode 100644
index 0000000..5c56113
--- /dev/null
+++ b/tests/test_shared_exclusive_lock.py
@@ -0,0 +1,232 @@
+import multiprocessing
+import time
+from pathlib import Path
+
+import pytest
+
+from contextor.core.shared_exclusive_lock import (
+    LockMode,
+    LockUnavailableError,
+    acquire_file_lock,
+)
+
+
+def _hold_lock(path: str, mode: LockMode, ready, release) -> None:
+    with acquire_file_lock(Path(path), mode):
+        ready.set()
+        if not release.wait(timeout=20):
+            raise TimeoutError("worker release was not signaled")
+
+
+def _start_holder(path: Path, mode: LockMode):
+    context = multiprocessing.get_context("spawn")
+    ready = context.Event()
+    release = context.Event()
+    process = context.Process(
+        target=_hold_lock,
+        args=(str(path), mode, ready, release),
+    )
+    process.start()
+    if not ready.wait(timeout=10):
+        _cleanup_holder(process, release)
+        pytest.fail("worker did not acquire lock")
+    return process, release
+
+
+def _finish_holder(process, release) -> None:
+    release.set()
+    process.join(timeout=10)
+    assert process.exitcode == 0
+
+
+def _cleanup_holder(process, release) -> None:
+    release.set()
+    process.join(timeout=3)
+    if process.is_alive():
+        process.terminate()
+        process.join(timeout=5)
+    if process.is_alive():
+        process.kill()
+        process.join(timeout=5)
+
+
+def test_shared_locks_coexist(tmp_path):
+    path = tmp_path / "gate.lock"
+    entered = []
+    with acquire_file_lock(path, LockMode.SHARED):
+        with acquire_file_lock(path, LockMode.SHARED):
+            entered.append(True)
+    assert entered == [True]
+
+
+def test_shared_blocks_exclusive(tmp_path):
+    path = tmp_path / "gate.lock"
+    entered = []
+    with acquire_file_lock(path, LockMode.SHARED):
+        with pytest.raises(LockUnavailableError):
+            with acquire_file_lock(path, LockMode.EXCLUSIVE):
+                entered.append(True)
+    assert entered == []
+
+
+def test_exclusive_blocks_shared(tmp_path):
+    path = tmp_path / "gate.lock"
+    with acquire_file_lock(path, LockMode.EXCLUSIVE):
+        with pytest.raises(LockUnavailableError):
+            with acquire_file_lock(path, LockMode.SHARED):
+                pytest.fail("shared lock entered")
+
+
+def test_exclusive_blocks_exclusive(tmp_path):
+    path = tmp_path / "gate.lock"
+    with acquire_file_lock(path, LockMode.EXCLUSIVE):
+        with pytest.raises(LockUnavailableError):
+            with acquire_file_lock(path, LockMode.EXCLUSIVE):
+                pytest.fail("second exclusive lock entered")
+
+
+def test_exclusive_available_after_shared_release(tmp_path):
+    path = tmp_path / "gate.lock"
+    with acquire_file_lock(path, LockMode.SHARED):
+        pass
+    with acquire_file_lock(path, LockMode.EXCLUSIVE):
+        pass
+
+
+def test_shared_available_after_exclusive_release(tmp_path):
+    path = tmp_path / "gate.lock"
+    with acquire_file_lock(path, LockMode.EXCLUSIVE):
+        pass
+    with acquire_file_lock(path, LockMode.SHARED):
+        pass
+
+
+def test_exception_releases_lock(tmp_path):
+    path = tmp_path / "gate.lock"
+    with pytest.raises(ValueError, match="inside context"):
+        with acquire_file_lock(path, LockMode.EXCLUSIVE):
+            raise ValueError("inside context")
+    with acquire_file_lock(path, LockMode.EXCLUSIVE):
+        pass
+
+
+def test_failed_acquisition_does_not_release_owner(tmp_path):
+    path = tmp_path / "gate.lock"
+    with acquire_file_lock(path, LockMode.EXCLUSIVE):
+        for _ in range(2):
+            with pytest.raises(LockUnavailableError):
+                with acquire_file_lock(path, LockMode.SHARED):
+                    pytest.fail("shared lock entered")
+    with acquire_file_lock(path, LockMode.SHARED):
+        pass
+
+
+def test_lock_file_is_preserved(tmp_path):
+    path = tmp_path / "gate.lock"
+    path.write_bytes(b"original content")
+    with acquire_file_lock(path, LockMode.SHARED):
+        pass
+    with acquire_file_lock(path, LockMode.EXCLUSIVE):
+        pass
+    assert path.is_file()
+    assert path.read_bytes() == b"original content"
+
+
+def test_missing_parent_is_not_created(tmp_path):
+    parent = tmp_path / "missing"
+    with pytest.raises(FileNotFoundError):
+        with acquire_file_lock(parent / "gate.lock", LockMode.SHARED):
+            pytest.fail("lock entered")
+    assert not parent.exists()
+
+
+def test_invalid_mode_is_rejected(tmp_path):
+    path = tmp_path / "gate.lock"
+    with pytest.raises(TypeError, match="LockMode"):
+        with acquire_file_lock(path, "shared"):
+            pytest.fail("lock entered")
+    assert not path.exists()
+
+
+def test_cross_process_shared_locks_coexist(tmp_path):
+    path = tmp_path / "gate.lock"
+    process, release = _start_holder(path, LockMode.SHARED)
+    try:
+        with acquire_file_lock(path, LockMode.SHARED):
+            with pytest.raises(LockUnavailableError):
+                with acquire_file_lock(path, LockMode.EXCLUSIVE):
+                    pytest.fail("exclusive lock entered")
+        _finish_holder(process, release)
+    finally:
+        _cleanup_holder(process, release)
+
+
+def test_cross_process_shared_blocks_exclusive(tmp_path):
+    path = tmp_path / "gate.lock"
+    process, release = _start_holder(path, LockMode.SHARED)
+    try:
+        with pytest.raises(LockUnavailableError):
+            with acquire_file_lock(path, LockMode.EXCLUSIVE):
+                pytest.fail("exclusive lock entered")
+        _finish_holder(process, release)
+        with acquire_file_lock(path, LockMode.EXCLUSIVE):
+            pass
+    finally:
+        _cleanup_holder(process, release)
+
+
+def test_cross_process_exclusive_blocks_both_modes(tmp_path):
+    path = tmp_path / "gate.lock"
+    process, release = _start_holder(path, LockMode.EXCLUSIVE)
+    try:
+        for mode in (LockMode.SHARED, LockMode.EXCLUSIVE):
+            with pytest.raises(LockUnavailableError):
+                with acquire_file_lock(path, mode):
+                    pytest.fail("conflicting lock entered")
+        _finish_holder(process, release)
+        for mode in (LockMode.SHARED, LockMode.EXCLUSIVE):
+            with acquire_file_lock(path, mode):
+                pass
+    finally:
+        _cleanup_holder(process, release)
+
+
+def test_cross_process_owner_death_releases_lock(tmp_path):
+    path = tmp_path / "gate.lock"
+    process, release = _start_holder(path, LockMode.EXCLUSIVE)
+    try:
+        with pytest.raises(LockUnavailableError):
+            with acquire_file_lock(path, LockMode.EXCLUSIVE):
+                pytest.fail("conflicting lock entered")
+        process.terminate()
+        process.join(timeout=10)
+        assert process.exitcode is not None
+
+        deadline = time.monotonic() + 5
+        while True:
+            try:
+                with acquire_file_lock(path, LockMode.EXCLUSIVE):
+                    break
+            except LockUnavailableError:
+                if time.monotonic() >= deadline:
+                    raise
+                time.sleep(0.02)
+    finally:
+        _cleanup_holder(process, release)
+
+
+def test_cross_process_shared_owner_death_preserves_other_owner(tmp_path):
+    path = tmp_path / "gate.lock"
+    process, release = _start_holder(path, LockMode.SHARED)
+    try:
+        with acquire_file_lock(path, LockMode.SHARED):
+            process.terminate()
+            process.join(timeout=10)
+            assert process.exitcode is not None
+            with pytest.raises(LockUnavailableError):
+                with acquire_file_lock(path, LockMode.EXCLUSIVE):
+                    pytest.fail("exclusive lock entered")
+        with acquire_file_lock(path, LockMode.EXCLUSIVE):
+            pass
+    finally:
+        _cleanup_holder(process, release)
```
