# A05-I1 — DIRECT_EVIDENCE

## Findings / action

Źródłowe anchory przed zmianą: `contextor/core/api/facade.py:2073-2074` zaczynał zapis layer bundle po `progress.begin`, `:2243-2244` wykonywał `hydrated.engine.update_file` po `checkpoint`, a `:2368-2369` zapisywał pierwszy JSON single-file po nadaniu `module_name`. Dodano dokładnie trzy wywołania istniejącego `progress.enter_non_cancellable_phase()` w tych miejscach. W hydrated ścieżka przekracza granicę przed mutacją silnika/LIVE publish; w state-only i fallback przekracza ją przed pierwszym zapisem JSON. Ponowne wywołanie w hydrated korzysta z idempotentności metody (`facade.py:518-527` po A04-I1). Callbacki i finalizacja pozostały bez zmian.

**Semantyczna granica:** `_StagedProgress` po wejściu w tę fazę nadal wywołuje callback, lecz jego `False` nie przerywa dalszego przebiegu. Wyjątek callbacka nadal może przerwać analizę po efektach; ta zmiana nie obiecuje atomowości raportów ani LIVE. Sam `execute_layer_pipeline` może zapisać wyniki po granicy; szczegółowej atomowości wewnątrz tej funkcji tutaj nie certyfikowano.

## Test / MCP

Uruchomiono `\.venv\Scripts\python.exe -m pytest -q tests/test_cancellation.py tests/test_live_single_file_reuse.py tests/test_layer_state_only_hydration.py tests/test_mcp_regressions.py::test_single_file_report_is_written_end_to_end tests/test_mcp_regressions.py::test_layer_isolation_addresses_nested_dotted_and_path_layers tests/test_full_analysis_coordination.py::test_scoped_facade_releases_lease_after_report_failure tests/test_full_analysis_coordination.py::test_scoped_facade_releases_lease_after_success`: **33 passed**, exit 0; 2 ostrzeżenia deprecation z FastMCP/Authlib. Test idempotentności potwierdza brak dodatkowego callbacka na ponownej granicy oraz dalsze trzy callbacki mimo `False`. Pozostałe testy obejmują state-only, zmianę pliku z hydrated engine, fallback/report i realną ścieżkę publikacji LIVE. `git diff --check` dla zmienionych plików: exit 0.

Contextor MCP `get_symbol_implementation` dla obu zmienionych funkcji początkowo zwrócił `stale_source`, revision 20, `workspace_sync=out_of_sync`; po synchronizacji selektywny ponowny odczyt zwrócił `resolved`, revision 21, `workspace_sync=verified`: `_analyze_layer_uncoordinated` linie 1898–2098, `_analyze_single_file_uncoordinated` 2148–2452. To potwierdza stan source, nie runtime adoption przez bieżący proces MCP. Restartu nie wykonano.

**DIRECT_EVIDENCE:** aktualne anchory, wynik testów i freshness MCP. **CODE_PATH_PROVED:** granice następują przed wskazanymi efektami. **CONTRACT_PROVED:** focused testy ścieżek i test idempotentności. **UNKNOWN:** zachowanie po wyjątku callbacka po granicy oraz przyjęcie nowego facade przez istniejący backend. Zmiana facade wymaga reloadu runtime przed certyfikacją bieżącego procesu. Następny etap tylko po `proceduj`.

`FILES_CHANGED` (poza walkthrough.md):

- `contextor/core/api/facade.py`
- `tests/test_cancellation.py`

## ACTUAL_DIFF / FULL_DIFFS

```diff
diff --git a/contextor/core/api/facade.py b/contextor/core/api/facade.py
index 85e9ad4..d45396c 100644
--- a/contextor/core/api/facade.py
+++ b/contextor/core/api/facade.py
@@ -2071,6 +2071,7 @@ class ContextorFacade:
         from contextor.core.reporting_engine.io_manager import write_layer_reports
         
         progress.begin("Writing layer report bundle")
+        progress.enter_non_cancellable_phase()
         execute_layer_pipeline(
             repo_name,
             layer_name,
@@ -2241,6 +2242,7 @@ class ContextorFacade:
                 "Refreshing selected file in LIVE context"
             )
             checkpoint(update_progress, f"Refreshing {file.name}", 0, 1)
+            progress.enter_non_cancellable_phase()
             update_result = hydrated.engine.update_file(str(file))
             if update_result.status in {"SYNTAX_ERROR", "ERROR"}:
                 location = ""
@@ -2366,6 +2368,7 @@ class ContextorFacade:
             progress_callback=progress.items,
         )
         compact_report["module_name"] = report["module_name"]
+        progress.enter_non_cancellable_phase()
         save_single_file_report(compact_report, output)
         snapshot_dir = output_dir() / f"{Path(repo_root).resolve().name}_{datestamp}"
         snapshot_json = snapshot_dir / f"single_{slug}.json"
diff --git a/tests/test_cancellation.py b/tests/test_cancellation.py
index 3b6317c..46b668b 100644
--- a/tests/test_cancellation.py
+++ b/tests/test_cancellation.py
@@ -82,6 +82,35 @@ def test_staged_progress_does_not_swallow_callback_failure():
         progress.enter_non_cancellable_phase()
 
 
+def test_staged_progress_commit_boundary_is_idempotent():
+    from contextor.core.api.facade import _StagedProgress
+
+    cancelled = False
+    calls = []
+
+    def callback(*args):
+        calls.append(args)
+        return not cancelled
+
+    progress = _StagedProgress(callback, total_stages=2)
+    progress.begin("Preparing")
+    progress.enter_non_cancellable_phase()
+
+    cancelled = True
+    previous_count = len(calls)
+
+    progress.enter_non_cancellable_phase()
+
+    assert len(calls) == previous_count
+
+    items = progress.begin("Finalizing")
+    checkpoint(items, "Writing result", 0, 1)
+    progress.finish()
+
+    assert len(calls) == previous_count + 3
+    assert calls[-1][0] == calls[-1][1]
+
+
 def test_checkpoint_is_a_noop_without_a_callback():
     checkpoint(None, "working")
 
```
