# P17-F3-I6-I7-I1 — process lifetime admission

## FILES_CHANGED

- `contextor/core/registry_process_admission.py` — nowy process owner zatrzymujący jedno SHARED admission od pierwszego `ensure()` do `atexit`.
- `tests/test_registry_process_admission.py` — 13 testów ownera, współbieżności wątków, błędów i rzeczywistego OS locka.
- `walkthrough.md` — raport.

## TESTS

- `.\.venv\Scripts\python.exe -m pytest -x -q -o faulthandler_timeout=30 tests/test_registry_process_admission.py`: **13 passed in 1.93s**.
- Wskazany zestaw regresyjny: **122 passed in 21.19s**.
- **CONTRACT_PROVED:** Konstrukcja ownera nie nabywa admission. Pierwsze `ensure()` nabywa raz; kolejne wywołania oraz osiem jednoczesnych wątków nie powodują następnego nabycia. Nieudane nabycie zachowuje wyjątek i nie jest cache’owane, więc następne wywołanie może ponowić próbę.
- **CONTRACT_PROVED:** Dwukrotne `_close_at_exit()` zwalnia tylko raz; zamknięty owner odrzuca następne nabycie. Zmiana PID w teście odrzuca użycie odziedziczonego ownera i nie zwalnia locka należącego do procesu macierzystego.
- **RUNTIME_VERIFIED:** Test z rzeczywistym OS lockiem utrzymał SHARED mimo dwóch `ensure()`; EXCLUSIVE było odrzucone do jawnego zamknięcia ownera, po czym przeszło. Fixture używa izolowanego katalogu, nie profilu produkcyjnego.

## Kontrola MCP

- Nowy moduł początkowo nie był w grafie. Celowana `analyze_single_file` zakończyła się sukcesem; chwilowa odpowiedź po analizie miała `workspace_sync=unverified` z ostrzeżeniem o niepotwierdzonym FileState fingerprint.
- Następne sekwencyjne `get_symbol_implementation` dla `_ProcessRegistryAdmission.ensure`, `_close_at_exit` i `ensure_process_registry_admission` oraz `get_module_context`: `workspace_sync=verified`, `canonical_state=fresh`, rewizja **1632**, `syntax_errors=0`; implementacje i sygnatury zgodne ze źródłem. Graf modułu ma jedną wychodzącą zależność repozytoryjną: `registry_admission`.
- Import modułu tworzy ownera i rejestruje callback `atexit`, ale nie wywołuje `ensure()` ani nie rozwiązuje root; wynika to z aktualnego kodu, a nie z testu rzeczywistego shutdown.

## Ograniczenia i UNKNOWN

- Testy z mockowanym admission dowodzą kontraktu ownera, a ostatni test rzeczywistego OS locka. Symulacja innego PID nie jest testem rzeczywistego fork. Jawne wywołanie `_close_at_exit()` nie dowodzi wykonania callbacka podczas faktycznego końca interpretera.
- Brak integracji z `repository_registry_root()`, Desktop, CLI, MCP, LIVE i migratorem. Mechanizm nie stanowi jeszcze globalnej bariery dla obecnych konsumentów. Nie badano innych tokenów ani aktywnej lokalizacji użytkownika.

## VERDICT

**PASS** — wskazany owner process lifetime spełnia lokalny kontrakt i testy. PASS nie obejmuje integracji admission z konsumentami.

## FULL_DIFFS

### contextor/core/registry_process_admission.py

```diff
diff --git a/contextor/core/registry_process_admission.py b/contextor/core/registry_process_admission.py
new file mode 100644
index 0000000..0b641d4
--- /dev/null
+++ b/contextor/core/registry_process_admission.py
@@ -0,0 +1,80 @@
+
+"""Retain registry runtime admission for the process lifetime."""
+
+from __future__ import annotations
+
+import atexit
+import os
+import threading
+from contextlib import ExitStack
+
+from contextor.core.registry_admission import (
+    RegistryAdmissionError,
+    registry_runtime_admission,
+)
+
+
+class _ProcessRegistryAdmission:
+    """Own one shared admission context for a process."""
+
+    def __init__(self) -> None:
+        self._owner_pid = os.getpid()
+        self._guard = threading.Lock()
+        self._stack: ExitStack | None = None
+        self._closed = False
+
+    def ensure(self) -> None:
+        if os.getpid() != self._owner_pid:
+            raise RegistryAdmissionError(
+                "Inherited registry admission is unsupported"
+            )
+
+        with self._guard:
+            if self._closed:
+                raise RegistryAdmissionError(
+                    "Process registry admission is closed"
+                )
+
+            if self._stack is not None:
+                return
+
+            with ExitStack() as pending:
+                pending.enter_context(
+                    registry_runtime_admission()
+                )
+
+                self._stack = pending.pop_all()
+
+    def _close_at_exit(self) -> None:
+        if os.getpid() != self._owner_pid:
+            return
+
+        with self._guard:
+            if self._closed:
+                return
+
+            self._closed = True
+
+            stack = self._stack
+            self._stack = None
+
+        if stack is not None:
+            stack.close()
+
+
+_process_admission = _ProcessRegistryAdmission()
+
+atexit.register(
+    _process_admission._close_at_exit
+)
+
+
+def ensure_process_registry_admission() -> None:
+    """Acquire shared admission once for the current process."""
+    _process_admission.ensure()
+
+
+__all__ = [
+    "ensure_process_registry_admission",
+]
+
```

### tests/test_registry_process_admission.py

```diff
diff --git a/tests/test_registry_process_admission.py b/tests/test_registry_process_admission.py
new file mode 100644
index 0000000..683d1f5
--- /dev/null
+++ b/tests/test_registry_process_admission.py
@@ -0,0 +1,309 @@
+
+import os
+import threading
+from concurrent.futures import ThreadPoolExecutor
+from contextlib import contextmanager
+
+import pytest
+
+from contextor.core import (
+    registry_process_admission as process_admission,
+)
+from contextor.core.registry_admission import (
+    RegistryAdmissionError,
+    RegistryAdmissionUnavailableError,
+)
+
+
+@pytest.fixture
+def owner():
+    instance = (
+        process_admission._ProcessRegistryAdmission()
+    )
+
+    try:
+        yield instance
+    finally:
+        instance._close_at_exit()
+
+
+@pytest.fixture
+def lifecycle(monkeypatch):
+    events = []
+
+    @contextmanager
+    def acquire():
+        events.append("acquired")
+        try:
+            yield
+        finally:
+            events.append("released")
+
+    monkeypatch.setattr(
+        process_admission,
+        "registry_runtime_admission",
+        acquire,
+    )
+
+    return events
+
+
+def test_constructor_does_not_acquire(
+    owner,
+    lifecycle,
+):
+    assert lifecycle == []
+
+
+def test_first_ensure_retains_admission(
+    owner,
+    lifecycle,
+):
+    owner.ensure()
+
+    assert lifecycle == ["acquired"]
+
+
+def test_repeated_ensure_acquires_only_once(
+    owner,
+    lifecycle,
+):
+    owner.ensure()
+    owner.ensure()
+    owner.ensure()
+
+    assert lifecycle == ["acquired"]
+
+
+def test_shutdown_releases_admission_once(
+    owner,
+    lifecycle,
+):
+    owner.ensure()
+
+    owner._close_at_exit()
+    owner._close_at_exit()
+
+    assert lifecycle == [
+        "acquired",
+        "released",
+    ]
+
+
+def test_shutdown_without_acquisition(
+    owner,
+    lifecycle,
+):
+    owner._close_at_exit()
+
+    assert lifecycle == []
+
+
+def test_closed_owner_rejects_acquisition(
+    owner,
+    lifecycle,
+):
+    owner._close_at_exit()
+
+    with pytest.raises(
+        RegistryAdmissionError,
+        match="closed",
+    ):
+        owner.ensure()
+
+    assert lifecycle == []
+
+
+def test_closed_owner_cannot_reacquire(
+    owner,
+    lifecycle,
+):
+    owner.ensure()
+    owner._close_at_exit()
+
+    with pytest.raises(
+        RegistryAdmissionError,
+        match="closed",
+    ):
+        owner.ensure()
+
+    assert lifecycle == [
+        "acquired",
+        "released",
+    ]
+
+
+def test_failed_acquisition_is_not_cached(
+    owner,
+    monkeypatch,
+):
+    attempts = []
+
+    error = RegistryAdmissionUnavailableError(
+        "Migration is active"
+    )
+
+    @contextmanager
+    def acquire():
+        attempts.append("attempt")
+
+        if len(attempts) == 1:
+            raise error
+
+        yield
+
+    monkeypatch.setattr(
+        process_admission,
+        "registry_runtime_admission",
+        acquire,
+    )
+
+    with pytest.raises(
+        RegistryAdmissionUnavailableError
+    ) as exc_info:
+        owner.ensure()
+
+    assert exc_info.value is error
+    assert attempts == ["attempt"]
+
+    owner.ensure()
+    owner.ensure()
+
+    assert attempts == [
+        "attempt",
+        "attempt",
+    ]
+
+
+def test_concurrent_ensure_acquires_only_once(
+    owner,
+    lifecycle,
+):
+    workers = 8
+
+    barrier = threading.Barrier(
+        workers
+    )
+
+    def ensure():
+        barrier.wait(timeout=10)
+        owner.ensure()
+
+    with ThreadPoolExecutor(
+        max_workers=workers
+    ) as executor:
+        futures = [
+            executor.submit(ensure)
+            for _ in range(workers)
+        ]
+
+        for future in futures:
+            future.result(timeout=15)
+
+    assert lifecycle == ["acquired"]
+
+
+def test_inherited_owner_rejects_acquisition(
+    owner,
+    lifecycle,
+    monkeypatch,
+):
+    original_pid = os.getpid()
+
+    with monkeypatch.context() as patch:
+        patch.setattr(
+            process_admission.os,
+            "getpid",
+            lambda: original_pid + 1,
+        )
+
+        with pytest.raises(
+            RegistryAdmissionError,
+            match="Inherited",
+        ):
+            owner.ensure()
+
+    assert lifecycle == []
+
+
+def test_inherited_shutdown_does_not_release(
+    owner,
+    lifecycle,
+    monkeypatch,
+):
+    owner.ensure()
+
+    original_pid = os.getpid()
+
+    with monkeypatch.context() as patch:
+        patch.setattr(
+            process_admission.os,
+            "getpid",
+            lambda: original_pid + 1,
+        )
+
+        owner._close_at_exit()
+
+    assert lifecycle == ["acquired"]
+
+    owner._close_at_exit()
+
+    assert lifecycle == [
+        "acquired",
+        "released",
+    ]
+
+
+def test_public_api_delegates_to_process_owner(
+    owner,
+    lifecycle,
+    monkeypatch,
+):
+    monkeypatch.setattr(
+        process_admission,
+        "_process_admission",
+        owner,
+    )
+
+    process_admission.ensure_process_registry_admission()
+    process_admission.ensure_process_registry_admission()
+
+    assert lifecycle == ["acquired"]
+
+
+@pytest.mark.skipif(
+    os.name != "nt",
+    reason="Requires native Windows registry admission",
+)
+def test_real_admission_retained_until_shutdown(
+    owner,
+    tmp_path,
+    monkeypatch,
+):
+    from contextor.core import registry_admission
+
+    directory = tmp_path / "admission"
+    directory.mkdir()
+
+    monkeypatch.setattr(
+        registry_admission,
+        "provision_registry_admission_directory",
+        lambda: directory,
+    )
+
+    owner.ensure()
+    owner.ensure()
+
+    with pytest.raises(
+        RegistryAdmissionUnavailableError
+    ):
+        with registry_admission.registry_migration_admission():
+            pytest.fail(
+                "Migration admitted during runtime ownership"
+            )
+
+    owner._close_at_exit()
+
+    with registry_admission.registry_migration_admission():
+        pass
+
```
