# P17-F3-I6-I1-R2 — crash-safe test worker control

## FILES_CHANGED

- `tests/test_shared_exclusive_lock.py` — wymieniono tylko cztery helpery workera; 16 funkcji testowych, ich asercje, tryby locka, `terminate()` i retry w teście śmierci właściciela pozostały bez zmian.

## TESTS

- Dwa wcześniej blokujące testy: **2 passed in 3.56s**.
- Pełny wskazany plik: **16 passed in 5.27s** na projektowym CPython 3.15.2/Windows.
- `test_cross_process_owner_death_releases_lock` wymusza śmierć procesu trzymającego EXCLUSIVE, potwierdza jego zakończenie i ponowne nabycie EXCLUSIVE. `test_cross_process_shared_owner_death_preserves_other_owner` potwierdza, że po śmierci jednego właściciela SHARED drugi nadal blokuje EXCLUSIVE, a po zwolnieniu umożliwia nabycie. Są to dowody runtime OS locka z izolowanych plików testowych.
- Pozostałe testy międzyprocesowe potwierdzają współistnienie SHARED oraz odmowę dla konfliktujących trybów. Cleanup workera używa Pipe i zamknięcia kanału, bez `Event.set()` po `terminate()`.

## Celowana kontrola Contextor MCP

- `get_module_context(contextor.core.shared_exclusive_lock)`: `workspace_sync=verified`, canonical revision **1618**, `canonical_state=fresh`, `syntax_errors=0` z dostępnością fresh. Graf pokazał zero zależności wychodzących do modułów repo i jeden inbound hard dependency z `tests.test_shared_exclusive_lock`. Importy standardowej biblioteki i Windows API są widoczne w źródle; zerowy fan-out grafu nie jest dowodem braku importów stdlib.
- `get_symbol_implementation` dla `_windows_lock_operation`: pełny symbol z aktualnego źródła, `workspace_sync=verified`, rewizja **1618**; `UnlockFileEx.argtypes` zawiera pięć pozycji zgodnych z pięcioma argumentami wywołania. Diagnostyka składni: zero błędów. Pozostałe globalne diagnostyki projektu nie były przedmiotem tego etapu.

## Ograniczenia

- Runtime zweryfikowany wyłącznie na Windows/CPython 3.15.2. POSIX = **RUNTIME_NOT_VERIFIED**.
- PASS dotyczy wyłącznie prymitywu shared/exclusive. Nie potwierdza gotowości registry migration admission ani integracji z entrypointami.

## Status

**PASS** — 16 testów przeszło, w tym wymuszona śmierć właściciela i ponowne nabycie locka; celowana kontrola MCP jest świeża względem źródła.

## FULL_DIFFS

### tests/test_shared_exclusive_lock.py

```diff
diff --git a/tests/test_shared_exclusive_lock.py b/tests/test_shared_exclusive_lock.py
index 5c56113..468e2fb 100644
--- a/tests/test_shared_exclusive_lock.py
+++ b/tests/test_shared_exclusive_lock.py
@@ -12,43 +12,109 @@ from contextor.core.shared_exclusive_lock import (
 
 
 def _hold_lock(path: str, mode: LockMode, ready, release) -> None:
-    with acquire_file_lock(Path(path), mode):
-        ready.set()
-        if not release.wait(timeout=20):
-            raise TimeoutError("worker release was not signaled")
+    try:
+        with acquire_file_lock(Path(path), mode):
+            ready.send_bytes(b"ready")
+            ready.close()
+
+            if not release.poll(20):
+                raise TimeoutError(
+                    "worker release was not signaled"
+                )
+
+            if release.recv_bytes() != b"release":
+                raise RuntimeError(
+                    "invalid worker release signal"
+                )
+    finally:
+        ready.close()
+        release.close()
 
 
 def _start_holder(path: Path, mode: LockMode):
     context = multiprocessing.get_context("spawn")
-    ready = context.Event()
-    release = context.Event()
+
+    ready_receiver, ready_sender = context.Pipe(
+        duplex=False
+    )
+    release_receiver, release_sender = context.Pipe(
+        duplex=False
+    )
+
     process = context.Process(
         target=_hold_lock,
-        args=(str(path), mode, ready, release),
+        args=(
+            str(path),
+            mode,
+            ready_sender,
+            release_receiver,
+        ),
     )
-    process.start()
-    if not ready.wait(timeout=10):
-        _cleanup_holder(process, release)
-        pytest.fail("worker did not acquire lock")
-    return process, release
+
+    try:
+        process.start()
+    except BaseException:
+        ready_receiver.close()
+        ready_sender.close()
+        release_receiver.close()
+        release_sender.close()
+        raise
+
+    ready_sender.close()
+    release_receiver.close()
+
+    try:
+        if not ready_receiver.poll(10):
+            pytest.fail("worker did not acquire lock")
+
+        try:
+            signal = ready_receiver.recv_bytes()
+        except EOFError:
+            pytest.fail(
+                "worker exited before acquiring lock"
+            )
+
+        assert signal == b"ready"
+
+        return process, release_sender
+
+    except BaseException:
+        _cleanup_holder(process, release_sender)
+        raise
+
+    finally:
+        ready_receiver.close()
 
 
 def _finish_holder(process, release) -> None:
-    release.set()
+    try:
+        release.send_bytes(b"release")
+    finally:
+        release.close()
+
     process.join(timeout=10)
     assert process.exitcode == 0
 
 
 def _cleanup_holder(process, release) -> None:
-    release.set()
+    release.close()
+
     process.join(timeout=3)
+
     if process.is_alive():
         process.terminate()
         process.join(timeout=5)
+
     if process.is_alive():
         process.kill()
         process.join(timeout=5)
 
+    assert not process.is_alive(), (
+        "worker could not be terminated"
+    )
+
+    process.close()
+
 
 def test_shared_locks_coexist(tmp_path):
     path = tmp_path / "gate.lock"
```
