# R01.5-A-I2 — instrumentacja get_project_architecture

## FINDINGS

DIRECT_EVIDENCE: Pobrana instrukcja I2 miała `STATUS: CONTINUE` oraz `WALKTHROUGH_COMMIT: 018f55a40e98533ea689918968851878689f7292`, zgodny z raportem I1-R1. Dokładne anchory w source i testach pasowały do aktualnego checkoutu. Przed zmianą sprawdzono walidator historyczny: przy `validation_error is None` istnieją `payload["semantic_evidence"]`, `available`, `freshness_at_report_generation` i `status` o spodziewanych typach; projekcja selection_error i niedostępny raport mają odrębne ścieżki. Contextor lineage dla właściciela był zbadany w D1; nie powtarzano szerokiej analizy.

CODE_PATH_PROVED: Recorder jest tworzony raz na początku funkcji publicznej, również przy wywołaniu bez wrappera. Wymagane punkty: selection, report_read, cycle_report_validation, cycle_projection, live_lookup, live_derivation_failure, live_overlay, materialization, output_guard, implementation_failure, response. Parametr `log` jest jawnie przekazywany przez prywatne helpery. Przy T=0 warunki `log is not None and log.wants(...)` omijają budowę faktów. Żaden punkt nie czyta ponownie raportu, nie hashuje go ani nie serializuje go dla logowania. Rekordy nie zawierają pełnych raportów ani komunikatów wyjątków. `response` oznacza utworzenie wyniku implementacji, nie dostarczenie klientowi.

CONTRACT_PROVED w zakresie celowanych testów: porównanie wyniku przy T=0 i T>0 obejmuje zwykłą odpowiedź, błędy walidacji, brakujące/niepoprawne raporty, niedostępny LIVE, błąd projekcji, guard `confirmation_required`, awarię storage loggera i błąd implementacji. Test limitu sprawdza pierwsze dwa `report_read` przy T=2. Nie jest to dowód runtime adoption ani pełnej poprawności semantycznej MCP-01.

## ACTIONS

Zmieniono pliki I2: `contextor/mcp/tools/get_project_architecture.py`, `tests/conftest.py`, `tests/mcp/tools/test_get_project_architecture_full_reports.py`, `audyt MCP.txt`, `refaktoryzacja MCP.md`. Poprzednie lokalne zmiany I1-R1 w `contextor/core/paths.py`, `contextor/core/semantic_logging.py`, `contextor/core/analysis/profile_runner.py`, `contextor/core/analysis/profile_worker.py`, `contextor/core/profiling/runner.py` i `tests/test_semantic_logging.py` pozostają niecommitowane; ich pełne diffy są ponownie włączone poniżej, aby raport pokazywał cały rzeczywisty diff workspace względem HEAD. Lokalnego `audyt.txt` nie dotknięto i nie włączono do raportu.

## TEST_RESULT

Pierwszy przebieg dokładnego celowanego zestawu I2: 158 passed, 1 failed, 2 ostrzeżenia zależności w 11.20s. Failure: `test_semantic_logging_implementation_failure_preserves_existing_error` zgłosił `NameError: snapshot is not defined`, ponieważ patch wstawił nowy blok po przedostatniej asercji istniejącego `test_d4c_graph_drift_marks_semantics_stale`, przenosząc jego ostatnią asercję do nowego testu. To błąd miejsca wstawienia, nie dowód usterki produkcyjnej. Przywrócono oryginalną asercję `snapshot.graph_sha256 == fingerprint_hard_edges(...)` do oryginalnego testu bez zmiany jej treści. Ponowny przebieg wyłącznie dwóch dotkniętych testów: 2 passed, 2 ostrzeżenia w 5.59s. Reszty 158 przechodzących testów nie powtarzano. `git diff --check` dla zmienionych source/test/docs: exit 0; Git podał jedynie notyfikacje LF/CRLF.

## LIMITATIONS

Nie uruchomiono pełnego pytest, produkcyjnego FULL ani profilera. Nie restartowano backendu; nowy kod serwera wymaga reloadu przed weryfikacją runtime freshness. GUI i pomiar narzutu ON/OFF pozostają otwarte. Brak rekordu nie dowodzi braku zdarzenia (T, błędy logowania). Ustawienie T=0 nadal powoduje odczyt ustawienia przy początku wywołania. 01.09/G14, pozostałe MCP-01 i cały R01 nie są zamknięte.

## FILES_CHANGED

I2:
- `contextor/mcp/tools/get_project_architecture.py`
- `tests/conftest.py`
- `tests/mcp/tools/test_get_project_architecture_full_reports.py`
- `audyt MCP.txt`
- `refaktoryzacja MCP.md`

Wcześniejsze I1-R1, nadal lokalnie zmienione:
- `contextor/core/paths.py`
- `contextor/core/semantic_logging.py`
- `contextor/core/analysis/profile_runner.py`
- `contextor/core/analysis/profile_worker.py`
- `contextor/core/profiling/runner.py`
- `tests/test_semantic_logging.py`

## ACTUAL_DIFF / FULL_DIFF

Pełny rzeczywisty diff workspace względem HEAD, obejmujący I1-R1 i I2. Wpisy I1-R1 w obu rejestrach i pliki infrastruktury są wcześniejszym etapem; obecny I2 dotyczy funkcji narzędzia, fixtures, nowych testów architektury oraz nowych wpisów I2 w rejestrach. Diff zawiera dosłowne spacje i tabulatory oryginalnych linii.

```diff
diff --git a/audyt MCP.txt b/audyt MCP.txt
index 57c833d..04be54c 100644
--- a/audyt MCP.txt	
+++ b/audyt MCP.txt	
@@ -3308,3 +3308,27 @@ AUDITOR DECISION:
 Zachować i rozbudować istniejące mechanizmy; nie tworzyć automatycznie trzeciego silnika. W przyszłości zapewnić atomowe pomiary rzeczywistych operacji i modularność per MCP tool przy wspólnej infrastrukturze; inclusive/exclusive timing i korelację współbieżności; rozdzielenie producenta/konsumenta; mierzalny overhead; reprodukowalne benchmarki; pasywny odczyt profili; konfigurowalny zwarty output. Nie optymalizować na podstawie niezweryfikowanej interpretacji overlap. Architektura szczegółowa dopiero w syntezie MCP-01–29; dostosowywać profiler do docelowych mechanizmów refaktoryzowanych narzędzi i kontrolować narzut.
 
 === END MCP-29 ===
+
+=== R01.5-A-I1-R1 — semantyczne logowanie, infrastruktura (2026-12-11) ===
+
+STATUS: focused implementation verified; instrumentacja get_project_architecture, GUI i runtime adoption pozostają otwarte. Nie jest to PASS MCP-01 ani zamknięcie 01.09/G14.
+
+ZAKRES: Dodano osobny resolver logów i ustawienia T, leniwe rekordy JSONL per wywołanie, limit pierwszych T udanych zapisów na punkt oraz wyciszenie podczas obecnych ścieżek profilera. Nie zmieniono publicznego outputu MCP, istniejącego trace, IPC ani canonical state.
+
+DOWODY: Przed implementacją izolowany CPython potwierdził ochronę przed wyjątkiem handlera, rollback bajtowy short write/wyjątku po prefiksie oraz kwarantannę po awarii rollbacku. Po zmianie 34 celowane testy przeszły. Pełny diff i szczegóły w walkthrough.md etapu R01.5-A-I1-R1. T=0 nie alokuje rekorderów ani logów w testowanej ścieżce.
+
+OGRANICZENIA: Bez fsync i gwarancji kompletności po awarii procesu/nośnika; przy nieudanym rollbacku i kwarantannie plik .jsonl może być niekompletny. Ustawienie T=0 nadal wymaga odczytu pliku. Runtime MCP wymaga reloadu przed oceną świeżej wersji. Brak integracji narzędzia i GUI; brak certyfikacji LIVE.
+
+=== END R01.5-A-I1-R1 ===
+
+=== R01.5-A-I2 — instrumentacja get_project_architecture (2026-12-11) ===
+
+STATUS: lokalna implementacja i testy celowane, bez certyfikacji runtime. Nie zamyka MCP-01, 01.09/G14 ani R01.
+
+PUNKTY: selection, report_read, cycle_report_validation, cycle_projection, live_lookup, live_derivation_failure, live_overlay, materialization, output_guard, implementation_failure, response. Recorder per bezpośrednie wywołanie funkcji; przekazywany jawnie do prywatnych helperów. T=0 omija budowę faktów; limit pierwszych T udanych zapisów na punkt pozostaje z I1. Nie zmieniono publicznej sygnatury ani formatu odpowiedzi.
+
+DOWODY: Próby T=0 vs T>0 wykazały równoważność odpowiedzi dla sukcesu, walidacji, braków raportów/LIVE, selekcji, guarda i błędu implementacji. Pierwszy przebieg zestawu celowanego: 158 passed, 1 failed z powodu błędnego miejsca wstawienia nowego bloku testów (istniejąca asercja została omyłkowo przeniesiona do nowego testu). Przywrócono ją bez zmiany treści; oba dotknięte testy przeszły w ponownym przebiegu. Pełny diff I2 i ograniczenia są w walkthrough.md etapu R01.5-A-I2.
+
+OGRANICZENIA: Bez suwaka GUI, restartu/adopcji backendu, LIVE i pomiaru kosztu ON/OFF. Brak rekordu nie dowodzi braku zdarzenia. Rekord response oznacza przygotowanie wyniku, nie dostarczenie klientowi. Nie deklarowano końcowego PASS narzędzia.
+
+=== END R01.5-A-I2 ===
diff --git a/contextor/core/analysis/profile_runner.py b/contextor/core/analysis/profile_runner.py
index 21c73d9..171f76c 100644
--- a/contextor/core/analysis/profile_runner.py
+++ b/contextor/core/analysis/profile_runner.py
@@ -13,6 +13,8 @@ from contextor.core.runtime_trace import (
     new_trace_operation,
     trace_operation,
 )
+from contextor.core.semantic_logging import suppress_semantic_logging
+@suppress_semantic_logging()
 def run_analysis_profile(
     repo_path: str | Path,
     *,
diff --git a/contextor/core/analysis/profile_worker.py b/contextor/core/analysis/profile_worker.py
index d2c96c5..7c6de17 100644
--- a/contextor/core/analysis/profile_worker.py
+++ b/contextor/core/analysis/profile_worker.py
@@ -1,11 +1,13 @@
 from __future__ import annotations
 import json
 import multiprocessing
+import os
 import sys
 from pathlib import Path
 from typing import Any
 from contextor.core.analysis.profile_runner import run_analysis_profile
 from contextor.core.profiling.runner import run_probe, validate_probe_request
+from contextor.core.semantic_logging import SEMANTIC_LOG_SUPPRESSION_ENV
 def execute_profile_request(payload: object) -> dict[str, object]:
     if not isinstance(payload, dict): raise ValueError("profile worker request must be a JSON object")
     repo_path = payload.get("repo_path")
@@ -27,5 +29,7 @@ def main() -> int:
     payload: Any = json.loads(sys.stdin.buffer.read().decode("utf-8")); result = execute_profile_request(payload)
     sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(",", ":"))); sys.stdout.flush(); return 0
 if __name__ == "__main__":
-    multiprocessing.freeze_support(); raise SystemExit(main())
+    os.environ[SEMANTIC_LOG_SUPPRESSION_ENV] = "1"
+    multiprocessing.freeze_support()
+    raise SystemExit(main())
 __all__ = ["execute_profile_request", "main"]
diff --git a/contextor/core/paths.py b/contextor/core/paths.py
index 23aeb07..b70d571 100644
--- a/contextor/core/paths.py
+++ b/contextor/core/paths.py
@@ -54,6 +54,14 @@ def runtime_logs_dir() -> Path:
     return _resolve_runtime_logs_dir()
 
 
+def semantic_logs_dir() -> Path:
+    return runtime_logs_dir() / "semantic"
+
+
+def semantic_logging_settings_path() -> Path:
+    return state_dir() / "semantic_logging.json"
+
+
 # ==========================================================
 # RESOLUTION HELPERS
 # ==========================================================
diff --git a/contextor/core/profiling/runner.py b/contextor/core/profiling/runner.py
index 24da607..a02a6e8 100644
--- a/contextor/core/profiling/runner.py
+++ b/contextor/core/profiling/runner.py
@@ -7,6 +7,7 @@ from time import perf_counter_ns
 
 from contextor.core.profiling.atomic import AtomicRecorder
 from contextor.core.profiling.registry import SCHEMA, get_scope, validate_scope_presets
+from contextor.core.semantic_logging import suppress_semantic_logging
 
 MAX_OUTPUT_BYTES = 15 * 1024
 
@@ -65,6 +66,7 @@ def _base(scope: str, selected: tuple[str, ...], samples: int, warmup: int,
     }
 
 
+@suppress_semantic_logging()
 def run_probe(repo_path: str | Path, scope: str, presets: list[str], samples: int,
               warmup: int, result_view: str) -> dict[str, object]:
     selected = validate_probe_request(scope, presets, samples, warmup, result_view)
diff --git a/contextor/mcp/tools/get_project_architecture.py b/contextor/mcp/tools/get_project_architecture.py
index 1db6183..9d8e1f6 100644
--- a/contextor/mcp/tools/get_project_architecture.py
+++ b/contextor/mcp/tools/get_project_architecture.py
@@ -5,6 +5,7 @@ from contextor.core.paths import report_io_path
 from typing import Any
 
 from contextor.core.analysis.state_manager import module_current_truth
+from contextor.core.semantic_logging import SemanticLog, begin_semantic_log
 from contextor.mcp import query_helpers
 from contextor.mcp import report_helpers
 from contextor.mcp import runtime as mcp_runtime
@@ -45,6 +46,13 @@ def _error(code: str, **details: Any) -> str:
     )
 
 
+def _logged_error(log: SemanticLog | None, code: str, **details: Any) -> str:
+    response = _error(code, **details)
+    if log is not None and log.wants("response"):
+        log.emit("response", status="error", error=code)
+    return response
+
+
 def _stale_module_truths(state: Any) -> dict[str, dict[str, Any]]:
     module_names = set(getattr(state, "modules", {}) or {}) | set(
         getattr(state, "artifacts", {}) or {}
@@ -89,11 +97,15 @@ def _load_report(
     root: Path,
     field: str,
     suffix: str,
+    *,
+    log: SemanticLog | None = None,
 ) -> tuple[Any, dict[str, Any]]:
     filename = suffix
     try:
         path = report_helpers.get_canonical_report(root, filename)
     except Exception as exc:
+        if log is not None and log.wants("report_read"):
+            log.emit("report_read", field=field, outcome="lookup_failed", exception_type=type(exc).__name__)
         unavailable = {
             "available": False,
             "state": "unavailable",
@@ -110,6 +122,8 @@ def _load_report(
         }
 
     if path is None:
+        if log is not None and log.wants("report_read"):
+            log.emit("report_read", field=field, outcome="not_found")
         unavailable = {
             "available": False,
             "state": "unavailable",
@@ -128,6 +142,8 @@ def _load_report(
     try:
         payload = json.loads(report_io_path(path).read_text(encoding="utf-8"))
     except (OSError, json.JSONDecodeError) as exc:
+        if log is not None and log.wants("report_read"):
+            log.emit("report_read", field=field, outcome="read_or_decode_failed", exception_type=type(exc).__name__)
         unavailable = {
             "available": False,
             "state": "invalid",
@@ -145,6 +161,8 @@ def _load_report(
         }
 
     payload_bytes = serialized_json_bytes(payload)
+    if log is not None and log.wants("report_read"):
+        log.emit("report_read", field=field, outcome="read", serialized_bytes=payload_bytes)
     return payload, {
         "available": True,
         "field": field,
@@ -159,15 +177,17 @@ def _load_report(
 
 def _load_report_bundle(
     root: Path,
+    *,
+    log: SemanticLog | None = None,
 ) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
     reports: dict[str, Any] = {}
     catalog: dict[str, dict[str, Any]] = {}
     for field, suffix in _REPORT_FILES:
-        payload, metadata = _load_report(root, field, suffix)
+        payload, metadata = _load_report(root, field, suffix, log=log)
         reports[field] = payload
         catalog[field] = metadata
     for field, _suffix in _OPTIONAL_REPORT_FILES:
-        payload, metadata = _load_cycle_semantics_report(root)
+        payload, metadata = _load_cycle_semantics_report(root, log=log)
         reports[field] = payload
         catalog[field] = metadata
     return reports, catalog
@@ -244,18 +264,32 @@ def _cycle_semantics_report_validation_error(payload: Any) -> str | None:
     return None
 
 
-def _load_cycle_semantics_report(root: Path) -> tuple[Any, dict[str, Any]]:
+def _load_cycle_semantics_report(
+    root: Path, *, log: SemanticLog | None = None,
+) -> tuple[Any, dict[str, Any]]:
     payload, metadata = _load_report(
-        root, "cycle_semantics", "cycle_semantics.json"
+        root, "cycle_semantics", "cycle_semantics.json", log=log
     )
     metadata = dict(metadata)
     metadata["historical_only"] = True
     metadata["report_live_binding_verified"] = False
     if metadata.get("available") is not True:
+        if log is not None and log.wants("cycle_report_validation"):
+            log.emit("cycle_report_validation", outcome="not_evaluated", read_state=metadata.get("state"))
         return payload, metadata
     validation_error = _cycle_semantics_report_validation_error(payload)
     if validation_error is None:
         metadata["state"] = "available"
+        if log is not None and log.wants("cycle_report_validation"):
+            evidence = payload["semantic_evidence"]
+            log.emit(
+                "cycle_report_validation",
+                outcome="valid_structure",
+                report_status=payload["status"],
+                evidence_available=evidence["available"],
+                freshness_at_report_generation=evidence["freshness_at_report_generation"],
+                report_live_binding_verified=False,
+            )
         return payload, metadata
     invalid = {
         "available": False,
@@ -263,13 +297,19 @@ def _load_cycle_semantics_report(root: Path) -> tuple[Any, dict[str, Any]]:
         "reason": validation_error,
     }
     metadata.update(invalid)
+    if log is not None and log.wants("cycle_report_validation"):
+        log.emit("cycle_report_validation", outcome="invalid", validation_error=validation_error)
     return invalid, metadata
 
 
-def _live_state_overlay(root: Path) -> dict[str, Any]:
+def _live_state_overlay(
+    root: Path, *, log: SemanticLog | None = None,
+) -> dict[str, Any]:
     try:
         engine = mcp_runtime.get_or_init_engine(root)
     except Exception as exc:
+        if log is not None and log.wants("live_lookup"):
+            log.emit("live_lookup", outcome="lookup_failed", exception_type=type(exc).__name__)
         semantic_diagnostics = live_cycle_semantic_diagnostics(
             None,
             None,
@@ -286,6 +326,8 @@ def _live_state_overlay(root: Path) -> dict[str, Any]:
 
     state = getattr(engine, "state", None) if engine is not None else None
     if state is None:
+        if log is not None and log.wants("live_lookup"):
+            log.emit("live_lookup", outcome="no_state")
         return {
             "available": False,
             "state": "unavailable",
@@ -296,9 +338,14 @@ def _live_state_overlay(root: Path) -> dict[str, Any]:
             ),
         }
 
+    if log is not None and log.wants("live_lookup"):
+        log.emit("live_lookup", outcome="state_returned")
+
     try:
         diag = diagnostics_summary(root, state)
     except Exception as exc:
+        if log is not None and log.wants("live_derivation_failure"):
+            log.emit("live_derivation_failure", stage="diagnostics_summary", exception_type=type(exc).__name__)
         diag = {
             "available": False,
             "state": "unavailable",
@@ -312,6 +359,8 @@ def _live_state_overlay(root: Path) -> dict[str, Any]:
             engine=engine,
         )
     except Exception as exc:
+        if log is not None and log.wants("live_derivation_failure"):
+            log.emit("live_derivation_failure", stage="state_freshness", exception_type=type(exc).__name__)
         freshness = {
             "canonical_state": (
                 "stale"
@@ -362,6 +411,8 @@ def _live_state_overlay(root: Path) -> dict[str, Any]:
             engine=engine,
         )
     except Exception as exc:
+        if log is not None and log.wants("live_derivation_failure"):
+            log.emit("live_derivation_failure", stage="cycle_semantic_diagnostics", exception_type=type(exc).__name__)
         revision = (
             freshness.get("canonical_revision")
             if isinstance(freshness, dict)
@@ -467,16 +518,17 @@ def get_project_architecture(
     cycle_semantics_view: str = "full",
     cycle_semantics_component: str | None = None,
 ) -> str:
+    log = begin_semantic_log(get_project_architecture.__name__)
     if fields is not None and (
         not isinstance(fields, list)
         or any(not isinstance(field, str) for field in fields)
     ):
-        return _error(
+        return _logged_error(log,
             "invalid_fields",
             expected="array of project report field names or null",
         )
     if not isinstance(allow_large_output, bool):
-        return _error(
+        return _logged_error(log,
             "invalid_allow_large_output",
             expected="boolean",
         )
@@ -486,7 +538,7 @@ def get_project_architecture(
         "diagnostic",
         "full",
     }:
-        return _error(
+        return _logged_error(log,
             "invalid_cycle_semantics_view",
             allowed_views=["overview", "diagnostic", "full"],
         )
@@ -494,7 +546,7 @@ def get_project_architecture(
         not isinstance(cycle_semantics_component, str)
         or not cycle_semantics_component.strip()
     ):
-        return _error(
+        return _logged_error(log,
             "invalid_cycle_semantics_component",
             expected="non-empty canonical module identity or null",
         )
@@ -510,7 +562,7 @@ def get_project_architecture(
         selected_fields = list(dict.fromkeys(fields))
         unknown_fields = sorted(set(selected_fields) - set(allowed_fields))
         if unknown_fields:
-            return _error(
+            return _logged_error(log,
                 "unsupported_fields",
                 unknown_fields=unknown_fields,
                 allowed_fields=allowed_fields,
@@ -520,7 +572,7 @@ def get_project_architecture(
         cycle_semantics_view != "full"
         or cycle_semantics_component is not None
     ):
-        return _error(
+        return _logged_error(log,
             "invalid_selection",
             reason=(
                 "cycle_semantics_view and cycle_semantics_component "
@@ -532,13 +584,23 @@ def get_project_architecture(
         and cycle_semantics_view == "full"
         and cycle_semantics_component is not None
     ):
-        return _error(
+        return _logged_error(log,
             "invalid_selection",
             reason="cycle_semantics_component requires overview or diagnostic view.",
         )
 
+    if log is not None and log.wants("selection"):
+        log.emit(
+            "selection",
+            repository=str(root),
+            selected_fields=selected_fields,
+            allow_large_output=allow_large_output,
+            cycle_semantics_view=cycle_semantics_view,
+            component_requested=cycle_semantics_component is not None,
+        )
+
     try:
-        reports, catalog = _load_report_bundle(root)
+        reports, catalog = _load_report_bundle(root, log=log)
         if "cycle_semantics" in selected_fields:
             semantic_report, selection_error = project_historical_cycle_semantics(
                 reports["cycle_semantics"],
@@ -547,15 +609,53 @@ def get_project_architecture(
             )
             if selection_error is not None:
                 error = selection_error.pop("error")
-                return _error(error, **selection_error)
+                if log is not None and log.wants("cycle_projection"):
+                    log.emit(
+                        "cycle_projection",
+                        outcome="selection_error",
+                        view=cycle_semantics_view,
+                        error=error,
+                        projection_truncated=selection_error.get("projection_truncated"),
+                    )
+                return _logged_error(log, error, **selection_error)
             reports["cycle_semantics"] = semantic_report
-        live_state = _live_state_overlay(root)
+            if log is not None and log.wants("cycle_projection"):
+                log.emit(
+                    "cycle_projection",
+                    outcome="returned",
+                    view=cycle_semantics_view,
+                    component_requested=cycle_semantics_component is not None,
+                )
+        live_state = _live_state_overlay(root, log=log)
+        if log is not None and log.wants("live_overlay"):
+            freshness = live_state.get("state_freshness")
+            semantic_diagnostics = live_state.get("cycle_semantic_diagnostics")
+            stale_modules = live_state.get("parse_stale_modules")
+            log.emit(
+                "live_overlay",
+                available=live_state.get("available"),
+                canonical_state=freshness.get("canonical_state") if isinstance(freshness, dict) else None,
+                canonical_revision=freshness.get("canonical_revision") if isinstance(freshness, dict) else None,
+                provenance=freshness.get("provenance") if isinstance(freshness, dict) else None,
+                workspace_sync=freshness.get("workspace_sync") if isinstance(freshness, dict) else None,
+                module_count=live_state.get("module_count"),
+                resync_required=live_state.get("resync_required"),
+                parse_stale_count=len(stale_modules) if isinstance(stale_modules, dict) else None,
+                cycle_semantic_status=semantic_diagnostics.get("status") if isinstance(semantic_diagnostics, dict) else None,
+            )
         result = _build_payload(
             selected_fields=selected_fields,
             reports=reports,
             catalog=catalog,
             live_state=live_state,
         )
+        if log is not None and log.wants("materialization"):
+            log.emit(
+                "materialization",
+                status=result["status"],
+                report_bundle_state=result["report_bundle_state"],
+                selected_fields=selected_fields,
+            )
         serialized = json.dumps(
             result,
             indent=2,
@@ -580,9 +680,21 @@ def get_project_architecture(
             warning_threshold_bytes=PROJECT_ARCHITECTURE_DIRECT_BYTES,
         )
         if guarded == serialized:
+            if log is not None and log.wants("output_guard"):
+                log.emit("output_guard", outcome="direct", allow_large_output=allow_large_output)
+            if log is not None and log.wants("response"):
+                log.emit("response", status=result["status"])
             return serialized
 
         warning = json.loads(guarded)
+        if log is not None and log.wants("output_guard"):
+            log.emit(
+                "output_guard",
+                outcome="guarded",
+                status=warning.get("status"),
+                estimated_output_bytes=warning.get("estimated_output_bytes"),
+                warning_threshold_bytes=warning.get("warning_threshold_bytes"),
+            )
         retry = {
             "fields": selected_fields,
             "allow_large_output": True,
@@ -603,13 +715,18 @@ def get_project_architecture(
                 "retry": retry,
             }
         )
-        return json.dumps(
+        response = json.dumps(
             warning,
             indent=2,
             ensure_ascii=False,
         )
+        if log is not None and log.wants("response"):
+            log.emit("response", status=warning.get("status"))
+        return response
     except Exception as exc:
-        return _error(
+        if log is not None and log.wants("implementation_failure"):
+            log.emit("implementation_failure", exception_type=type(exc).__name__)
+        return _logged_error(log,
             "project_architecture_failed",
             detail=str(exc),
         )
diff --git a/refaktoryzacja MCP.md b/refaktoryzacja MCP.md
index b7f6694..96e17ee 100644
--- a/refaktoryzacja MCP.md	
+++ b/refaktoryzacja MCP.md	
@@ -696,3 +696,19 @@ R01-I1 ma PASS implementacyjny. `contextor/core/report_identity.py` wiąże rapo
 Celowany projektowy CPython 3.15.2: 117 testów przeszło (2 ostrzeżenia zależności); późniejszy celowany przebieg trzech modułów po uzupełnieniu regresji GUI: 68 testów przeszło (te same 2 ostrzeżenia). Pokryto ścisłą granicę JSON, integralność treści, podstawienie indeksu, repozytoria z identycznymi tekstowymi ID, rzeczywiste usunięcie ID przez GC, selekcję MCP i GUI oraz admission current/snapshot FULL i layer. Pełnego suite ani produkcyjnego FULL nie uruchamiano.
 
 Otwarte ograniczenia: runtime MCP nie został przeładowany ani zweryfikowany; PASS implementacyjny nie jest certyfikacją LIVE. R01-I1 wiąże raport compact z repozytorium i historycznym katalogiem ID, lecz nie izoluje całej przestrzeni plików output ani pozostałych rodzajów raportów. Wspólne current/snapshot i basename lookup pozostają przedmiotem R01-I2 discovery. Klasyfikacje źródłowe w traceability pozostają bez zmian; ta sekcja nie zamyka całego R01.
+
+## R01.5-A-I1-R1 — infrastruktura logowania semantycznego
+
+Status: focused implementation verified, bez instrumentacji get_project_architecture i bez suwaka GUI. W `contextor/core/semantic_logging.py` powstał niezależny rekorder JSONL z ustawieniem T 0–100, domyślnie 0, osobnym plikiem per wywołanie i limitem pierwszych T udanych zapisów na punkt. `paths.py` udostępnia resolver. Obecne entrypointy FULL/probe wyciszają semantyczne logowanie; CLI worker ustawia marker procesu potomnego. Nie zmieniono trace ani kontraktu odpowiedzi MCP.
+
+Dowód przedimplementacyjny na lokalnym CPythonie: wyjątek handlera nie propaguje się przez chronioną emisję ostrzeżenia; short write i wyjątek po zapisaniu prefiksu przywracają poprzedni kompletny wiersz; awaria rollbacku kieruje do .partial, jeśli rename działa. Celowane testy: 34 passed. Szczegóły i pełne diffy: walkthrough.md etapu R01.5-A-I1-R1.
+
+Otwarte: instrumentacja punktów get_project_architecture, GUI, restart/adopcja runtime, LIVE i koszt ON/OFF. Nie ma gwarancji kompletności logu po awarii procesu, dysku lub jednoczesnej awarii rollbacku i kwarantanny. 01.09/G14 oraz cały R01 pozostają otwarte; logowanie semantyczne nie zastępuje profilera.
+
+## R01.5-A-I2 — instrumentacja get_project_architecture
+
+Status: lokalnie zaimplementowano logowanie decyzji dla MCP-01 przez recorder tworzony na początku bezpośredniego wywołania. Prywatne helpery otrzymują go jawnie. Punkty obejmują selekcję, odczyt raportów, walidację historycznego cycle_semantics, projekcję, LIVE lookup/derivation/overlay, materializację, guard, błędy i przygotowanie odpowiedzi. Nie loguje się pełnych raportów ani surowych komunikatów wyjątków. Publiczna sygnatura i odpowiedzi pozostają bez zmian według testów celowanych.
+
+W pierwszym przebiegu 158 testów przeszło, jeden zawiódł przez błędne miejsce wstawienia nowego bloku testów: pierwotna asercja `snapshot.graph_sha256` znalazła się w nowym teście. Przywrócono ją do istniejącego testu bez zmiany treści; oba dotknięte testy przeszły potem. Pełny zestaw nie był powtarzany. `git diff --check` dla plików I2 przeszedł. Pełny diff I2 i wynik są w walkthrough.md etapu R01.5-A-I2.
+
+Otwarte: suwak GUI, restart/adopcja runtime, LIVE i koszt loggera. Instrumentacja nie rozwiązuje pozostałych punktów MCP-01 ani 01.09/G14 i nie zamyka R01. Brak rekordu może wynikać z limitu T lub awarii loggera; nawet rekord response nie potwierdza dostarczenia odpowiedzi klientowi.
diff --git a/tests/conftest.py b/tests/conftest.py
index c4a3673..9679a31 100644
--- a/tests/conftest.py
+++ b/tests/conftest.py
@@ -14,6 +14,13 @@ from tests.registry_process_isolation import isolated_registry_root
 sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
 
 
+@pytest.fixture(autouse=True)
+def suppress_semantic_logging_in_tests(monkeypatch):
+    from contextor.core.semantic_logging import SEMANTIC_LOG_SUPPRESSION_ENV
+
+    monkeypatch.setenv(SEMANTIC_LOG_SUPPRESSION_ENV, "1")
+
+
 def pytest_configure(config):
     config.addinivalue_line(
         "markers", "protected_storage: exercise real protected Windows storage resolvers"
diff --git a/tests/mcp/tools/test_get_project_architecture_full_reports.py b/tests/mcp/tools/test_get_project_architecture_full_reports.py
index 02c63ff..8e02727 100644
--- a/tests/mcp/tools/test_get_project_architecture_full_reports.py
+++ b/tests/mcp/tools/test_get_project_architecture_full_reports.py
@@ -162,6 +162,29 @@ def _read_architecture(tmp_path, **kwargs):
     return json.loads(asyncio.run(mcp_server.get_project_architecture.fn(repo_path=str(tmp_path), **kwargs)))
 
 
+@pytest.fixture
+def semantic_capture(isolated_dirs, monkeypatch, suppress_semantic_logging_in_tests):
+    from contextor.core import semantic_logging as sl
+    monkeypatch.delenv(sl.SEMANTIC_LOG_SUPPRESSION_ENV, raising=False)
+    return sl
+
+
+def _semantic_records():
+    from contextor.core.paths import semantic_logs_dir
+    path, = semantic_logs_dir().glob("*.jsonl")
+    raw = path.read_bytes()
+    assert raw.endswith(b"\n")
+    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
+    assert [row["sequence"] for row in rows] == list(range(1, len(rows) + 1))
+    assert len({row["invocation_id"] for row in rows}) == 1
+    assert {row["tool"] for row in rows} == {"get_project_architecture"}
+    return rows
+
+
+def _point_facts(rows, point):
+    return [row["facts"] for row in rows if row["point"] == point]
+
+
 def test_get_project_architecture_returns_lossless_global_report_bundle_under_50k(
     tmp_path,
     monkeypatch,
@@ -939,6 +962,165 @@ def test_d4c_graph_drift_marks_semantics_stale():
     assert snapshot.graph_sha256 == fingerprint_hard_edges({"pkg.a": {"pkg.b"}, "pkg.b": {"pkg.a"}})
 
 
+def test_semantic_logging_preserves_response_and_records_decisions(tmp_path, monkeypatch, semantic_capture):
+    from contextor.core.paths import semantic_logs_dir
+    _install_runtime(tmp_path, monkeypatch, {**_small_bundle(), "cycle_semantics": _historical_report()})
+    call = architecture_tool.get_project_architecture
+    options = dict(fields=["summary", "cycle_semantics"], cycle_semantics_view="overview")
+    semantic_capture.save_sample_limit(0)
+    baseline = call(str(tmp_path), **options)
+    assert not semantic_logs_dir().exists()
+    semantic_capture.save_sample_limit(100)
+    assert call(str(tmp_path), **options) == baseline
+    rows = _semantic_records()
+    output = json.loads(baseline)
+    assert _point_facts(rows, "selection")[0]["selected_fields"] == output["selected_fields"]
+    reads = _point_facts(rows, "report_read")
+    assert [r["field"] for r in reads] == list(output["report_catalog"])
+    assert all(r["outcome"] == "read" for r in reads)
+    assert all(r["serialized_bytes"] == output["report_catalog"][r["field"]]["serialized_bytes"] for r in reads)
+    validation, = _point_facts(rows, "cycle_report_validation")
+    assert validation["outcome"] == "valid_structure"
+    assert validation["report_status"] == output["reports"]["cycle_semantics"]["status"]
+    assert validation["report_live_binding_verified"] is False
+    assert _point_facts(rows, "cycle_projection") == [{"outcome": "returned", "view": "overview", "component_requested": False}]
+    assert _point_facts(rows, "live_lookup") == [{"outcome": "state_returned"}]
+    assert _point_facts(rows, "live_overlay")[0]["canonical_revision"] == 77
+    assert _point_facts(rows, "materialization")[0]["status"] == output["status"]
+    assert _point_facts(rows, "output_guard")[0]["outcome"] == "direct"
+    assert _point_facts(rows, "response") == [{"status": output["status"]}]
+
+
+def test_semantic_logging_limit_applies_per_point_through_registered_tool(tmp_path, monkeypatch, semantic_capture):
+    _install_runtime(tmp_path, monkeypatch, _small_bundle())
+    semantic_capture.save_sample_limit(2)
+    result = _read_architecture(tmp_path, fields=[])
+    rows = _semantic_records()
+    assert result["status"] == "ok"
+    assert [r["field"] for r in _point_facts(rows, "report_read")] == list(_REPORT_SUFFIXES)[:2]
+    assert _point_facts(rows, "cycle_report_validation") == [{"outcome": "not_evaluated", "read_state": "unavailable"}]
+    assert _point_facts(rows, "response") == [{"status": "ok"}]
+
+
+@pytest.mark.parametrize("options,code", [
+    ({"fields": "summary"}, "invalid_fields"),
+    ({"allow_large_output": 1}, "invalid_allow_large_output"),
+    ({"cycle_semantics_view": "wrong"}, "invalid_cycle_semantics_view"),
+    ({"cycle_semantics_component": ""}, "invalid_cycle_semantics_component"),
+    ({"fields": ["not_supported"]}, "unsupported_fields"),
+    ({"fields": [], "cycle_semantics_view": "overview"}, "invalid_selection"),
+    ({"fields": ["cycle_semantics"], "cycle_semantics_component": "pkg.a"}, "invalid_selection"),
+])
+def test_semantic_logging_validation_error_does_not_acquire_reports(tmp_path, monkeypatch, semantic_capture, options, code):
+    def forbidden(*args, **kwargs):
+        pytest.fail("invalid request must not acquire reports")
+    monkeypatch.setattr(architecture_tool.report_helpers, "get_canonical_report", forbidden)
+    semantic_capture.save_sample_limit(0)
+    baseline = architecture_tool.get_project_architecture(str(tmp_path), **options)
+    semantic_capture.save_sample_limit(1)
+    assert architecture_tool.get_project_architecture(str(tmp_path), **options) == baseline
+    rows = _semantic_records()
+    assert json.loads(baseline)["error"] == code
+    assert [r["point"] for r in rows] == ["response"]
+    assert _point_facts(rows, "response") == [{"status": "error", "error": code}]
+
+
+def test_semantic_logging_report_failures_and_live_unavailability(tmp_path, monkeypatch, semantic_capture):
+    _install_runtime(tmp_path, monkeypatch, {**_small_bundle(), "cycle_semantics": {"invalid": True}})
+    (tmp_path / "structure.json").write_text("{", encoding="utf-8")
+    original_lookup = architecture_tool.report_helpers.get_canonical_report
+    def lookup(root, filename):
+        if filename == "summary.json":
+            raise OSError("private lookup detail")
+        if filename == "name_collisions.json":
+            return None
+        return original_lookup(root, filename)
+    monkeypatch.setattr(architecture_tool.report_helpers, "get_canonical_report", lookup)
+    def fail_live(root):
+        raise OSError("private live detail")
+    monkeypatch.setattr(architecture_tool.mcp_runtime, "get_or_init_engine", fail_live)
+    call = architecture_tool.get_project_architecture
+    semantic_capture.save_sample_limit(0)
+    baseline = call(str(tmp_path))
+    semantic_capture.save_sample_limit(100)
+    assert call(str(tmp_path)) == baseline
+    rows = _semantic_records()
+    reads = {r["field"]: r for r in _point_facts(rows, "report_read")}
+    assert reads["summary"]["outcome"] == "lookup_failed"
+    assert reads["structure"]["outcome"] == "read_or_decode_failed"
+    assert reads["name_collisions"]["outcome"] == "not_found"
+    assert _point_facts(rows, "cycle_report_validation")[0]["outcome"] == "invalid"
+    assert _point_facts(rows, "live_lookup") == [{"outcome": "lookup_failed", "exception_type": "OSError"}]
+    assert _point_facts(rows, "live_overlay")[0]["canonical_revision"] is None
+    assert _point_facts(rows, "response") == [{"status": "partial"}]
+    assert "private lookup detail" not in json.dumps(rows)
+    assert "private live detail" not in json.dumps(rows)
+
+
+def test_semantic_logging_projection_error_stops_before_live(tmp_path, monkeypatch, semantic_capture):
+    _install_runtime(tmp_path, monkeypatch, {**_small_bundle(), "cycle_semantics": _historical_report()})
+    def forbidden(*args, **kwargs):
+        pytest.fail("projection error must stop before LIVE")
+    monkeypatch.setattr(architecture_tool.mcp_runtime, "get_or_init_engine", forbidden)
+    options = dict(fields=["cycle_semantics"], cycle_semantics_view="overview", cycle_semantics_component="not.present")
+    semantic_capture.save_sample_limit(0)
+    baseline = architecture_tool.get_project_architecture(str(tmp_path), **options)
+    semantic_capture.save_sample_limit(100)
+    assert architecture_tool.get_project_architecture(str(tmp_path), **options) == baseline
+    rows = _semantic_records()
+    assert json.loads(baseline)["error"] == "component_not_in_projection"
+    assert _point_facts(rows, "cycle_projection")[0]["outcome"] == "selection_error"
+    assert not _point_facts(rows, "live_lookup")
+    assert _point_facts(rows, "response") == [{"status": "error", "error": "component_not_in_projection"}]
+
+
+def test_semantic_logging_guard_is_not_semantic_failure(tmp_path, monkeypatch, semantic_capture):
+    reports = _small_bundle()
+    reports["graph_analytics"] = {"payload": "x" * 60000}
+    _install_runtime(tmp_path, monkeypatch, reports)
+    semantic_capture.save_sample_limit(0)
+    baseline = architecture_tool.get_project_architecture(str(tmp_path))
+    semantic_capture.save_sample_limit(100)
+    assert architecture_tool.get_project_architecture(str(tmp_path)) == baseline
+    rows = _semantic_records()
+    assert _point_facts(rows, "materialization")[0]["status"] == "ok"
+    guard, = _point_facts(rows, "output_guard")
+    assert guard["outcome"] == "guarded"
+    assert guard["estimated_output_bytes"] == json.loads(baseline)["estimated_output_bytes"]
+    assert _point_facts(rows, "response") == [{"status": "confirmation_required"}]
+
+
+def test_semantic_logging_storage_failure_and_profile_do_not_change_output(tmp_path, monkeypatch, semantic_capture):
+    from contextor.core.paths import semantic_logs_dir
+    _install_runtime(tmp_path, monkeypatch, _small_bundle())
+    call = architecture_tool.get_project_architecture
+    semantic_capture.save_sample_limit(0)
+    baseline = call(str(tmp_path))
+    semantic_capture.save_sample_limit(100)
+    with semantic_capture.suppress_semantic_logging():
+        assert call(str(tmp_path)) == baseline
+    assert not semantic_logs_dir().exists()
+    def fail_storage():
+        raise OSError("private log error")
+    monkeypatch.setattr(semantic_capture, "semantic_logs_dir", fail_storage)
+    assert call(str(tmp_path)) == baseline
+    assert not semantic_logs_dir().exists()
+
+
+def test_semantic_logging_implementation_failure_preserves_existing_error(tmp_path, monkeypatch, semantic_capture):
+    def fail(*args, **kwargs):
+        raise RuntimeError("private implementation detail")
+    monkeypatch.setattr(architecture_tool, "_load_report_bundle", fail)
+    semantic_capture.save_sample_limit(0)
+    baseline = architecture_tool.get_project_architecture(str(tmp_path))
+    semantic_capture.save_sample_limit(1)
+    assert architecture_tool.get_project_architecture(str(tmp_path)) == baseline
+    rows = _semantic_records()
+    assert _point_facts(rows, "implementation_failure") == [{"exception_type": "RuntimeError"}]
+    assert _point_facts(rows, "response") == [{"status": "error", "error": "project_architecture_failed"}]
+    assert "private implementation detail" not in json.dumps(rows)
+
+
 def test_d4c_semantic_stale_independent_of_cycles():
     state = _semantic_state(marker="stale")
     assert query_helpers._cycle_semantics_family_freshness(state, generation_coherent=True) == "stale"
diff --git a/contextor/core/semantic_logging.py b/contextor/core/semantic_logging.py
new file mode 100644
--- /dev/null
+++ b/contextor/core/semantic_logging.py
@@ -0,0 +1,162 @@
+"""Opt-in per-invocation semantic evidence, separate from runtime tracing."""
+
+import json
+import logging
+import os
+import tempfile
+import uuid
+from contextlib import contextmanager
+from contextvars import ContextVar
+from datetime import datetime, timezone
+from pathlib import Path
+
+from contextor.core.paths import semantic_logging_settings_path, semantic_logs_dir
+
+
+MAX_SAMPLE_LIMIT = 100
+SEMANTIC_LOG_SUPPRESSION_ENV = "CONTEXTOR_SEMANTIC_LOG_SUPPRESSED"
+_suppressed = ContextVar("semantic_logging_suppressed", default=False)
+_logger = logging.getLogger(__name__)
+
+
+def load_sample_limit() -> int:
+    try:
+        value = json.loads(semantic_logging_settings_path().read_text(encoding="utf-8"))
+    except (OSError, ValueError, RecursionError):
+        return 0
+    return value if type(value) is int and 0 <= value <= MAX_SAMPLE_LIMIT else 0
+
+
+def save_sample_limit(value: int) -> None:
+    if type(value) is not int or not 0 <= value <= MAX_SAMPLE_LIMIT:
+        raise ValueError(f"Semantic sample limit must be an integer from 0 to {MAX_SAMPLE_LIMIT}.")
+    target = semantic_logging_settings_path()
+    target.parent.mkdir(parents=True, exist_ok=True)
+    temporary = None
+    try:
+        with tempfile.NamedTemporaryFile(
+            mode="w", encoding="utf-8", dir=target.parent,
+            prefix=target.name + ".", suffix=".tmp", delete=False,
+        ) as handle:
+            temporary = Path(handle.name)
+            json.dump(value, handle)
+        os.replace(temporary, target)
+        temporary = None
+    finally:
+        if temporary is not None:
+            try:
+                temporary.unlink(missing_ok=True)
+            except OSError:
+                pass
+
+
+@contextmanager
+def suppress_semantic_logging():
+    token = _suppressed.set(True)
+    try:
+        yield
+    finally:
+        _suppressed.reset(token)
+
+
+def _warn_stopped(exc: Exception) -> None:
+    try:
+        _logger.warning("Semantic logging stopped for this invocation (%s).", type(exc).__name__)
+    except Exception:
+        # A logging handler may itself fail. Never propagate that failure.
+        pass
+
+
+def begin_semantic_log(tool: str) -> "SemanticLog | None":
+    try:
+        if _suppressed.get() or os.environ.get(SEMANTIC_LOG_SUPPRESSION_ENV) == "1":
+            return None
+        limit = load_sample_limit()
+        if limit == 0:
+            return None
+        return SemanticLog(tool, limit)
+    except Exception as exc:
+        _warn_stopped(exc)
+        return None
+
+
+def _quarantine(path: Path) -> None:
+    try:
+        path.rename(path.with_suffix(".partial"))
+    except Exception:
+        # Storage may be unavailable even for quarantine. Readers must validate.
+        pass
+
+
+def _recover_failed_write(path: Path, *, created: bool, offset: int | None) -> None:
+    try:
+        if created:
+            path.unlink(missing_ok=True)
+        elif offset is not None:
+            with path.open("r+b", buffering=0) as handle:
+                handle.truncate(offset)
+    except Exception:
+        _quarantine(path)
+
+
+def _write_record(handle, line: bytes) -> None:
+    if handle.write(line) != len(line):
+        raise OSError("Incomplete semantic log record write.")
+
+
+class SemanticLog:
+    """One synchronous invocation's recorder; never shared across invocations."""
+
+    def __init__(self, tool: str, limit: int):
+        if not tool.isidentifier():
+            raise ValueError("Invalid semantic log tool identifier.")
+        self._tool = tool
+        self._limit = limit
+        self._invocation_id = uuid.uuid4().hex
+        self._counts: dict[str, int] = {}
+        self._sequence = 0
+        self._path: Path | None = None
+        self._failed = False
+
+    def wants(self, point: str) -> bool:
+        return not self._failed and self._counts.get(point, 0) < self._limit
+
+    def emit(self, point: str, **facts: object) -> None:
+        if not self.wants(point):
+            return
+        path = self._path
+        created = False
+        offset = None
+        try:
+            now = datetime.now(timezone.utc)
+            record = {
+                "schema_version": 1,
+                "tool": self._tool,
+                "invocation_id": self._invocation_id,
+                "sequence": self._sequence + 1,
+                "timestamp": now.isoformat(),
+                "point": point,
+                "facts": facts,
+            }
+            line = (json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
+            if path is None:
+                directory = semantic_logs_dir()
+                directory.mkdir(parents=True, exist_ok=True)
+                stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
+                path = directory / f"{self._tool}_{stamp}_{self._invocation_id}.jsonl"
+                with path.open("xb", buffering=0) as handle:
+                    created = True
+                    _write_record(handle, line)
+            else:
+                with path.open("r+b", buffering=0) as handle:
+                    offset = handle.seek(0, os.SEEK_END)
+                    _write_record(handle, line)
+            self._path = path
+            self._sequence += 1
+            self._counts[point] = self._counts.get(point, 0) + 1
+        except Exception as exc:
+            self._failed = True
+            if path is not None:
+                _recover_failed_write(path, created=created, offset=offset)
+            _warn_stopped(exc)
+
diff --git a/tests/test_semantic_logging.py b/tests/test_semantic_logging.py
new file mode 100644
--- /dev/null
+++ b/tests/test_semantic_logging.py
@@ -0,0 +1,292 @@
+import json
+import logging
+from concurrent.futures import ThreadPoolExecutor
+from contextlib import contextmanager
+from pathlib import Path
+
+import pytest
+
+from contextor.core import semantic_logging as sl
+from contextor.core.paths import semantic_logging_settings_path, semantic_logs_dir
+
+
+@pytest.fixture(autouse=True)
+def isolated_semantic_settings(isolated_dirs, monkeypatch, suppress_semantic_logging_in_tests):
+    monkeypatch.delenv(sl.SEMANTIC_LOG_SUPPRESSION_ENV, raising=False)
+
+
+def records():
+    return [
+        [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
+        for path in sorted(semantic_logs_dir().glob("*.jsonl"))
+    ]
+
+
+def test_default_and_zero_do_not_allocate_recorder_or_resolve_logs(monkeypatch):
+    def forbidden(*args, **kwargs):
+        pytest.fail("disabled logger must not allocate or resolve log storage")
+    monkeypatch.setattr(sl, "SemanticLog", forbidden)
+    monkeypatch.setattr(sl, "semantic_logs_dir", forbidden)
+    assert sl.load_sample_limit() == 0
+    assert sl.begin_semantic_log("tool") is None
+    assert not semantic_logging_settings_path().exists()
+    sl.save_sample_limit(0)
+    assert sl.begin_semantic_log("tool") is None
+    assert not semantic_logs_dir().exists()
+
+
+@pytest.mark.parametrize("value", [-1, 101, True, 1.0, "1", None, {}])
+def test_invalid_setting_fails_closed(value):
+    with pytest.raises(ValueError):
+        sl.save_sample_limit(value)
+    path = semantic_logging_settings_path()
+    path.parent.mkdir(parents=True, exist_ok=True)
+    path.write_text(json.dumps(value), encoding="utf-8")
+    assert sl.begin_semantic_log("tool") is None
+
+
+def test_lazy_per_point_limits_and_next_invocation_setting():
+    sl.save_sample_limit(2)
+    first = sl.begin_semantic_log("tool")
+    assert first is not None
+    assert not semantic_logs_dir().exists()
+    sl.save_sample_limit(1)
+    second = sl.begin_semantic_log("tool")
+    assert second is not None
+    for n in range(4):
+        first.emit("read", n=n)
+        first.emit("decision", n=n)
+        second.emit("read", n=n)
+    assert not first.wants("read")
+    assert first.wants("new_point")
+    assert not second.wants("read")
+    by_size = sorted(records(), key=len)
+    assert [len(group) for group in by_size] == [1, 4]
+    assert [row["sequence"] for row in by_size[1]] == [1, 2, 3, 4]
+    assert [row["facts"]["n"] for row in by_size[1]] == [0, 0, 1, 1]
+    assert len({row["invocation_id"] for group in by_size for row in group}) == 2
+    for group in by_size:
+        assert len({row["invocation_id"] for row in group}) == 1
+        assert all(row["tool"] == "tool" and row["schema_version"] == 1 for row in group)
+    sl.save_sample_limit(0)
+    assert sl.begin_semantic_log("tool") is None
+
+
+def test_concurrent_invocations_have_separate_files():
+    sl.save_sample_limit(1)
+    def run(index):
+        log = sl.begin_semantic_log("tool")
+        log.emit("point", index=index)
+        log.emit("point", index=-1)
+    with ThreadPoolExecutor(max_workers=4) as executor:
+        list(executor.map(run, range(16)))
+    groups = records()
+    assert len(groups) == 16
+    assert all(len(group) == 1 for group in groups)
+    assert {group[0]["facts"]["index"] for group in groups} == set(range(16))
+    assert len({group[0]["invocation_id"] for group in groups}) == 16
+
+
+def test_atomic_replace_failure_preserves_previous_value(monkeypatch):
+    sl.save_sample_limit(3)
+    def fail(*args):
+        raise OSError("replace failed")
+    monkeypatch.setattr(sl.os, "replace", fail)
+    with pytest.raises(OSError):
+        sl.save_sample_limit(5)
+    assert sl.load_sample_limit() == 3
+    assert list(semantic_logging_settings_path().parent.glob("semantic_logging.json.*.tmp")) == []
+
+
+def test_logger_io_failure_does_not_escape(monkeypatch, caplog):
+    sl.save_sample_limit(1)
+    log = sl.begin_semantic_log("tool")
+    def fail():
+        raise OSError("sensitive detail")
+    monkeypatch.setattr(sl, "semantic_logs_dir", fail)
+    log.emit("point", text="sensitive fact")
+    assert not log.wants("point")
+    assert not semantic_logs_dir().exists()
+    assert "Semantic logging stopped" in caplog.text
+    assert "sensitive detail" not in caplog.text
+    assert "sensitive fact" not in caplog.text
+
+
+def test_logger_warning_handler_failure_does_not_escape(monkeypatch):
+    sl.save_sample_limit(1)
+    log = sl.begin_semantic_log("tool")
+    class BrokenHandler(logging.Handler):
+        def emit(self, record):
+            raise OSError("handler failed")
+    handler = BrokenHandler()
+    sl._logger.addHandler(handler)
+    previous_level = sl._logger.level
+    sl._logger.setLevel(logging.WARNING)
+    def fail():
+        raise OSError("storage failed")
+    monkeypatch.setattr(sl, "semantic_logs_dir", fail)
+    try:
+        # Positive witness: the handler really does propagate an exception.
+        with pytest.raises(OSError, match="handler failed"):
+            sl._logger.warning("probe")
+        log.emit("point", value=1)
+        assert not log.wants("point")
+        # Failure during setup also cannot escape, including its warning.
+        monkeypatch.setattr(sl, "load_sample_limit", fail)
+        assert sl.begin_semantic_log("tool") is None
+    finally:
+        sl._logger.removeHandler(handler)
+        sl._logger.setLevel(previous_level)
+        handler.close()
+
+
+@pytest.mark.parametrize("short_write", [False, True])
+@pytest.mark.parametrize("first_record", [False, True])
+def test_failed_write_restores_last_complete_record(monkeypatch, short_write, first_record):
+    sl.save_sample_limit(2)
+    log = sl.begin_semantic_log("tool")
+    before = None
+    path = None
+    if not first_record:
+        log.emit("point", n=1)
+        path, = semantic_logs_dir().glob("*.jsonl")
+        before = path.read_bytes()
+    real_open = Path.open
+    injected = False
+
+    @contextmanager
+    def broken_open(self, mode="r", *args, **kwargs):
+        nonlocal injected
+        with real_open(self, mode, *args, **kwargs) as handle:
+            if not injected and self.suffix == ".jsonl" and mode == ("xb" if first_record else "r+b"):
+                injected = True
+                class PartialWriter:
+                    def seek(self, *args):
+                        return handle.seek(*args)
+                    def write(self, data):
+                        count = handle.write(data[:7])
+                        assert count == 7
+                        if short_write:
+                            return count
+                        raise OSError("injected after writing bytes")
+                yield PartialWriter()
+            else:
+                yield handle
+
+    monkeypatch.setattr(Path, "open", broken_open)
+    log.emit("point", n=2)
+    assert injected
+    assert not log.wants("point")
+    assert not log.wants("another_point")
+    if first_record:
+        assert list(semantic_logs_dir().iterdir()) == []
+    else:
+        assert path.read_bytes() == before
+        assert records()[0][0]["facts"] == {"n": 1}
+        assert len(records()[0]) == 1
+    assert log._sequence == (0 if first_record else 1)
+
+
+@pytest.mark.parametrize("rename_fails", [False, True])
+def test_rollback_failure_quarantines_when_possible(monkeypatch, rename_fails):
+    sl.save_sample_limit(2)
+    log = sl.begin_semantic_log("tool")
+    log.emit("point", n=1)
+    path, = semantic_logs_dir().glob("*.jsonl")
+    before = path.read_bytes()
+    real_open = Path.open
+    calls = 0
+
+    @contextmanager
+    def broken_open(self, mode="r", *args, **kwargs):
+        nonlocal calls
+        if self == path and mode == "r+b":
+            calls += 1
+            if calls == 2:
+                raise OSError("rollback unavailable")
+            with real_open(self, mode, *args, **kwargs) as handle:
+                class PartialWriter:
+                    def seek(self, *args):
+                        return handle.seek(*args)
+                    def write(self, data):
+                        assert handle.write(data[:7]) == 7
+                        raise OSError("write failed")
+                yield PartialWriter()
+        else:
+            with real_open(self, mode, *args, **kwargs) as handle:
+                yield handle
+
+    monkeypatch.setattr(Path, "open", broken_open)
+    if rename_fails:
+        def fail_rename(*args, **kwargs):
+            raise OSError("rename unavailable")
+        monkeypatch.setattr(Path, "rename", fail_rename)
+    log.emit("point", n=2)
+    assert calls == 2
+    assert not log.wants("point")
+    if rename_fails:
+        # Explicit limitation: no possible guarantee when recovery I/O also fails.
+        assert path.read_bytes().startswith(before)
+        assert not path.read_bytes().endswith(b"\n")
+    else:
+        assert not path.exists()
+        assert path.with_suffix(".partial").read_bytes().startswith(before)
+        assert records() == []
+
+
+def test_serialization_failure_does_not_damage_existing_log():
+    sl.save_sample_limit(2)
+    log = sl.begin_semantic_log("tool")
+    log.emit("point", n=1)
+    path, = semantic_logs_dir().glob("*.jsonl")
+    before = path.read_bytes()
+    log.emit("point", n=float("nan"))
+    assert not log.wants("point")
+    assert path.read_bytes() == before
+
+
+def test_suppression_precedes_configuration_access_and_restores(monkeypatch):
+    sl.save_sample_limit(1)
+    def forbidden():
+        pytest.fail("profiling must not read semantic logging settings")
+    with monkeypatch.context() as patch:
+        patch.setattr(sl, "load_sample_limit", forbidden)
+        with pytest.raises(RuntimeError):
+            with sl.suppress_semantic_logging():
+                assert sl.begin_semantic_log("tool") is None
+                with sl.suppress_semantic_logging():
+                    assert sl.begin_semantic_log("tool") is None
+                raise RuntimeError("profile failed")
+        patch.setenv(sl.SEMANTIC_LOG_SUPPRESSION_ENV, "1")
+        assert sl.begin_semantic_log("tool") is None
+    assert sl.begin_semantic_log("tool") is not None
+    assert not semantic_logs_dir().exists()
+
+
+def test_full_profile_suppresses_semantic_logging(tmp_path, monkeypatch):
+    from contextor.core.analysis import profile_runner
+    sl.save_sample_limit(1)
+    def fake_run(*args, **kwargs):
+        assert sl.begin_semantic_log("tool") is None
+    monkeypatch.setattr(profile_runner, "run_full_analysis_exclusive", fake_run)
+    monkeypatch.setattr(profile_runner, "build_analysis_profile", lambda *a, **k: {})
+    profile_runner.run_analysis_profile(tmp_path)
+    assert sl.begin_semantic_log("tool") is not None
+
+
+def test_probe_suppresses_warmup_and_samples(tmp_path, monkeypatch):
+    from contextor.core.profiling import runner
+    from types import SimpleNamespace
+    sl.save_sample_limit(1)
+    calls = []
+    def run_scope(*args):
+        assert sl.begin_semantic_log("tool") is None
+        calls.append(True)
+        return {"status": "ok"}
+    monkeypatch.setattr(runner, "validate_probe_request", lambda *a: ("ping",))
+    monkeypatch.setattr(runner, "get_scope", lambda *a: SimpleNamespace(run_scope=run_scope))
+    result = runner.run_probe(tmp_path, "live.ping", ["ping"], 2, 1, "summary")
+    assert result["status"] == "ok"
+    assert len(calls) == 3
+    assert sl.begin_semantic_log("tool") is not None
+
```

## NEXT_STEP

GPT Web: oceń I2 na podstawie kodu i testów; wskaż poprawkę, jeśli dowody są niewystarczające, albo zleć następny etap GUI. Nie deklaruj FINAL PASS przed runtime adoption i weryfikacją pozostałych wymagań narzędzia.

TEN TU OSTATNI WPIS ZAWSZE I BEZ WYJĄTKU MUSI BYĆ OBECNY U DOŁU NINIEJSZEGO WALKTHROUGH BO TO METAINSTRUKCJA DLA AGENTA GPT WEBOWEGO (NIE DLA AGENTA CODEX):

PROCEDUJ:
1. Albo discovery codexem (contextor / grep).
2. Albo czytaj kod na github.
3. Albo DOSŁOWNE (!!!) implementacje - a nie ogólniki pod pozorem implementacji.
4. Albo finalne PASS jeśli zagadnienie jest zakończone.
5. NIE HARDKODUJ !!!
6. Decyzje strategiczne konsultuj z userem.
   Do czasu implementacji narzędzia BEEP używaj
   statusu HUMAN_REQUIRED w instrukcje_contextor.txt.
