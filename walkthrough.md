# P17-F3-I6-I6 — registry admission lifecycle

## FILES_CHANGED

- `contextor/core/registry_admission.py` — nowy wrapper SHARED/EXCLUSIVE wokół zatwierdzonego provisioningu katalogu i OS locka, z kontrolą typu pliku przed i po nabyciu.
- `tests/test_registry_admission.py` — 16 testów współbieżności, konfliktów, wyjątków i walidacji pliku locka.
- `walkthrough.md` — raport.

## TESTS

- `.\.venv\Scripts\python.exe -m pytest -x -q -o faulthandler_timeout=30 tests/test_registry_admission.py`: **16 passed in 4.90s**.
- Wskazany zestaw regresyjny: **109 passed in 13.23s**.
- **RUNTIME_VERIFIED:** Równoczesne konteksty SHARED współistnieją. SHARED blokuje EXCLUSIVE, EXCLUSIVE blokuje SHARED i drugi EXCLUSIVE; po zwolnieniu oba tryby można ponownie nabyć. Osobny proces trzymający SHARED blokował EXCLUSIVE w procesie głównym; po jego zakończeniu EXCLUSIVE przeszło.
- **RUNTIME_VERIFIED:** Wyjątki `OSError` i `LockUnavailableError` podniesione przez ciało chronionego kontekstu zachowały typ i tożsamość. Błąd drugiej walidacji pliku locka zwolnił lock i pozwolił później nabyć EXCLUSIVE.
- **RUNTIME_VERIFIED:** Istniejący plik locka i jego zawartość zostały zachowane. Katalog pod nazwą locka i plik z wieloma hardlinkami zostały odrzucone. Błąd provisioningu nie uruchomił nabywania.
- **CODE_PATH_PROVED:** Konflikt mapuje się na `RegistryAdmissionUnavailableError`; inne błędy nabycia na `RegistryAdmissionError`. Kontrola `lstat` jest przed i po nabyciu, bez usuwania pliku, retry, timeout i globalnego cache uchwytów.

## Kontrola MCP

- `get_symbol_implementation` dla `registry_runtime_admission` i `registry_migration_admission` oraz `get_module_context`: `workspace_sync=verified`, `canonical_state=fresh`, rewizja **1630**, `syntax_errors=0`; sygnatury i implementacje zgodne ze źródłem.
- Graf modułu pokazuje dwie wychodzące zależności: `registry_admission_directory` i `shared_exclusive_lock`. Pierwszy równoległy `get_module_context` zwrócił błąd narzędzia `Resource deadlock avoided`; pojedyncze ponowienie zakończyło się poprawnie. Nie wykonano pełnego audytu.

## Ograniczenia i UNKNOWN

- Testy nowego wrappera izolują provider katalogu przez fixture; nie dowodzą ochrony produkcyjnej ścieżki. Testy locka po śmierci procesu pochodzą z wcześniejszego I1 i nie były tu powtarzane.
- `lstat` przed/po nie wiąże obiektu pliku atomowo z otwartym deskryptorem; podmiana ścieżki między kontrolą a użyciem pozostaje ograniczeniem. Nie badano procesu z tym samym tokenem ani administratora/SYSTEM.
- Mechanizm nie jest jeszcze zintegrowany z Desktop, CLI, MCP, LIVE, rejestrem ani migratorem. PASS nie oznacza globalnej bariery admission dla obecnego runtime.

## VERDICT

**PASS** — zakres samego wrappera admission i jego wskazanych testów został spełniony.

## FULL_DIFFS

### contextor/core/registry_admission.py

```diff
diff --git a/contextor/core/registry_admission.py b/contextor/core/registry_admission.py
new file mode 100644
index 0000000..2e66617
--- /dev/null
+++ b/contextor/core/registry_admission.py
@@ -0,0 +1,115 @@
+
+"""Process-scoped admission for offline registry migration."""
+
+from __future__ import annotations
+
+import stat
+from contextlib import contextmanager
+from pathlib import Path
+from typing import Iterator
+
+from contextor.core.registry_admission_directory import (
+    provision_registry_admission_directory,
+)
+from contextor.core.shared_exclusive_lock import (
+    LockMode,
+    LockUnavailableError,
+    acquire_file_lock,
+)
+
+
+ADMISSION_LOCK_NAME = "registry-admission.lock"
+
+
+class RegistryAdmissionError(RuntimeError):
+    """Registry admission could not be established."""
+
+
+class RegistryAdmissionUnavailableError(
+    RegistryAdmissionError
+):
+    """Another owner holds incompatible registry admission."""
+
+
+def _validate_lock_file(path: Path) -> None:
+    try:
+        metadata = path.lstat()
+    except FileNotFoundError:
+        return
+
+    if (
+        not stat.S_ISREG(metadata.st_mode)
+        or metadata.st_file_attributes
+        & stat.FILE_ATTRIBUTE_REPARSE_POINT
+        or metadata.st_nlink != 1
+    ):
+        raise RegistryAdmissionError(
+            "Registry admission lock is not a plain file"
+        )
+
+
+@contextmanager
+def _registry_admission(
+    mode: LockMode,
+) -> Iterator[None]:
+    try:
+        directory = (
+            provision_registry_admission_directory()
+        )
+
+        path = directory / ADMISSION_LOCK_NAME
+
+        _validate_lock_file(path)
+
+    except RegistryAdmissionError:
+        raise
+    except OSError as exc:
+        raise RegistryAdmissionError(
+            "Cannot establish registry admission location"
+        ) from exc
+
+    from contextlib import ExitStack
+
+    with ExitStack() as stack:
+        try:
+            stack.enter_context(
+                acquire_file_lock(path, mode)
+            )
+
+        except LockUnavailableError as exc:
+            raise RegistryAdmissionUnavailableError(
+                "Registry admission conflicts with an active owner"
+            ) from exc
+
+        except OSError as exc:
+            raise RegistryAdmissionError(
+                "Cannot acquire registry admission"
+            ) from exc
+
+        _validate_lock_file(path)
+
+        yield
+
+
+@contextmanager
+def registry_runtime_admission() -> Iterator[None]:
+    """Hold shared admission for a registry consumer's lifetime."""
+    with _registry_admission(LockMode.SHARED):
+        yield
+
+
+@contextmanager
+def registry_migration_admission() -> Iterator[None]:
+    """Hold exclusive admission throughout offline migration."""
+    with _registry_admission(LockMode.EXCLUSIVE):
+        yield
+
+
+__all__ = [
+    "ADMISSION_LOCK_NAME",
+    "RegistryAdmissionError",
+    "RegistryAdmissionUnavailableError",
+    "registry_runtime_admission",
+    "registry_migration_admission",
+]
+
```

### tests/test_registry_admission.py

```diff
diff --git a/tests/test_registry_admission.py b/tests/test_registry_admission.py
new file mode 100644
index 0000000..7647b56
--- /dev/null
+++ b/tests/test_registry_admission.py
@@ -0,0 +1,343 @@
+
+import os
+
+import pytest
+
+from contextor.core import registry_admission as admission
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Windows registry admission contract",
+)
+
+
+@pytest.fixture
+def directory(tmp_path, monkeypatch):
+    directory = tmp_path / "admission"
+    directory.mkdir()
+
+    monkeypatch.setattr(
+        admission,
+        "provision_registry_admission_directory",
+        lambda: directory,
+    )
+
+    return directory
+
+
+def test_runtime_consumers_can_coexist(directory):
+    with admission.registry_runtime_admission():
+        with admission.registry_runtime_admission():
+            pass
+
+
+def test_runtime_blocks_migration(directory):
+    with admission.registry_runtime_admission():
+        with pytest.raises(
+            admission.RegistryAdmissionUnavailableError
+        ):
+            with admission.registry_migration_admission():
+                pytest.fail("Migration was admitted")
+
+
+def test_migration_blocks_runtime(directory):
+    with admission.registry_migration_admission():
+        with pytest.raises(
+            admission.RegistryAdmissionUnavailableError
+        ):
+            with admission.registry_runtime_admission():
+                pytest.fail("Runtime was admitted")
+
+
+def test_migration_blocks_second_migration(directory):
+    with admission.registry_migration_admission():
+        with pytest.raises(
+            admission.RegistryAdmissionUnavailableError
+        ):
+            with admission.registry_migration_admission():
+                pytest.fail("Second migration was admitted")
+
+
+def test_migration_available_after_runtime_release(directory):
+    with admission.registry_runtime_admission():
+        pass
+
+    with admission.registry_migration_admission():
+        pass
+
+
+def test_runtime_available_after_migration_release(directory):
+    with admission.registry_migration_admission():
+        pass
+
+    with admission.registry_runtime_admission():
+        pass
+
+
+@pytest.mark.parametrize(
+    "factory",
+    [
+        admission.registry_runtime_admission,
+        admission.registry_migration_admission,
+    ],
+)
+def test_body_exception_is_preserved(directory, factory):
+    error = OSError("consumer operation failed")
+
+    with pytest.raises(OSError) as exc_info:
+        with factory():
+            raise error
+
+    assert exc_info.value is error
+
+    with admission.registry_migration_admission():
+        pass
+
+
+def test_body_lock_error_is_not_reclassified(directory):
+    from contextor.core.shared_exclusive_lock import (
+        LockUnavailableError,
+    )
+
+    error = LockUnavailableError(
+        "consumer operation failed"
+    )
+
+    with pytest.raises(
+        LockUnavailableError
+    ) as exc_info:
+        with admission.registry_runtime_admission():
+            raise error
+
+    assert exc_info.value is error
+
+
+def test_lock_file_is_preserved(directory):
+    path = directory / admission.ADMISSION_LOCK_NAME
+
+    path.write_bytes(b"preserved")
+
+    with admission.registry_runtime_admission():
+        pass
+
+    with admission.registry_migration_admission():
+        pass
+
+    assert path.is_file()
+    assert path.read_bytes() == b"preserved"
+
+
+def test_rejects_directory_at_lock_path(directory):
+    path = directory / admission.ADMISSION_LOCK_NAME
+    path.mkdir()
+
+    with pytest.raises(
+        admission.RegistryAdmissionError,
+        match="not a plain file",
+    ):
+        with admission.registry_runtime_admission():
+            pytest.fail("Invalid lock file was accepted")
+
+    assert path.is_dir()
+
+
+def test_rejects_hardlinked_lock_file(directory):
+    original = directory / "original"
+    original.write_bytes(b"preserved")
+
+    path = directory / admission.ADMISSION_LOCK_NAME
+
+    os.link(original, path)
+
+    with pytest.raises(
+        admission.RegistryAdmissionError,
+        match="not a plain file",
+    ):
+        with admission.registry_runtime_admission():
+            pytest.fail("Hardlinked lock file was accepted")
+
+    assert original.read_bytes() == b"preserved"
+    assert path.read_bytes() == b"preserved"
+
+
+def test_provisioning_failure_prevents_acquisition(
+    monkeypatch,
+):
+    error = OSError("Admission directory unavailable")
+
+    def fail_provisioning():
+        raise error
+
+    def unexpected_acquisition(*args, **kwargs):
+        pytest.fail(
+            "Acquisition followed failed provisioning"
+        )
+
+    monkeypatch.setattr(
+        admission,
+        "provision_registry_admission_directory",
+        fail_provisioning,
+    )
+
+    monkeypatch.setattr(
+        admission,
+        "acquire_file_lock",
+        unexpected_acquisition,
+    )
+
+    with pytest.raises(
+        admission.RegistryAdmissionError
+    ) as exc_info:
+        with admission.registry_runtime_admission():
+            pytest.fail("Runtime was admitted")
+
+    assert exc_info.value.__cause__ is error
+
+
+def test_environment_does_not_change_lock_selection(
+    directory,
+    monkeypatch,
+    tmp_path,
+):
+    overrides = {
+        "CONTEXTOR_STATE_DIR": tmp_path / "state",
+        "CONTEXTOR_REGISTRY_DIR": tmp_path / "registry",
+        "APPDATA": tmp_path / "appdata",
+        "USERPROFILE": tmp_path / "profile",
+    }
+
+    with admission.registry_runtime_admission():
+        for key, value in overrides.items():
+            monkeypatch.setenv(key, str(value))
+
+        with pytest.raises(
+            admission.RegistryAdmissionUnavailableError
+        ):
+            with admission.registry_migration_admission():
+                pytest.fail("Admission domain was split")
+
+    assert all(
+        not path.exists()
+        for path in overrides.values()
+    )
+
+
+def test_post_acquisition_validation_failure_releases_lock(
+    directory,
+    monkeypatch,
+):
+    original = admission._validate_lock_file
+    calls = []
+
+    def validate(path):
+        original(path)
+        calls.append(path)
+
+        if len(calls) == 2:
+            raise admission.RegistryAdmissionError(
+                "Post-acquisition validation failed"
+            )
+
+    with monkeypatch.context() as patch:
+        patch.setattr(
+            admission,
+            "_validate_lock_file",
+            validate,
+        )
+
+        with pytest.raises(
+            admission.RegistryAdmissionError,
+            match="Post-acquisition validation failed",
+        ):
+            with admission.registry_runtime_admission():
+                pytest.fail("Invalid admission was accepted")
+
+    assert len(calls) == 2
+
+    with admission.registry_migration_admission():
+        pass
+
+
+def _hold_runtime(directory, connection):
+    from pathlib import Path
+
+    from contextor.core import registry_admission as worker
+
+    worker.provision_registry_admission_directory = (
+        lambda: Path(directory)
+    )
+
+    try:
+        with worker.registry_runtime_admission():
+            connection.send("ready")
+
+            if not connection.poll(20):
+                raise TimeoutError(
+                    "Worker release was not signaled"
+                )
+
+            if connection.recv() != "release":
+                raise RuntimeError(
+                    "Invalid release signal"
+                )
+    finally:
+        connection.close()
+
+
+def test_cross_process_runtime_blocks_migration(directory):
+    import multiprocessing
+
+    context = multiprocessing.get_context("spawn")
+    parent, child = context.Pipe()
+
+    process = context.Process(
+        target=_hold_runtime,
+        args=(str(directory), child),
+    )
+
+    try:
+        process.start()
+    except BaseException:
+        parent.close()
+        child.close()
+        process.close()
+        raise
+
+    child.close()
+
+    try:
+        assert parent.poll(20)
+        assert parent.recv() == "ready"
+
+        with admission.registry_runtime_admission():
+            with pytest.raises(
+                admission.RegistryAdmissionUnavailableError
+            ):
+                with admission.registry_migration_admission():
+                    pytest.fail("Migration was admitted")
+
+        parent.send("release")
+
+        process.join(timeout=10)
+        assert process.exitcode == 0
+
+        with admission.registry_migration_admission():
+            pass
+
+    finally:
+        parent.close()
+
+        process.join(timeout=3)
+
+        if process.is_alive():
+            process.terminate()
+            process.join(timeout=5)
+
+        if process.is_alive():
+            process.kill()
+            process.join(timeout=5)
+
+        assert not process.is_alive()
+        process.close()
+
```
