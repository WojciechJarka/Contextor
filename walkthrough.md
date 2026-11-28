# P17-F3-I6-I1-R1 — UnlockFileEx ABI correction

## FILES_CHANGED

- `contextor/core/shared_exclusive_lock.py` — dodano jeden `wintypes.DWORD` wyłącznie do `UnlockFileEx.argtypes`.

## TESTS

- Pierwszy wymagany test `test_shared_locks_coexist`: **1 passed in 1.01s**.
- Pełny wskazany plik testów: pierwszych **14** przypadków wyświetlono jako przechodzące, po czym przebieg zatrzymał się na `test_cross_process_owner_death_releases_lock`; przerwano po ponad minucie bez wyniku. Nie jest to `16 passed`.
- Izolowany `test_cross_process_owner_death_releases_lock` również zawiesza się. `faulthandler` po 12 s pokazał stos: `multiprocessing/synchronize.py:304 notify` → `:311 notify_all` → `:352 Event.set` → `tests/test_shared_exclusive_lock.py:43 _cleanup_holder` → `:215 test_cross_process_owner_death_releases_lock`. Ścieżka testu: worker trzyma EXCLUSIVE i czeka na Event; test wywołuje `process.terminate()`, `join()`, a `finally` próbuje `release.set()` w `_cleanup_holder`. To jest minimalny reproducer aktualnej blokady testowej. Nie ustalono przyczyny wewnętrznego oczekiwania `Event.set` poza obserwowanym stosem.
- Żadnego tracebacka nowego błędu produkcyjnego po korekcie ABI nie uzyskano. Test śmierci właściciela nie zakończył się, więc wymagane zwolnienie locka po śmierci procesu pozostaje **UNKNOWN**. Dowód współbieżności międzyprocesowej dotyczy tylko pierwszych ukończonych przypadków (shared coexist i wzajemne blokowanie trybów), nie całego kontraktu.

## MCP i ograniczenia

- Zaległej kontroli Contextor MCP nie wykonywano: prompt warunkuje ją przejściem wszystkich 16 testów, co nie nastąpiło.
- Runtime sprawdzony tylko na Windows/CPython 3.15.2; POSIX = **RUNTIME_NOT_VERIFIED**.
- Prymityw pozostaje niezintegrowany z runtime i admission migracji.

## Status

**BLOCKED** — poprawka ABI przywróciła przejście pierwszego testu, ale obecny test śmierci workera zawiesza się w cleanup `multiprocessing.Event.set`; nie wolno samodzielnie zmieniać testu. Wymagane 16 PASS i dowód zwolnienia locka po śmierci właściciela nie zostały uzyskane.

## FULL_DIFFS

### contextor/core/shared_exclusive_lock.py

```diff
diff --git a/contextor/core/shared_exclusive_lock.py b/contextor/core/shared_exclusive_lock.py
index 1fa28e0..683c734 100644
--- a/contextor/core/shared_exclusive_lock.py
+++ b/contextor/core/shared_exclusive_lock.py
@@ -111,6 +111,7 @@ def _windows_lock_operation(
             wintypes.HANDLE,
             wintypes.DWORD,
             wintypes.DWORD,
+            wintypes.DWORD,
             ctypes.POINTER(OVERLAPPED),
         ]
         operation.restype = wintypes.BOOL
```
