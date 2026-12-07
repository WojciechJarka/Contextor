# A-FINAL-F2-I1 — remove autonomous test hold expiration

## IMPLEMENTATION

W `tests/test_mcp_incremental_hydration.py`, wyłącznie w wrapperze `wait_in_persist` pierwszego procesu, zastąpiono `if not release.wait(10): raise TimeoutError(...)` wywołaniem `release.wait()`. Następujące `return real_persist(root, candidate)` pozostało bez zmian. Nie zmieniono reszty workera ani funkcji testowej.

## TEST_HOLD_OWNERSHIP

`entered.set()` poprzedza bezterminowe oczekiwanie na zdarzenie `release`. Wrapper nie kończy hold samodzielnie po 10 sekundach. Właścicielem zwolnienia jest rodzic przez `release.set()` w istniejącym `finally`.

## PARENT_CLEANUP_PRESERVED

Diff nie obejmuje funkcji testowej. Zachowano `release.set()` w `finally`, `join(15)`, warunkowe `terminate()` oraz końcowe `join(5)`.

## ISOLATED_TEST_RESULT

`.venv/Scripts/python.exe -m pytest tests/test_mcp_incremental_hydration.py::test_two_mcp_processes_cannot_enter_local_candidate_concurrently -vv`: exit 0; `1 passed, 2 warnings in 30.39s`.

## MODULE_TEST_RESULT

`.venv/Scripts/python.exe -m pytest tests/test_mcp_incremental_hydration.py -q`: exit 0; `61 passed, 2 warnings in 67.10s`.

## TESTS_COLLECTED

Izolowany przebieg: 1. Przebieg całego modułu: 61.

## TESTS_PASSED

Izolowany przebieg: 1. Przebieg całego modułu: 61.

## TESTS_FAILED

0 w obu przebiegach.

## TESTS_SKIPPED

0 w obu przebiegach.

## WARNINGS

Po dwa `AuthlibDeprecationWarning` w każdym przebiegu, pochodzące z `fastmcp/server/auth/providers/jwt.py:10` (`authlib.jose`) i `authlib/integrations/httpx_client/assertion_client.py:5` (`httpx`). Brak innych zgłoszonych ostrzeżeń.

## FAILURE_EVIDENCE

NONE; oba polecenia pytest zakończyły się kodem 0, więc brak tracebacków niepowodzeń.

## ASSERTIONS_PRESERVED

Pełny diff nie zawiera zmian w funkcji `test_two_mcp_processes_cannot_enter_local_candidate_concurrently`: zachowano `entered.wait(15)`, `ready.wait(15)`, `assert not update_started.wait(0.4)`, asercje exitcode, statusów `UPDATED`/`ERROR`, tekstu `stale`, końcowego `update_started` oraz rewizji snapshotu.

## PRODUCTION_CODE_UNCHANGED

Tak. `git status --short` wykazał jedynie zmieniony plik testowy i `walkthrough.md`; produkcyjne timeouty i mechanizmy blokowania pozostały bez zmian.

## DIFF_CHECK

`git diff --check`: exit 0. Git wypisał informacyjne ostrzeżenia o przyszłej konwersji LF do CRLF dla testu i raportu.

## FILES_CHANGED

- `tests/test_mcp_incremental_hydration.py`

`walkthrough.md` jest wyłącznie raportem.

## EXACT_DIFFS

ACTUAL_DIFF / FULL_DIFF poniżej. Symbol `␠` oznacza pojedynczą końcową spację w oryginalnym wyjściu `git diff`; zamiana symbolu na spację odtwarza dokładną treść linii.

```diff
diff --git a/tests/test_mcp_incremental_hydration.py b/tests/test_mcp_incremental_hydration.py
index 78eee53..b65aa1c 100644
--- a/tests/test_mcp_incremental_hydration.py
+++ b/tests/test_mcp_incremental_hydration.py
@@ -125,8 +125,7 @@ def _cross_process_local_candidate_worker(
     if first:
         def wait_in_persist(root, candidate):
             entered.set()
-            if not release.wait(10):
-                raise TimeoutError("cross-process persistence hold expired")
+            release.wait()
             return real_persist(root, candidate)
␠
         update_file_module._persist_live_engine = wait_in_persist
```
