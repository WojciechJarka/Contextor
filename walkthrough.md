# R01-I2-I1B-R1 — FULL and layer report writer migration

## FULL_WRITER_MIGRATION

CODE_PATH_PROVED: `write_global_reports` przyjmuje `repo_path` i `run_id`, wyznacza repozytoryjne `current` oraz `snapshots/<run_id>` przez I1A, adaptuje je na granicy I/O i zapisuje pełny zestaw raportów. `_automatic_report_diff` czyta poprzednie `current/summary.json` z tego samego namespace. Caller `execute_global_pipeline` przekazuje `root_path` i jeden nowy run ID. Stare argumenty `repo_name` oraz `datestamp` nie są akceptowane przez writer.

## LAYER_WRITER_MIGRATION

CODE_PATH_PROVED: `write_layer_reports` przyjmuje `repo_path`, pełny `layer_path`, `run_id` i `automatic`; zapisuje current oraz snapshot w odrębnych scope `layer`/`automatic_layer`. Facade zwraca logiczny pattern current bez prefiksu extended-length. Parametr `datestamp` pipeline pozostaje dla pozostałych zastosowań.

## AUTOMATIC_LAYER_BINDING

CONTRACT_PROVED: automatyczna high-risk layer jest cięta i wiązana z historycznym katalogiem ID w transakcji registry, jeśli `summary.computation_mode == full`; zapis odbywa się poza nią. Rzeczywisty test FULL potwierdził v4 admission zarówno current, jak i snapshot automatycznej warstwy oraz brak manual-layer current.

## REPOSITORY_DIFF_ISOLATION

CONTRACT_PROVED: dwa repozytoria z tym samym basename dostały oddzielne current i snapshot. Test kolejnych zapisów potwierdził, że baseline `report_diff` pochodzi z właściwego repozytorium i zachowuje różne delty.

## SCOPE_WRITE_ISOLATION

CONTRACT_PROVED: dwie warstwy o basename `core` zapisują osobne scope; manual i automatic dla tej samej warstwy też są rozdzielone. Testy zachowują payload i nazwy plików. Kontrola call sites wykazała tylko produkcyjne wywołania w pipeline i facade; oba używają nowego kontraktu.

## SNAPSHOT_IDENTITY

CONTRACT_PROVED: jeden run ID FULL jest współdzielony z zapisanymi automatic-layer snapshots. Powtórny zapis layer tworzy osobny snapshot, a current przyjmuje najnowszy payload. `new_report_run_id` pozostaje właścicielem generowania identyfikatora.

## WINDOWS_EXTENDED_PATH_CONTRACT

DIRECT_EVIDENCE: `report_io_path` jest idempotentnym adapterem ścieżki I/O. Na Windows dodaje `\\?\` dla lokalnej ścieżki lub `\\?\UNC\` dla UNC po normalizacji; istniejący prefiks extended/device zachowuje. Na innych systemach oddaje zwykły `Path`. Writerzy adaptują katalogi przed wszystkimi operacjami zapisu i odczytem baseline; `read_bound_report` adaptuje ścieżkę przed `read_bytes`. Rozwiązywanie tożsamości raportu, `atomic_write`, security storage i LIVE pozostają bez zmian. Testy składni Windows przeszły, wariant non-Windows został pominięty zgodnie z platformą.

## LONG_PATH_ATOMIC_WRITE_WITNESS

CONTRACT_PROVED: logiczna ścieżka testowego `summary.json` miała 423 znaki. `atomic_write` zapisał, nadpisał i odczytał bajty na rzeczywistym filesystem; plik `.tmp` nie pozostał. Test używa pełnego adaptera i sprząta przez zaadaptowaną ścieżkę.

## LONG_PATH_BOUND_REPORT_WITNESS

CONTRACT_PROVED: logiczne ścieżki `current.json` i `snapshot.json` miały odpowiednio 429 i 430 znaków. Rzeczywiste `save_compact_artifact_report` i `save_json` zapisały związany raport v4; `read_bound_report` odczytał oba przez adapter, wykonał admission i zwrócił ten sam raport oraz katalog historyczny.

## RESTORED_LAYER_WRITER_CONTRACT_TEST

CONTRACT_PROVED: istniejący test AST `test_layer_report_writers_receive_scope_and_run_identity` zachowano i zmieniono na wymagania `run_id`, `repo_path`, pełnego `layer_path` oraz `automatic=True`. Asercje dotyczące koordynacji `acquire_full_analysis`, `_analyze_layer_uncoordinated` i `release_full_analysis` pozostały.

## TEST_RESULTS

Projektowy CPython 3.15.2: `.venv/Scripts/python.exe -m pytest tests/test_io_manager.py tests/test_pipeline.py tests/test_repository_identity_initialization.py tests/test_report_identity.py tests/test_report_paths.py -q` → 105 passed, 1 skipped w 12.79 s. `git diff --check` dla 10 zmienionych plików produkcyjnych/testowych: bez błędów. Bez produkcyjnego FULL, restartu, stagingu, commitu i push.

## REMAINING_LIMITATIONS

Runtime MCP nie został przeładowany ani zweryfikowany. Resolverów MCP, GUI, CLI i single-file writerów jeszcze nie migrowano; mogą nadal szukać raportów w starej wspólnej przestrzeni. Dalsza migracja wymaga osobnego etapu. Ten PASS dotyczy implementacji writerów FULL/layer i wskazanych testów, nie całego R01-I2.

## EXACT_DIFFS

FILES_CHANGED:
- contextor/core/api/facade.py
- contextor/core/paths.py
- contextor/core/report_identity.py
- contextor/core/reporting_engine/io_manager.py
- contextor/core/reporting_engine/pipeline.py
- tests/test_io_manager.py
- tests/test_pipeline.py
- tests/test_report_identity.py
- tests/test_report_paths.py
- tests/test_repository_identity_initialization.py

FULL_DIFF:

```diff
diff --git a/contextor/core/api/facade.py b/contextor/core/api/facade.py
index 3de92e2..fe704d0 100644
--- a/contextor/core/api/facade.py
+++ b/contextor/core/api/facade.py
@@ -19,7 +19,7 @@ from contextor.core.graph.graph import build_graph
 from contextor.core.graph.incremental import get_cached_graph
 from contextor.core.graph.metrics import compute_graph_metrics
 from contextor.core.hotspots import detect_hotspots
-from contextor.core.paths import DEFAULT_IGNORED_DIRS, output_dir, repo_key, state_dir
+from contextor.core.paths import DEFAULT_IGNORED_DIRS, current_report_dir, new_report_run_id, output_dir, repo_key, state_dir
 from contextor.core.reference.engine import reset_caches
 from contextor.core.reference.index import assemble_reference_index_or_fallback
 from contextor.core.runtime_trace import trace_event
@@ -2088,16 +2088,18 @@ class ContextorFacade:
             datestamp=datestamp,
             progress_callback=progress.items,
         )
+        run_id = new_report_run_id()
+
         write_layer_reports(
-            repo_name=repo_name,
+            repo_path=root_resolved,
+            layer_path=layer_resolved,
             layer_name=layer_name,
             layer_reports=layer_sliced_reports,
-            datestamp=datestamp,
+            run_id=run_id,
             log=log,
         )
 
-        # Absolute, so what the GUI shows the user is a path that exists.
-        pattern = str(output_dir() / f"{repo_name}_{layer_name}_*.json")
+        pattern = str(current_report_dir(root_resolved, "layer", layer_resolved) / "*.json")
 
         progress.begin("Finalizing layer analysis")
         progress.finish()
diff --git a/contextor/core/paths.py b/contextor/core/paths.py
index 587c855..23aeb07 100644
--- a/contextor/core/paths.py
+++ b/contextor/core/paths.py
@@ -239,6 +239,29 @@ def snapshot_report_dir(
     )
 
 
+def report_io_path(path: str | Path) -> Path:
+    """Adapt a report path to the host filesystem API."""
+    candidate = Path(path)
+
+    if os.name != "nt":
+        return candidate
+
+    raw = str(candidate)
+
+    if raw.startswith(("\\\\?\\", "\\\\.\\")):
+        return candidate
+
+    if not candidate.is_absolute():
+        raw = os.path.abspath(raw)
+
+    raw = os.path.normpath(raw)
+
+    if raw.startswith("\\\\"):
+        return Path("\\\\?\\UNC\\" + raw[2:])
+
+    return Path("\\\\?\\" + raw)
+
+
 def resolve_report_path(path: str | Path) -> Path:
     """
     Anchors a report path to the output directory.
diff --git a/contextor/core/report_identity.py b/contextor/core/report_identity.py
index 1c6345a..e0568d4 100644
--- a/contextor/core/report_identity.py
+++ b/contextor/core/report_identity.py
@@ -11,7 +11,7 @@ import uuid
 from collections.abc import Mapping
 from pathlib import Path
 
-from contextor.core.paths import atomic_write
+from contextor.core.paths import atomic_write, report_io_path
 from contextor.core.repository_identity import require_repository_identity, registry_meta_path
 from contextor.core.report_query import (
     ARTIFACT_ID_RE,
@@ -365,7 +365,7 @@ def load_report_catalog(report: Mapping, repo_path: str | Path) -> IndexCatalog:
 
 def read_bound_report(report_path: str | Path, repo_path: str | Path) -> tuple[dict, IndexCatalog]:
     try:
-        serialized = Path(report_path).read_bytes()
+        serialized = report_io_path(report_path).read_bytes()
     except FileNotFoundError as exc:
         raise ReportIdentityError("report_unavailable") from exc
     except OSError as exc:
diff --git a/contextor/core/reporting_engine/io_manager.py b/contextor/core/reporting_engine/io_manager.py
index 4ac84a8..be9dca3 100644
--- a/contextor/core/reporting_engine/io_manager.py
+++ b/contextor/core/reporting_engine/io_manager.py
@@ -1,25 +1,27 @@
-import os
 import json
-import glob
 from pathlib import Path
 from typing import Any
 
 from .formatting import save_json
-from contextor.core.paths import atomic_write, resolve_report_path
+from contextor.core.paths import (
+    atomic_write,
+    current_report_dir,
+    report_io_path,
+    resolve_report_path,
+    snapshot_report_dir,
+)
 
 
-def _automatic_report_diff(repo_name: str, current_summary: object) -> dict | None:
+def _automatic_report_diff(current_dir: Path, current_summary: object) -> dict | None:
     """Compare with the canonical summary before the current run overwrites it."""
     if not isinstance(current_summary, dict):
         return None
-    previous_path = resolve_report_path(f"output/{repo_name}_summary.json")
+    previous_path = current_dir / "summary.json"
     try:
         previous_summary = json.loads(previous_path.read_text(encoding="utf-8"))
     except (OSError, json.JSONDecodeError):
         return None
-
     from contextor.core.git.diff_engine import detect_regression, diff_reports
-
     report_diff = diff_reports(previous_summary, current_summary)
     return {
         "classification": detect_regression(report_diff),
@@ -51,127 +53,87 @@ def _summary_markdown(title: str, summary: dict) -> str:
 def _save_markdown(content: str, path: str) -> None:
     atomic_write(resolve_report_path(path), content)
 
+
 def _save_usage_sidecar(usage_sidecar: dict, path: str, log=None) -> None:
     save_json(usage_sidecar, path, log=log, label="artifacts usage sidecar")
 
 
-
 def write_layer_reports(
-    repo_name: str,
+    repo_path: str | Path,
+    layer_path: str | Path,
     layer_name: str,
     layer_reports: dict[str, Any],
+    *,
+    run_id: str,
     log=None,
-    layer_output_dir: str | None = None,
-    datestamp: str | None = None,
+    automatic: bool = False,
 ):
-    """Write layer-specific report files.
-
-    ``datestamp`` is accepted for API consistency with write_global_reports but
-    is deliberately not appended to filenames — layer report names are stable
-    and do not include a date suffix.
-    """
-    base_dir = f"output/{layer_output_dir}" if layer_output_dir else "output"
-    os.makedirs(base_dir, exist_ok=True)
-    prefix = f"{base_dir}/{repo_name}_{layer_name}"
-    if datestamp and layer_output_dir:
-        snapshot_prefix = f"{base_dir}/{datestamp}/{repo_name}_{layer_name}"
-    elif datestamp:
-        snapshot_prefix = f"output/{repo_name}_{datestamp}/{repo_name}_{layer_name}"
-    else:
-        snapshot_prefix = None
-
-    if "summary" in layer_reports:
-        save_json(layer_reports["summary"], f"{prefix}_summary.json", log=log, label=f"layer report [{layer_name}] - summary")
-        _save_markdown(_summary_markdown(f"Layer report: {layer_name}", layer_reports["summary"]), f"{prefix}_summary.md")
-        if snapshot_prefix:
-            save_json(layer_reports["summary"], f"{snapshot_prefix}_summary.json", log=log, label=f"layer snapshot [{layer_name}] - summary")
-            _save_markdown(_summary_markdown(f"Layer report: {layer_name}", layer_reports["summary"]), f"{snapshot_prefix}_summary.md")
-    if "structure" in layer_reports:
-        save_json(layer_reports["structure"], f"{prefix}_structure.json", log=log, label=f"layer report [{layer_name}] - structure")
-        if snapshot_prefix:
-            save_json(layer_reports["structure"], f"{snapshot_prefix}_structure.json", log=log, label=f"layer snapshot [{layer_name}] - structure")
-    if "metrics" in layer_reports:
-        save_json(layer_reports["metrics"], f"{prefix}_metrics.json", log=log, label=f"layer report [{layer_name}] - metrics")
-        if snapshot_prefix:
-            save_json(layer_reports["metrics"], f"{snapshot_prefix}_metrics.json", log=log, label=f"layer snapshot [{layer_name}] - metrics")
-    if "artifacts_compact" in layer_reports:
-        save_json(layer_reports["artifacts_compact"], f"{prefix}_artifacts_compact.json", log=log, label=f"layer report [{layer_name}] - artifacts (compact)")
-        if snapshot_prefix:
-            save_json(layer_reports["artifacts_compact"], f"{snapshot_prefix}_artifacts_compact.json", log=log, label=f"layer snapshot [{layer_name}] - artifacts")
-    if "graph_analytics" in layer_reports:
-        save_json(layer_reports["graph_analytics"], f"{prefix}_graph_analytics.json", log=log, label=f"layer report [{layer_name}] - graph analytics")
-        if snapshot_prefix:
-            save_json(layer_reports["graph_analytics"], f"{snapshot_prefix}_graph_analytics.json", log=log, label=f"layer snapshot [{layer_name}] - graph analytics")
-    
+    """Write current and historical reports for one layer scope."""
+    scope = "automatic_layer" if automatic else "layer"
+    current_dir = report_io_path(current_report_dir(repo_path, scope, layer_path))
+    snapshot_dir = report_io_path(snapshot_report_dir(repo_path, run_id, scope, layer_path))
+    report_files = (
+        ("summary", "summary.json", "summary"),
+        ("structure", "structure.json", "structure"),
+        ("metrics", "metrics.json", "metrics"),
+        ("artifacts_compact", "artifacts_compact.json", "artifacts"),
+        ("graph_analytics", "graph_analytics.json", "graph analytics"),
+    )
+    for key, filename, label in report_files:
+        if key not in layer_reports:
+            continue
+        payload = layer_reports[key]
+        save_json(payload, str(current_dir / filename), log=log, label=f"layer report [{layer_name}] - {label}")
+        if key == "summary":
+            markdown = _summary_markdown(f"Layer report: {layer_name}", payload)
+            _save_markdown(markdown, str(current_dir / "summary.md"))
+        save_json(payload, str(snapshot_dir / filename), log=log, label=f"layer snapshot [{layer_name}] - {label}")
+        if key == "summary":
+            _save_markdown(markdown, str(snapshot_dir / "summary.md"))
 
 
 def write_global_reports(
-    reports_data: dict[str, Any], repo_name: str, datestamp: str | None = None, log=None
+    reports_data: dict[str, Any],
+    repo_path: str | Path,
+    *,
+    run_id: str,
+    log=None,
 ):
-    snapshot_prefix = f"output/{repo_name}_{datestamp}/{repo_name}" if datestamp else None
+    """Write current and historical FULL reports for one repository."""
+    repo_name = Path(repo_path).expanduser().resolve().name
+    current_dir = report_io_path(current_report_dir(repo_path))
+    snapshot_dir = report_io_path(snapshot_report_dir(repo_path, run_id))
     if reports_data.get("diff_report") is None:
-        reports_data["diff_report"] = _automatic_report_diff(
-            repo_name,
-            reports_data.get("summary"),
-        )
-
-    if "structure" in reports_data:
-        save_json(reports_data["structure"], f"output/{repo_name}_structure.json", log=log, label="graph structure report")
-        if snapshot_prefix:
-            save_json(reports_data["structure"], f"{snapshot_prefix}_structure.json", log=log, label="graph structure snapshot")
-    
-    if "collisions" in reports_data:
-        save_json(reports_data["collisions"], f"output/{repo_name}_name_collisions.json", log=log, label="name collisions report")
-        if snapshot_prefix:
-            save_json(reports_data["collisions"], f"{snapshot_prefix}_name_collisions.json", log=log, label="name collisions snapshot")
-        
-    if "artifacts_compact" in reports_data:
-        from contextor.core.reporting_layer.artifact_usage_report_compact import save_compact_artifact_report
-        save_compact_artifact_report(reports_data["artifacts_compact"], f"output/{repo_name}_artifacts_compact.json")
-        if snapshot_prefix:
-            save_json(reports_data["artifacts_compact"], f"{snapshot_prefix}_artifacts_compact.json", log=log, label="artifact snapshot")
-        
-
-        
-    if "graph_analytics" in reports_data:
-        save_json(reports_data["graph_analytics"], f"output/{repo_name}_graph_analytics.json", log=log, label="graph analytics report")
-        if snapshot_prefix:
-            save_json(reports_data["graph_analytics"], f"{snapshot_prefix}_graph_analytics.json", log=log, label="graph analytics snapshot")
-        
-    if "diff_report" in reports_data and reports_data["diff_report"] is not None:
-        save_json(reports_data["diff_report"], f"output/{repo_name}_report_diff.json", log=log, label="report diff")
-        if snapshot_prefix:
-            save_json(reports_data["diff_report"], f"{snapshot_prefix}_report_diff.json", log=log, label="report diff snapshot")
-        
-    if "summary" in reports_data:
-        save_json(reports_data["summary"], f"output/{repo_name}_summary.json", log=log, label="summary report")
-        _save_markdown(_summary_markdown(f"Project report: {repo_name}", reports_data["summary"]), f"output/{repo_name}_summary.md")
-        if snapshot_prefix:
-            save_json(reports_data["summary"], f"{snapshot_prefix}_summary.json", log=log, label="summary snapshot")
-            _save_markdown(_summary_markdown(f"Project report: {repo_name}", reports_data["summary"]), f"{snapshot_prefix}_summary.md")
-
+        reports_data["diff_report"] = _automatic_report_diff(current_dir, reports_data.get("summary"))
+    report_files = (
+        ("structure", "structure.json", "graph structure"),
+        ("collisions", "name_collisions.json", "name collisions"),
+        ("artifacts_compact", "artifacts_compact.json", "artifact"),
+        ("graph_analytics", "graph_analytics.json", "graph analytics"),
+        ("diff_report", "report_diff.json", "report diff"),
+        ("summary", "summary.json", "summary"),
+    )
+    for key, filename, label in report_files:
+        if key not in reports_data:
+            continue
+        payload = reports_data[key]
+        if key == "diff_report" and payload is None:
+            continue
+        if key == "artifacts_compact":
+            from contextor.core.reporting_layer.artifact_usage_report_compact import save_compact_artifact_report
+            save_compact_artifact_report(payload, str(current_dir / filename))
+        else:
+            save_json(payload, str(current_dir / filename), log=log, label=f"{label} report")
+        if key == "summary":
+            markdown = _summary_markdown(f"Project report: {repo_name}", payload)
+            _save_markdown(markdown, str(current_dir / "summary.md"))
+        save_json(payload, str(snapshot_dir / filename), log=log, label=f"{label} snapshot")
+        if key == "summary":
+            _save_markdown(markdown, str(snapshot_dir / "summary.md"))
     if "cycle_semantics" in reports_data:
         try:
-            save_json(
-                reports_data["cycle_semantics"],
-                f"output/{repo_name}_cycle_semantics.json",
-                log=log,
-                label="cycle semantics report",
-            )
-
-            if snapshot_prefix:
-                save_json(
-                    reports_data["cycle_semantics"],
-                    f"{snapshot_prefix}_cycle_semantics.json",
-                    log=log,
-                    label="cycle semantics snapshot",
-                )
-
+            save_json(reports_data["cycle_semantics"], str(current_dir / "cycle_semantics.json"), log=log, label="cycle semantics report")
+            save_json(reports_data["cycle_semantics"], str(snapshot_dir / "cycle_semantics.json"), log=log, label="cycle semantics snapshot")
         except Exception as exc:
             if log:
-                log(
-                    "Warning: cycle semantics report "
-                    "write failed ("
-                    + type(exc).__name__
-                    + ")."
-                )
+                log("Warning: cycle semantics report " "write failed (" + type(exc).__name__ + ").")
diff --git a/contextor/core/reporting_engine/pipeline.py b/contextor/core/reporting_engine/pipeline.py
index c092152..9ff87c6 100644
--- a/contextor/core/reporting_engine/pipeline.py
+++ b/contextor/core/reporting_engine/pipeline.py
@@ -26,6 +26,8 @@ from pathlib import Path
 from contextor.core.errors import AnalysisCancelled, checkpoint
 from contextor.core.program_log import log_program_event
 from contextor.core.runtime_trace import trace_event
+from contextor.core.paths import new_report_run_id
+from contextor.core.report_identity import bind_compact_artifact_report
 
 # ==========================================================
 # GLOBAL PIPELINE
@@ -92,6 +94,7 @@ def execute_global_pipeline(
         )
         return elapsed_ms
 
+    run_id = new_report_run_id()
     component_started = time.monotonic()
     log_program_event(
         "REPORT", "global pipeline start", repo=repo_name, modules=len(modules)
@@ -360,31 +363,26 @@ def execute_global_pipeline(
                 continue
 
             try:
-                layer_sliced = (
-                    slice_report_for_layer(
-                        layer_path=str(
-                            layer_path
-                        ),
+                with index_dict.registry.transaction():
+                    layer_sliced = slice_report_for_layer(
+                        layer_path=str(layer_path),
                         root_path=root_path,
                         global_metrics=metrics,
                         global_structure=structure_data,
                         global_summary=summary_data,
                         global_artifacts=artifact_data,
-                        global_compact_artifacts=(
-                            compact_artifact_data
-                        ),
+                        global_compact_artifacts=compact_artifact_data,
                         global_hotspots=hotspots,
                         global_cycles=cycles,
-                        global_collisions=(
-                            all_collisions
-                        ),
-                        global_skipped_files=(
-                            skipped_files
-                        ),
+                        global_collisions=all_collisions,
+                        global_skipped_files=skipped_files,
                         report_header=report_header,
                         index_dict=index_dict,
                     )
-                )
+                    if layer_sliced["summary"].get("computation_mode") == "full":
+                        layer_sliced["artifacts_compact"] = bind_compact_artifact_report(
+                            layer_sliced["artifacts_compact"], index_dict.registry, modules
+                        )
 
                 # Ensure the layer pipeline sees the same
                 # persistent identity dictionary.
@@ -500,17 +498,14 @@ def execute_global_pipeline(
             )
             == "full"
         ):
-            layer_dir = (
-                f"{repo_name}_high_risk_layers"
-            )
-
             write_layer_reports(
-                repo_name,
-                layer,
-                layer_sliced,
-                datestamp=datestamp,
+                repo_path=root_path,
+                layer_path=Path(root_path) / layer,
+                layer_name=layer,
+                layer_reports=layer_sliced,
+                run_id=run_id,
                 log=log,
-                layer_output_dir=layer_dir,
+                automatic=True,
             )
     emit_report_component_end(
         "high_risk_writes",
@@ -555,8 +550,8 @@ def execute_global_pipeline(
     checkpoint(progress_callback, "Writing global reports")
     write_global_reports(
         reports_data,
-        repo_name,
-        datestamp=datestamp,
+        repo_path=root_path,
+        run_id=run_id,
         log=log,
     )
 
diff --git a/tests/test_io_manager.py b/tests/test_io_manager.py
index 1cf3d21..cc7927e 100644
--- a/tests/test_io_manager.py
+++ b/tests/test_io_manager.py
@@ -1,17 +1,13 @@
-
 import json
-import os
 
+from contextor.core.paths import current_report_dir, new_report_run_id, report_io_path, snapshot_report_dir
+from contextor.core.repository_identity import ensure_repository_identity
 from contextor.core.reporting_engine.header import build_report_header
-from contextor.core.reporting_engine.io_manager import (
-    write_layer_reports,
-    write_global_reports,
-)
+from contextor.core.reporting_engine.io_manager import write_layer_reports, write_global_reports
 
 
 def test_build_report_header_fallback(tmp_path):
     header = build_report_header(str(tmp_path), "global")
-
     assert header["schema_version"] == "1.0"
     assert "generated_at" in header
     assert header["data_source"] == "global"
@@ -19,235 +15,124 @@ def test_build_report_header_fallback(tmp_path):
     assert header["branch"] is None
 
 
-def test_write_layer_reports(tmp_path, monkeypatch):
-    layer_reports = {
-        "summary": {
-            "status": "ok",
-            "layer_module_count": 5,
-        },
-        "structure": {
-            "hard_edges": [],
-        },
-        "metrics": {
-            "density": 0.5,
-        },
-        "artifacts_compact": {
-            "artifact_count": 10,
-        },
-        "graph_analytics": {
-            "fan_in": 1,
-        },
-    }
-
-    layer_output_dir = "integration_test_layer"
-
-    def mock_resolve_report_path(path):
-        return os.path.join(str(tmp_path), path)
-
-    monkeypatch.setattr(
-        "contextor.core.reporting_engine.formatting.resolve_report_path",
-        mock_resolve_report_path,
-    )
-
-    write_layer_reports(
-        repo_name="test_repo",
-        layer_name="test_layer",
-        layer_reports=layer_reports,
-        log=None,
-        layer_output_dir=layer_output_dir,
-    )
-
-    expected_dir = os.path.join(
-        str(tmp_path),
-        "output",
-        layer_output_dir,
-    )
-
-    assert os.path.isdir(expected_dir)
-
-    summary_path = os.path.join(
-        expected_dir,
-        "test_repo_test_layer_summary.json",
-    )
-
-    assert os.path.isfile(summary_path)
-
-    with open(summary_path, "r", encoding="utf-8") as f:
-        data = json.load(f)
-
-    assert data["status"] == "ok"
-    assert data["layer_module_count"] == 5
-
-
-def test_write_layer_reports_has_no_datestamp_suffix(tmp_path, monkeypatch):
-    layer_reports = {
-        "summary": {
-            "status": "ok",
-        },
-    }
-
-    layer_output_dir = "integration_test_layer"
-
-    def mock_resolve_report_path(path):
-        return os.path.join(str(tmp_path), path)
-
-    monkeypatch.setattr(
-        "contextor.core.reporting_engine.formatting.resolve_report_path",
-        mock_resolve_report_path,
-    )
-
-    write_layer_reports(
-        repo_name="test_repo",
-        layer_name="test_layer",
-        layer_reports=layer_reports,
-        log=None,
-        datestamp="20260808",
-        layer_output_dir=layer_output_dir,
-    )
-
-    expected_dir = os.path.join(
-        str(tmp_path),
-        "output",
-        layer_output_dir,
-    )
-
-    canonical_path = os.path.join(
-        expected_dir,
-        "test_repo_test_layer_summary.json",
-    )
-
-    legacy_path = os.path.join(
-        expected_dir,
-        "test_repo_test_layer_summary_20260808.json",
-    )
-
-    assert os.path.isfile(canonical_path)
-    assert not os.path.exists(legacy_path)
-    assert os.path.isfile(
-        os.path.join(expected_dir, "20260808", "test_repo_test_layer_summary.json")
-    )
-
-
-def test_standalone_layer_snapshot_shares_repository_timestamp_directory(
-    tmp_path, monkeypatch
-):
-    monkeypatch.setattr(
-        "contextor.core.reporting_engine.formatting.resolve_report_path",
-        lambda path: tmp_path / path,
-    )
-    monkeypatch.setattr(
-        "contextor.core.reporting_engine.io_manager.resolve_report_path",
-        lambda path: tmp_path / path,
-    )
-
-    write_layer_reports(
-        "repo",
-        "ui",
-        {"summary": {"status": "OK"}},
-        datestamp="20260808",
-    )
-
-    snapshot = (
-        tmp_path / "output" / "repo_20260808" / "repo_ui_summary.json"
-    )
-    assert snapshot.is_file()
-
-
-def test_write_layer_reports_emits_markdown_summary(tmp_path, monkeypatch):
-    monkeypatch.setattr(
-        "contextor.core.reporting_engine.formatting.resolve_report_path",
-        lambda path: tmp_path / path,
-    )
-    monkeypatch.setattr(
-        "contextor.core.reporting_engine.io_manager.resolve_report_path",
-        lambda path: tmp_path / path,
-    )
-
-    write_layer_reports("repo", "ui", {"summary": {"status": "OK", "layer_module_count": 3}})
-
-    markdown = tmp_path / "output" / "repo_ui_summary.md"
-    assert markdown.is_file()
-    assert "# Layer report: ui" in markdown.read_text(encoding="utf-8")
-
-
-def test_write_global_reports_uses_canonical_names(tmp_path, monkeypatch):
-    reports_data = {
-        "summary": {
-            "status": "ok",
-        },
-        "structure": {
-            "hard_edges": [],
-        },
-        "collisions": [],
-        "graph_analytics": {
-            "nodes": 1,
-        },
-        "diff_report": {"changed": True},
-    }
-
-    def mock_resolve_report_path(path):
-        return os.path.join(str(tmp_path), path)
-
-    monkeypatch.setattr(
-        "contextor.core.reporting_engine.formatting.resolve_report_path",
-        mock_resolve_report_path,
-    )
-
-    write_global_reports(
-        reports_data,
-        repo_name="test_repo",
-        datestamp="20260808",
-        log=None,
-    )
-
-    output_dir = os.path.join(str(tmp_path), "output")
-
-    assert os.path.isfile(
-        os.path.join(output_dir, "test_repo_summary.json")
-    )
-
-    assert os.path.isfile(
-        os.path.join(output_dir, "test_repo_structure.json")
-    )
-
-    assert os.path.isfile(
-        os.path.join(output_dir, "test_repo_name_collisions.json")
-    )
-
-    assert os.path.isfile(
-        os.path.join(output_dir, "test_repo_graph_analytics.json")
-    )
-
-    assert not os.path.exists(
-        os.path.join(output_dir, "test_repo_summary_20260808.json")
-    )
-
-    assert os.path.isfile(
-        os.path.join(output_dir, "test_repo_20260808", "test_repo_summary.json")
-    )
-    assert os.path.isfile(
-        os.path.join(
-            output_dir,
-            "test_repo_20260808",
-            "test_repo_report_diff.json",
-        )
-    )
-
-
-def test_write_global_reports_emits_markdown_summary(tmp_path, monkeypatch):
-    monkeypatch.setattr(
-        "contextor.core.reporting_engine.formatting.resolve_report_path",
-        lambda path: tmp_path / path,
-    )
-    monkeypatch.setattr(
-        "contextor.core.reporting_engine.io_manager.resolve_report_path",
-        lambda path: tmp_path / path,
-    )
-
-    write_global_reports({"summary": {"status": "OK", "metrics": {"nodes": 4}}}, "repo")
-
-    markdown = tmp_path / "output" / "repo_summary.md"
-    assert markdown.is_file()
-    content = markdown.read_text(encoding="utf-8")
-    assert "# Project report: repo" in content
-    assert "**nodes:** 4" in content
+def _registered_repo(path):
+    path.mkdir(parents=True, exist_ok=True)
+    ensure_repository_identity(path)
+    return path
+
+
+def _read(directory, filename):
+    return json.loads((report_io_path(directory) / filename).read_text(encoding="utf-8"))
+
+
+def test_write_layer_reports(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    layer = root / "test_layer"
+    layer.mkdir()
+    run_id = new_report_run_id()
+    reports = {"summary": {"status": "ok", "layer_module_count": 5}, "structure": {"hard_edges": []}, "metrics": {"density": 0.5}, "artifacts_compact": {"artifact_count": 10}, "graph_analytics": {"fan_in": 1}}
+    write_layer_reports(root, layer, layer.name, reports, run_id=run_id)
+    current = report_io_path(current_report_dir(root, "layer", layer))
+    snapshot = report_io_path(snapshot_report_dir(root, run_id, "layer", layer))
+    for key, payload in reports.items():
+        for directory in (current, snapshot):
+            assert _read(directory, f"{key}.json") == payload
+    assert (current / "summary.md").is_file()
+    assert (snapshot / "summary.md").is_file()
+
+
+def test_write_layer_reports_has_stable_filenames(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    layer = root / "ui"
+    layer.mkdir()
+    first, second = new_report_run_id(), new_report_run_id()
+    for run_id, status in ((first, "OK"), (second, "WARNING")):
+        write_layer_reports(root, layer, layer.name, {"summary": {"status": status}}, run_id=run_id)
+    current = report_io_path(current_report_dir(root, "layer", layer))
+    first_snapshot = report_io_path(snapshot_report_dir(root, first, "layer", layer))
+    second_snapshot = report_io_path(snapshot_report_dir(root, second, "layer", layer))
+    assert {path.name for path in current.iterdir()} == {"summary.json", "summary.md"}
+    assert _read(current, "summary.json")["status"] == "WARNING"
+    assert _read(first_snapshot, "summary.json")["status"] == "OK"
+    assert _read(second_snapshot, "summary.json")["status"] == "WARNING"
+
+
+def test_layer_snapshot_namespace_isolated(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    first, second = root / "pkg" / "a" / "core", root / "pkg" / "b" / "core"
+    first.mkdir(parents=True)
+    second.mkdir(parents=True)
+    run_id = new_report_run_id()
+    for layer in (first, second):
+        write_layer_reports(root, layer, layer.name, {"summary": {"path": layer.relative_to(root).as_posix()}}, run_id=run_id)
+    for layer in (first, second):
+        expected = layer.relative_to(root).as_posix()
+        for directory in (current_report_dir(root, "layer", layer), snapshot_report_dir(root, run_id, "layer", layer)):
+            assert _read(directory, "summary.json")["path"] == expected
+
+
+def test_write_layer_reports_emits_markdown_summary(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    layer = root / "ui"
+    layer.mkdir()
+    run_id = new_report_run_id()
+    write_layer_reports(root, layer, layer.name, {"summary": {"status": "OK", "layer_module_count": 3}}, run_id=run_id)
+    for directory in (current_report_dir(root, "layer", layer), snapshot_report_dir(root, run_id, "layer", layer)):
+        assert "# Layer report: ui" in (report_io_path(directory) / "summary.md").read_text(encoding="utf-8")
+
+
+def test_write_global_reports_uses_canonical_names(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    run_id = new_report_run_id()
+    reports = {"summary": {"status": "ok"}, "structure": {"hard_edges": []}, "collisions": [], "graph_analytics": {"nodes": 1}, "diff_report": {"changed": True}, "cycle_semantics": {"status": "available"}}
+    write_global_reports(reports, root, run_id=run_id)
+    expected = {"summary.json": reports["summary"], "structure.json": reports["structure"], "name_collisions.json": reports["collisions"], "graph_analytics.json": reports["graph_analytics"], "report_diff.json": reports["diff_report"], "cycle_semantics.json": reports["cycle_semantics"]}
+    for directory in (current_report_dir(root), snapshot_report_dir(root, run_id)):
+        directory = report_io_path(directory)
+        assert {path.name for path in directory.iterdir()} == set(expected) | {"summary.md"}
+        for filename, payload in expected.items():
+            assert _read(directory, filename) == payload
+
+
+def test_write_global_reports_emits_markdown_summary(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    run_id = new_report_run_id()
+    write_global_reports({"summary": {"status": "OK", "metrics": {"nodes": 4}}}, root, run_id=run_id)
+    for directory in (current_report_dir(root), snapshot_report_dir(root, run_id)):
+        content = (report_io_path(directory) / "summary.md").read_text(encoding="utf-8")
+        assert "# Project report: repo" in content
+        assert "**nodes:** 4" in content
+
+
+def test_repository_isolated_diff_baseline(isolated_dirs):
+    first = _registered_repo(isolated_dirs / "first" / "same")
+    second = _registered_repo(isolated_dirs / "second" / "same")
+    def summary(marker, nodes):
+        return {"summary": {"report_header": {"commit_sha": marker}, "metrics": {"nodes": nodes}}}
+    first_run = new_report_run_id()
+    write_global_reports(summary("first-baseline", 10), first, run_id=first_run)
+    write_global_reports(summary("second-baseline", 100), second, run_id=first_run)
+    assert not (report_io_path(current_report_dir(first)) / "report_diff.json").exists()
+    assert not (report_io_path(current_report_dir(second)) / "report_diff.json").exists()
+    second_run = new_report_run_id()
+    write_global_reports(summary("first-current", 11), first, run_id=second_run)
+    write_global_reports(summary("second-current", 102), second, run_id=second_run)
+    for root, marker, delta in ((first, "first", 1), (second, "second", 2)):
+        diff = _read(current_report_dir(root), "report_diff.json")
+        assert diff["baseline"]["commit_sha"] == f"{marker}-baseline"
+        assert diff["current"]["commit_sha"] == f"{marker}-current"
+        assert diff["report_diff"]["metrics"]["nodes"]["delta"] == delta
+        assert (report_io_path(snapshot_report_dir(root, first_run)) / "summary.json").is_file()
+        assert (report_io_path(snapshot_report_dir(root, second_run)) / "report_diff.json").is_file()
+
+
+def test_manual_and_automatic_layer_writes_are_isolated(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    layer = root / "core"
+    layer.mkdir()
+    run_id = new_report_run_id()
+    for automatic in (False, True):
+        write_layer_reports(root, layer, layer.name, {"summary": {"automatic": automatic}}, run_id=run_id, automatic=automatic)
+    for scope, automatic in (("layer", False), ("automatic_layer", True)):
+        for directory in (current_report_dir(root, scope, layer), snapshot_report_dir(root, run_id, scope, layer)):
+            assert _read(directory, "summary.json")["automatic"] is automatic
diff --git a/tests/test_pipeline.py b/tests/test_pipeline.py
index 9f22ed3..17911e1 100644
--- a/tests/test_pipeline.py
+++ b/tests/test_pipeline.py
@@ -10,6 +10,8 @@ import pytest
 
 from contextor.core.api import facade
 from contextor.core.api.facade import ContextorFacade
+from contextor.core.paths import current_report_dir, new_report_run_id, report_io_path, report_scope_dir, snapshot_report_dir
+from contextor.core.repository_identity import ensure_repository_identity
 from contextor.core.graph.cycles import detect_cycles
 from contextor.core.graph.graph import build_graph
 from contextor.core import reporting_engine
@@ -94,7 +96,7 @@ def test_constant_collision_is_detected(sample_repo, isolated_dirs):
     assert any("'MAX_ITEMS'" in c.message for c in collisions)
 
 
-def test_global_pipeline_forwards_datestamp_to_report_writer():
+def test_global_pipeline_forwards_run_identity_to_report_writer():
     pipeline_path = (
         Path(__file__).parents[1]
         / "contextor"
@@ -118,37 +120,62 @@ def test_global_pipeline_forwards_datestamp_to_report_writer():
     )
 
     forwarded = {keyword.arg: keyword.value for keyword in write_call.keywords}
-    assert isinstance(forwarded["datestamp"], ast.Name)
-    assert forwarded["datestamp"].id == "datestamp"
+    assert isinstance(forwarded["run_id"], ast.Name)
+    assert forwarded["run_id"].id == "run_id"
+    assert isinstance(forwarded["repo_path"], ast.Name)
+    assert forwarded["repo_path"].id == "root_path"
 
 
-def test_first_global_run_writes_canonical_and_timestamped_snapshot(
+def test_first_global_run_writes_current_and_identified_snapshot(
     sample_repo, isolated_dirs, monkeypatch
 ):
     monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
 
     ContextorFacade.analyze_project(str(sample_repo))
 
-    output = isolated_dirs / "output"
-    repo_name = sample_repo.name
-    assert (output / f"{repo_name}_summary.json").is_file()
-    snapshots = [
-        path
-        for path in output.glob(f"{repo_name}_*")
-        if path.is_dir()
-    ]
+    current = report_io_path(current_report_dir(sample_repo))
+    snapshots = [path for path in report_io_path(report_scope_dir(sample_repo) / "snapshots").iterdir() if path.is_dir()]
     assert len(snapshots) == 1
-    assert (snapshots[0] / f"{repo_name}_summary.json").is_file()
-    assert (snapshots[0] / f"{repo_name}_summary.md").is_file()
+    assert (current / "summary.json").is_file()
+    assert (snapshots[0] / "summary.json").is_file()
+    assert (snapshots[0] / "summary.md").is_file()
     from contextor.core.report_identity import read_bound_report
-    current_compact, _ = read_bound_report(output / f"{repo_name}_artifacts_compact.json", sample_repo)
-    snapshot_compact, _ = read_bound_report(snapshots[0] / f"{repo_name}_artifacts_compact.json", sample_repo)
+    current_compact, _ = read_bound_report(current / "artifacts_compact.json", sample_repo)
+    snapshot_compact, _ = read_bound_report(snapshots[0] / "artifacts_compact.json", sample_repo)
     assert current_compact == snapshot_compact
     assert current_compact["_format_version"] == "4"
     assert current_compact["report_identity"]["report_id"]
     assert current_compact["report_digest"]
 
 
+def test_automatic_high_risk_layer_has_bound_reports(isolated_dirs, monkeypatch):
+    from contextor.core.report_identity import read_bound_report
+
+    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
+    root = isolated_dirs / "repo"
+    layer = root / "dense"
+    layer.mkdir(parents=True)
+    (layer / "__init__.py").write_text("", encoding="utf-8")
+    (layer / "a.py").write_text("from dense.b import value\ndef run():\n    return value()\n", encoding="utf-8")
+    (layer / "b.py").write_text("def value():\n    return 1\n", encoding="utf-8")
+    for number in range(12):
+        (root / f"isolated_{number}.py").write_text(f"value_{number} = {number}\n", encoding="utf-8")
+    ContextorFacade.analyze_project(str(root))
+    full_snapshots = list(report_io_path(report_scope_dir(root) / "snapshots").iterdir())
+    assert len(full_snapshots) == 1
+    run_id = full_snapshots[0].name
+    current = report_io_path(current_report_dir(root, "automatic_layer", layer))
+    snapshot = report_io_path(snapshot_report_dir(root, run_id, "automatic_layer", layer))
+    summary = json.loads((current / "summary.json").read_text(encoding="utf-8"))
+    assert summary["computation_mode"] == "full"
+    current_report, _ = read_bound_report(current / "artifacts_compact.json", root)
+    snapshot_report, _ = read_bound_report(snapshot / "artifacts_compact.json", root)
+    assert current_report == snapshot_report
+    assert current_report["_format_version"] == "4"
+    assert current_report["artifacts"]
+    assert not report_io_path(current_report_dir(root, "layer", layer)).exists()
+
+
 def test_per_analysis_excludes_merge_with_gui_state_without_persisting(
     tmp_path, monkeypatch
 ):
@@ -183,7 +210,7 @@ def test_per_analysis_excludes_reject_paths_outside_repository(
         facade._analysis_filters(str(repo), [str(tmp_path / "other")])
 
 
-def test_layer_report_writers_receive_datestamp():
+def test_layer_report_writers_receive_scope_and_run_identity():
     root = Path(__file__).parents[1]
     targets = {
         root / "contextor" / "core" / "api" / "facade.py": "_analyze_layer_uncoordinated",
@@ -210,8 +237,30 @@ def test_layer_report_writers_receive_datestamp():
         assert calls
         for call in calls:
             forwarded = {keyword.arg: keyword.value for keyword in call.keywords}
-            assert isinstance(forwarded["datestamp"], ast.Name)
-            assert forwarded["datestamp"].id == "datestamp"
+            assert isinstance(forwarded["run_id"], ast.Name)
+            assert forwarded["run_id"].id == "run_id"
+            assert "datestamp" not in forwarded
+            assert "layer_output_dir" not in forwarded
+            assert isinstance(forwarded["repo_path"], ast.Name)
+            if function_name == "_analyze_layer_uncoordinated":
+                assert forwarded["repo_path"].id == "root_resolved"
+                assert isinstance(forwarded["layer_path"], ast.Name)
+                assert forwarded["layer_path"].id == "layer_resolved"
+            else:
+                assert forwarded["repo_path"].id == "root_path"
+                target = forwarded["layer_path"]
+                assert isinstance(target, ast.BinOp)
+                assert isinstance(target.op, ast.Div)
+                assert isinstance(target.left, ast.Call)
+                assert isinstance(target.left.func, ast.Name)
+                assert target.left.func.id == "Path"
+                assert len(target.left.args) == 1
+                assert isinstance(target.left.args[0], ast.Name)
+                assert target.left.args[0].id == "root_path"
+                assert isinstance(target.right, ast.Name)
+                assert target.right.id == "layer"
+                assert isinstance(forwarded["automatic"], ast.Constant)
+                assert forwarded["automatic"].value is True
 
     facade_tree = ast.parse(
         (root / "contextor" / "core" / "api" / "facade.py").read_text(encoding="utf-8")
@@ -406,22 +455,12 @@ def test_artifact_pipeline_builds_all_views_from_one_full_report(monkeypatch):
 
 
 def test_consecutive_global_writes_diff_same_commit_worktree_states(
-    tmp_path, monkeypatch
+    isolated_dirs
 ):
-    output = tmp_path / "output"
-
-    def report_path(value):
-        relative = Path(value)
-        return tmp_path / relative
-
-    def save(payload, path, **_kwargs):
-        target = report_path(path)
-        target.parent.mkdir(parents=True, exist_ok=True)
-        target.write_text(json.dumps(payload), encoding="utf-8")
-
-    monkeypatch.setattr(io_manager, "resolve_report_path", report_path)
-    monkeypatch.setattr(io_manager, "save_json", save)
-    monkeypatch.setattr(io_manager, "_save_markdown", lambda *_args: None)
+    root = isolated_dirs / "repo"
+    root.mkdir()
+    ensure_repository_identity(root)
+    output = report_io_path(current_report_dir(root))
     first = {
         "summary": {
             "report_header": {"commit_sha": "same"},
@@ -437,10 +476,10 @@ def test_consecutive_global_writes_diff_same_commit_worktree_states(
         }
     }
 
-    io_manager.write_global_reports(first, "repo")
-    io_manager.write_global_reports(second, "repo")
+    io_manager.write_global_reports(first, root, run_id=new_report_run_id())
+    io_manager.write_global_reports(second, root, run_id=new_report_run_id())
 
-    diff = json.loads((output / "repo_report_diff.json").read_text())
+    diff = json.loads((output / "report_diff.json").read_text(encoding="utf-8"))
     assert diff["classification"] == "IMPROVED"
     assert diff["comparison_basis"] == "consecutive_canonical_runs"
     assert diff["baseline"]["commit_sha"] == "same"
diff --git a/tests/test_report_identity.py b/tests/test_report_identity.py
index b9a61f9..6600089 100644
--- a/tests/test_report_identity.py
+++ b/tests/test_report_identity.py
@@ -336,3 +336,28 @@ def test_valid_json_values_and_nonfinite_producer(tmp_path):
         with registry.transaction():
             with pytest.raises(ReportIdentityError, match="non_finite_json_number"):
                 bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})
+
+
+def test_bound_report_roundtrip_over_long_path(tmp_path):
+    import shutil
+    from contextor.core.paths import report_io_path
+
+    root = tmp_path / "repo"
+    report, _, _, _, _ = bound_report(root)
+    base = tmp_path / "long_report_output"
+    logical_dir = base / ("a" * 100) / ("b" * 100) / ("c" * 100)
+    current = logical_dir / "current.json"
+    snapshot = logical_dir / "snapshot.json"
+    assert len(str(current)) > 260
+    assert len(str(snapshot)) > 260
+    try:
+        save_compact_artifact_report(report, str(report_io_path(current)))
+        save_json(report, str(report_io_path(snapshot)))
+        loaded_current, current_catalog = read_bound_report(current, root)
+        loaded_snapshot, snapshot_catalog = read_bound_report(snapshot, root)
+        assert loaded_current == loaded_snapshot == report
+        assert current_catalog == snapshot_catalog
+    finally:
+        io_base = report_io_path(base)
+        if io_base.exists():
+            shutil.rmtree(io_base)
diff --git a/tests/test_report_paths.py b/tests/test_report_paths.py
index ebbfeaf..b2aebb5 100644
--- a/tests/test_report_paths.py
+++ b/tests/test_report_paths.py
@@ -1,4 +1,5 @@
 import hashlib
+import os
 from pathlib import Path
 from types import SimpleNamespace
 
@@ -6,11 +7,13 @@ import pytest
 
 from contextor.core import repository_identity
 from contextor.core.paths import (
+    atomic_write,
     current_report_dir,
     new_report_run_id,
     output_dir,
     report_scope_dir,
     repository_output_dir,
+    report_io_path,
     snapshot_report_dir,
 )
 from contextor.core.repository_identity import (
@@ -179,3 +182,42 @@ def test_explicit_output_base_and_default_override(isolated_dirs, monkeypatch):
     assert repository_output_dir(root, base=explicit_base) == explicit_base / "repositories" / namespace
     assert not default_base.exists()
     assert not explicit_base.exists()
+
+
+@pytest.mark.skipif(os.name != "nt", reason="Windows path syntax")
+@pytest.mark.parametrize("original,expected", [
+    ("C:\\reports\\summary.json", "\\\\?\\C:\\reports\\summary.json"),
+    ("\\\\server\\share\\reports\\summary.json", "\\\\?\\UNC\\server\\share\\reports\\summary.json"),
+    ("\\\\?\\C:\\reports\\summary.json", "\\\\?\\C:\\reports\\summary.json"),
+    ("\\\\?\\UNC\\server\\share\\summary.json", "\\\\?\\UNC\\server\\share\\summary.json"),
+    ("C:\\reports\\nested\\..\\summary.json", "\\\\?\\C:\\reports\\summary.json"),
+])
+def test_windows_report_io_path(original, expected):
+    adapted = report_io_path(original)
+    assert str(adapted) == expected
+    assert report_io_path(adapted) == adapted
+
+
+@pytest.mark.skipif(os.name == "nt", reason="Non-Windows path syntax")
+def test_non_windows_report_io_path(tmp_path):
+    target = tmp_path / "summary.json"
+    assert report_io_path(target) == target
+
+
+def test_report_io_path_supports_real_long_atomic_write(tmp_path):
+    import shutil
+    base = tmp_path / "long_report_io"
+    logical = base / ("a" * 100) / ("b" * 100) / ("c" * 100) / "summary.json"
+    assert len(str(logical)) > 260
+    target = report_io_path(logical)
+    try:
+        atomic_write(target, b'{"value":1}')
+        assert target.is_file()
+        assert target.read_bytes() == b'{"value":1}'
+        atomic_write(target, b'{"value":2}')
+        assert target.read_bytes() == b'{"value":2}'
+        assert not target.with_name(target.name + ".tmp").exists()
+    finally:
+        io_base = report_io_path(base)
+        if io_base.exists():
+            shutil.rmtree(io_base)
diff --git a/tests/test_repository_identity_initialization.py b/tests/test_repository_identity_initialization.py
index 590410f..a5d62f0 100644
--- a/tests/test_repository_identity_initialization.py
+++ b/tests/test_repository_identity_initialization.py
@@ -79,12 +79,14 @@ def test_successful_layer_analysis_keeps_root_identity_and_populates_dictionarie
         (registry_dir / "module_registry.json").read_text(encoding="utf-8")
     )
     assert "core.alpha" in modules["path_to_id"]
-    output = isolated_dirs / "output"
+    from contextor.core.paths import current_report_dir, report_io_path, report_scope_dir
     from contextor.core.report_identity import read_bound_report
-    current, _ = read_bound_report(output / f"{sample_repo.name}_core_artifacts_compact.json", sample_repo)
-    snapshots = list(output.glob(f"{sample_repo.name}_*/{sample_repo.name}_core_artifacts_compact.json"))
+    layer = sample_repo / "core"
+    current_dir = current_report_dir(sample_repo, "layer", layer)
+    snapshots = list(report_io_path(report_scope_dir(sample_repo, "layer", layer) / "snapshots").iterdir())
     assert len(snapshots) == 1
-    snapshot, _ = read_bound_report(snapshots[0], sample_repo)
+    current, _ = read_bound_report(current_dir / "artifacts_compact.json", sample_repo)
+    snapshot, _ = read_bound_report(snapshots[0] / "artifacts_compact.json", sample_repo)
     assert current == snapshot
     assert current["_format_version"] == "4"
     assert current["report_identity"]["report_id"]
```
