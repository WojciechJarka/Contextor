# A11-I2 — Serialized sync dispatch offload

## IMPLEMENTATION

**DIRECT_EVIDENCE** — W `contextor/mcp_server.py` importów `asyncio` już było obecne (linia 112); dodano `contextvars` (114) i `ThreadPoolExecutor` (120). Jeden executor powstaje na poziomie modułu przed `_instrument_mcp_tool`:

```python
_sync_mcp_executor = ThreadPoolExecutor(max_workers=1)
```

Anchor: `contextor/mcp_server.py:896`.

**CODE_PATH_PROVED** — gałąź coroutine `_instrument_mcp_tool` (linie 921–960) nie zmieniła się. Ciało lokalnego `sync_wrapper` (linie 963–995) pozostało takie samo; usunięto tylko jego `@functools.wraps(func)`. Po nim `offloaded_sync_wrapper` zachowuje metadane oryginalnej funkcji, kopiuje bieżący kontekst, tworzy `partial` oryginalnej ścieżki instrumentacji i oczekuje na jej wykonanie we współdzielonym executorze (linie 997–1010). `register_mcp_tool` pozostało bez zmian (linie 1013–1021).

```python
        @functools.wraps(func)
        async def offloaded_sync_wrapper(
            *args: Any, **kwargs: Any
        ) -> Any:
            loop = asyncio.get_running_loop()
            context = contextvars.copy_context()
            call = functools.partial(sync_wrapper, *args, **kwargs)
            return await loop.run_in_executor(
                _sync_mcp_executor,
                context.run,
                call,
            )

        return offloaded_sync_wrapper
```

Nie zmieniono sygnatur ani implementacji poszczególnych narzędzi.

## DISPATCH_CONTRACT

**CONTRACT_PROVED** — `register_mcp_tool` przekazuje wynik `_instrument_mcp_tool` bezpośrednio do FastMCP (`contextor/mcp_server.py:1013–1021`). Runtime introspection rejestru FastMCP w projektowym CPythonie wykazał 29 narzędzi: 25 oryginalnie synchronicznych i 4 oryginalnie asynchroniczne. Tylko pierwsza grupa przechodzi przez nową gałąź; oryginalna asynchroniczna gałąź pozostaje bez zmian.

**DIRECT_EVIDENCE** — testy `tests/mcp/test_mcp_dispatch_concurrency.py` rejestrują funkcje przez rzeczywisty FastMCP Client i `FastMCPTransport`, instrumentując je produkcyjnym `_instrument_mcp_tool`. Testy asercjami sprawdzają: synchroniczne ciało poza wątkiem event loop (linie 45–64), asynchroniczne ciało na wątku event loop (67–85), schemat wymaganych/opcjonalnych argumentów, odrzucanie złych argumentów przed wejściem do ciała i wynik strukturalny (89–137), oraz propagację wyjątku funkcji (139–164).

Wynik po zmianie: **4 passed** w CPython 3.15.2. To potwierdza rzeczywisty dispatch in-memory; nie uruchamiano serwera Contextora.

## CONTEXTVAR_PROPAGATION

**CODE_PATH_PROVED** — każda wywołana coroutine pobiera aktualny loop, wykonuje `contextvars.copy_context()`, a następnie przekazuje `context.run` z `partial(sync_wrapper, ...)` jako callable do `loop.run_in_executor` (`contextor/mcp_server.py:998–1008`). Projektowy CPython 3.15.2 ma w `C:\Python315\Lib\asyncio\base_events.py:889–899` implementację `run_in_executor`, która wywołuje `executor.submit(func, *args)` i opakowuje future przez `futures.wrap_future`. W rezultacie synchroniczne ciało wrappera jest wykonywane we wcześniej skopiowanym `Context`.

Nie ma dedykowanego testu asercją sprawdzającego wartość konkretnego `ContextVar`; potwierdzony jest przepływ wywołań w kodzie i semantyka `Context.run` CPythona.

## EXECUTOR_OWNERSHIP

**DIRECT_EVIDENCE** — właścicielem jest moduł `contextor.mcp_server`: `_sync_mcp_executor` jest jedną globalną instancją `ThreadPoolExecutor(max_workers=1)` (linia 896). Każdy synchroniczny wrapper używa tej samej instancji (linia 1005); executor nie jest tworzony per tool, repozytorium, request ani event loop. `max_workers=1` serializuje wykonanie wszystkich synchronicznych ciał obsługiwanych przez te wrappery.

Asynchroniczne narzędzia (`analyze_project`, `analyze_layer`, `analyze_single_file`, `contextor_profile_analysis`) nadal pozostają w oddzielnej ścieżce async; ich praca nie jest serializowana przez ten executor.

## CANCELLATION_SEMANTICS

**CODE_PATH_PROVED** — w zainstalowanym CPythonie `BaseEventLoop.run_in_executor` wykonuje `executor.submit` (`C:\Python315\Lib\asyncio\base_events.py:889–899`). `asyncio.futures._chain_future` przekazuje anulowanie destination do `source.cancel()` (`C:\Python315\Lib\asyncio\futures.py:372–410`). `concurrent.futures.Future.cancel()` zwraca `False`, jeżeli future jest już `RUNNING` (`C:\Python315\Lib\concurrent\futures\_base.py:359–377`). `_WorkItem.run()` pomija anulowane oczekujące zadanie przez `set_running_or_notify_cancel()` i wykonuje callable po wejściu w stan running (`C:\Python315\Lib\concurrent\futures\thread.py:81–94`). Pojedynczy worker `_worker()` pobiera i wykonuje kolejne elementy kolejki po kolei (`thread.py:97–142`).

Wniosek z tych implementacji: anulowanie coroutine oczekującej na już uruchomione ciało sync nie zatrzymuje tego ciała. Następne synchroniczne wywołanie może zostać zakolejkowane, ale nie rozpocznie się równolegle; jedyny worker przejdzie do niego po zakończeniu bieżącego. Future anulowane zanim worker je rozpocznie może zostać pominięte.

## SERVER_LIFECYCLE_EVIDENCE

**DIRECT_EVIDENCE** — `contextor/mcp_server.py:1403–1432` uruchamia transport przez `asyncio.run(_run())`; `finally` wykonuje `_shutdown_cleanup()` i zwalnia `backend_lease`. `_shutdown_cleanup` zajmuje się procesami MCP i rekordem serwera (`mcp_server.py:1370–1399`). W tych ścieżkach nie ma wywołania `_sync_mcp_executor.shutdown()`.

`contextor/mcp_main.py:6–25` importuje `contextor.mcp_server.main` i wywołuje je raz na wywołanie entrypointu. Produkcyjny launcher backendu uruchamia osobny proces przez `python -u -m contextor.mcp_main` (`contextor/mcp_backend_control.py:579–607`); bootstrap MCP również używa `os.execv(..., "-m", "contextor.mcp_main", ...)` przy zmianie interpretera (`contextor/mcp_server.py:142–165`). Nie znaleziono produkcyjnej pętli ponownego uruchamiania `main()` w tym samym procesie. Jeżeli `main()` zostanie ponownie wywołane w tym samym procesie, modułowy executor nie został zamknięty i pozostaje dostępny do dalszych `submit`. Jeśli proces kończy się, CPython rejestruje `_python_exit` przez `threading._register_atexit` (`C:\Python315\Lib\concurrent\futures\thread.py:23–37`); hook wysyła sentinel i łączy worker threads (`thread.py:23–34`).

Nie potwierdzono, czy jakikolwiek host produkcyjny utrzymuje proces po zakończeniu `mcp_server.main()` i oczekuje natychmiastowego zwolnienia bezczynnego workera. Sama ścieżka lifecycle serwera nie zamyka executora.

## TARGETED_TEST_RESULTS

Projektowy interpreter: `Python 3.15.2`.

Wymagany test rzeczywistego dispatchu:

```text
.venv\Scripts\python.exe -m pytest tests/mcp/test_mcp_dispatch_concurrency.py
4 passed, 2 warnings in 9.38s
```

Celowane testy bezpośrednio wywołujące wynik `_instrument_mcp_tool`:

```text
tests/test_live_activity_status.py::test_explicit_inactive_repo_never_falls_through_to_other_active_repo
tests/test_live_activity_status.py::test_rootless_tool_emits_once_to_each_active_repository
tests/test_live_activity_status.py::test_central_mcp_wrapper_read_only_success
tests/test_live_activity_status.py::test_central_mcp_wrapper_failure_reraises_and_logs
tests/test_live_activity_status.py::test_mcp_analyze_project_wrapper_and_canonical_publish_equivalence
tests/test_live_activity_status.py::test_all_29_registered_mcp_tools_telemetry_against_fastmcp_registry
tests/test_mcp_diagnostics.py::test_wrapper_injects_health_for_analytical_not_found
tests/test_mcp_diagnostics.py::test_wrapper_applies_shared_guard_after_diagnostics_injection
tests/test_mcp_diagnostics.py::test_wrapper_retry_guidance_matches_tool_signature
tests/test_mcp_diagnostics.py::test_wrapper_diagnostics_exception_cannot_replace_successful_tool_result
```

Wynik: **1 passed, 9 failed**. Test `test_explicit_inactive_repo_never_falls_through_to_other_active_repo` przeszedł, lecz jego nieawaitowane wywołanie wrappera nie wykonało funkcji ani telemetry; pass tej asercji nie dowodzi wykonania wrappera. Pozostałe przypadki zawodzą, bo synchroniczne wywołanie wrappera zwraca coroutine; testy oczekują natychmiastowego wyniku lub wyjątku. Pytest zgłosił również ostrzeżenia `coroutine ... was never awaited`.

Celowane testy `.fn` synchronicznych narzędzi:

```text
.venv\Scripts\python.exe -m pytest tests/test_mcp_documentation.py tests/test_canonical_state_contract.py::test_mcp_describe_and_query_tools_share_the_contract tests/mcp/tools/test_get_project_architecture_full_reports.py::test_get_project_architecture_returns_lossless_global_report_bundle_under_50k
6 failed, 10 passed
```

Niepowodzenia: `test_documentation_default_returns_only_index`, `test_get_project_architecture_catalog_version_and_semantics`, `test_single_tool_and_section_filters_load_only_selected_document`, `test_explicit_multi_tool_filter_is_deterministic`, `test_mcp_describe_and_query_tools_share_the_contract`, `test_get_project_architecture_returns_lossless_global_report_bundle_under_50k`. W tych wywołaniach `.fn` zwraca coroutine, którą synchroniczny test przekazuje do `json.loads`.

Pełny odczytowy plik testowy bez uruchamiania analizy:

```text
.venv\Scripts\python.exe -m pytest tests/mcp/tools/test_get_project_architecture_full_reports.py
54 failed, 13 passed in 9.64s
```

Niepowodzenia w tym pliku mają ten sam bezpośredni powód: testy wywołują synchronicznie `mcp_server.get_project_architecture.fn(...)`, a wynik jest coroutine. Nie zmieniano testów.

## REGRESSION_FAILURES

**DIRECT_EVIDENCE** — aktualna zmiana zmienia bezpośredni wynik `_instrument_mcp_tool` i `FunctionTool.fn` synchronicznych narzędzi z synchronicznego wyniku na coroutine do awaitowania. Rzeczywisty dispatch FastMCP działa (4/4 testy), natomiast istniejące testy wykonujące wrapper lub `.fn` bezpośrednio zachowują dawny sync-call contract i w powyższych uruchomieniach zawodzą.

Wyszukiwanie `rg` znalazło bezpośrednie `.fn(` w 10 modułach testowych: `tests/test_canonical_state_contract.py`, `tests/mcp/tools/test_get_project_architecture_full_reports.py`, `tests/test_desktop_mcp_canonical_parity.py`, `tests/test_desktop_mcp_live_incremental_parity.py`, `tests/test_incremental_local_metrics.py`, `tests/test_live_e2e_corrections.py`, `tests/test_live_state_ipc.py`, `tests/test_mcp_documentation.py`, `tests/test_mcp_incremental_hydration.py` i `tests/test_mcp_regressions.py`. Są tam 244 linie dopasowań `.fn(`; część wywołuje narzędzia async, więc nie wszystkie dotyczą tej zmiany. Uruchomiono wskazane wyżej testy wrappera oraz reprezentatywne i całościowe bezpieczne testy odczytu `.fn`; nie uruchamiano reszty plików, w tym testów wejść FULL lub rzeczywistego LIVE.

## UNKNOWN

- Niezweryfikowane pozostałe bezpośrednie wywołania `.fn` w wymienionych modułach; ich testy nie zostały uruchomione, aby nie uruchamiać FULL ani szerszych scenariuszy LIVE poza zakresem.
- Brak dedykowanego testu wartości konkretnego `ContextVar`; transfer wynika z implementacji `copy_context()` → `Context.run` i źródła CPythona.
- Brak dowodu, że host produkcyjny restartuje MCP przez ponowne `main()` w tym samym procesie lub wymaga wtedy natychmiastowego zwolnienia bezczynnego wątku executora.

## FILES_CHANGED

- `contextor/mcp_server.py` — implementacja.
- `walkthrough.md` — raport; zgodnie z kontraktem raportowania nie jest liczony jako zmieniony plik produkcyjny/testowy.
- Testy i dokumentacja nie zostały zmienione.

## FULL_DIFFS

Pełny diff `contextor/mcp_server.py`:

```diff
diff --git a/contextor/mcp_server.py b/contextor/mcp_server.py
index 2de3cc4..09872ef 100644
--- a/contextor/mcp_server.py
+++ b/contextor/mcp_server.py
@@ -111,11 +111,13 @@ The MCP server must start silently and wait for JSON-RPC messages.
 """
 import asyncio
 import atexit
+import contextvars
 import hashlib
 import hmac
 import os
 import sys
 import warnings
+from concurrent.futures import ThreadPoolExecutor
 from pathlib import Path
 
 
@@ -891,6 +893,9 @@ def _emit_mcp_call_telemetry(
     return response
 
 
+_sync_mcp_executor = ThreadPoolExecutor(max_workers=1)
+
+
 def _instrument_mcp_tool(func: Any, tool_name: str) -> Any:
     import functools
     import time
@@ -955,7 +960,6 @@ def _instrument_mcp_tool(func: Any, tool_name: str) -> Any:
                 raise
         return async_wrapper
     else:
-        @functools.wraps(func)
         def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
             op = new_trace_operation("m")
             started = time.monotonic()
@@ -989,7 +993,21 @@ def _instrument_mcp_tool(func: Any, tool_name: str) -> Any:
                 emit_trace("MCP", "CALL_FAIL", op=op, tool=tool_name, elapsed_ms=(time.monotonic() - started) * 1000.0, err=exc)
                 emit_telemetry(root_path=root_path, success=False, error=str(exc), trace_op=op)
                 raise
-        return sync_wrapper
+
+        @functools.wraps(func)
+        async def offloaded_sync_wrapper(
+            *args: Any, **kwargs: Any
+        ) -> Any:
+            loop = asyncio.get_running_loop()
+            context = contextvars.copy_context()
+            call = functools.partial(sync_wrapper, *args, **kwargs)
+            return await loop.run_in_executor(
+                _sync_mcp_executor,
+                context.run,
+                call,
+            )
+
+        return offloaded_sync_wrapper
 
 
 def register_mcp_tool(
```
