# A04–A06-I2 — DIRECT_EVIDENCE

## Semantyczny zakres i działania

Źródłowo `ContextorFacade.analyze_layer` i `analyze_single_file` nabywały `acquire_full_analysis` bez `is_cancelled` (`contextor/core/api/facade.py:1863-1900,2104-2153` po zmianie). `_run_analysis_worker` czekał na `_analysis_lock` i dopiero potem ustawiał env, bez kontroli shutdownu dla layer/single-file (`contextor/mcp/analysis_jobs.py:232-320`). `_execute_analysis_job` klasyfikował każdy `AnalysisCancelled` przez ogólne `except Exception` jako `failed` (`:323-481`). `query_helpers.py:620-625` ostrzegał tylko o `interrupted`/`failed`, a `diagnostics.py:188-195` nie pomijał `cancelled`.

Dodano keyword-only `is_cancelled` do dwóch publicznych metod facade i przekazano tylko do istniejącego lease. Worker MCP po wejściu pod `_analysis_lock` odmawia wykonania przy ustawionym shutdown event **przed** env i operacją; dla layer/single-file przekazuje callback postępu i predicate anulowania. Osobny handler `AnalysisCancelled` utrwala terminalny `cancelled`, `error=None` i dla project `pending -> not_attempted`. Ogólne błędy i cleanup pozostały bez zmian. Freshness warning obejmuje teraz `cancelled` przy zachowanym warunku `live_publish_status != success`; wrapper diagnostyczny przepuszcza cancelled bez dołączania diagnostyki. Cztery JSON docs opisują zakres kontraktu.

**Granica semantyczna:** `cancelled` oznacza obsłużony `AnalysisCancelled`, nie dowodzi wycofania wcześniej zapisanych raportów ani nie potwierdza nowej generacji LIVE. Po granicy zatwierdzenia `_StagedProgress` ignoruje `False` jako sygnał przerwania, lecz bezpośredni wyjątek z callbacka nadal propaguje i mógłby zostać tak sklasyfikowany. Dlatego samo słowo `cancelled` nie jest dowodem, że żaden efekt nie został zatwierdzony. Istniejący kontrakt sukcesu publikacji nie został zmieniony.

## Testy

Pierwszy przebieg wskazanych pięciu plików: **152 passed, 2 failed**. Asercja sygnatur w `tests/test_full_analysis_coordination.py::test_acyclic_lease_import_contract` oczekiwała starego API; test double `tests/test_mcp_child_process_cleanup.py::test_analysis_worker_preserves_preconfigured_server_registry` nie przyjmował nowego `is_cancelled`. Zaktualizowano tylko oczekiwaną sygnaturę i zamkniętą sygnaturę double, bez zmiany ich zachowania.

Ponowny przebieg `\.venv\Scripts\python.exe -m pytest -q tests/test_cancellation.py tests/test_full_analysis_coordination.py tests/mcp/tools/test_analysis_status_concurrency.py tests/mcp/tools/test_analysis_trigger_docs.py tests/test_mcp_child_process_cleanup.py`: **154 passed**, exit 0, dwa ostrzeżenia deprecation z FastMCP/Authlib. Nowe testy parametryczne sprawdzają terminalny rekord, publiczny status, cleanup i odmowę wykonania po shutdown dla project/layer/single-file. `git diff --check` dla wszystkich zmienionych source/docs/test: exit 0. Nie uruchomiono pełnego suite.

## Contextor MCP / ograniczenia

Selektywne `search_artifacts` wskazało production consumers facade w CLI, MCP worker, UI i `analysis_jobs`, oraz `inject_diagnostics_summary` w `mcp_server`; pełna lista w odpowiedzi MCP była nietruncated. `get_symbol_lineage` dla `ContextorFacade.analyze_single_file` zwrócił `resolved`, `complete=true`, revision 29. `get_symbol_implementation` dla `analyze_layer`, `analyze_single_file`, `_run_analysis_worker`, `_execute_analysis_job`, `inject_diagnostics_summary`, `build_state_freshness` zwrócił `resolved`, `workspace_sync=verified`, revision 29. To potwierdza zgodność odczytywanych plików z canonical source, nie runtime adoption nowego kodu przez działający proces MCP. Zmiana kodu MCP/facade wymaga reloadu przed certyfikacją runtime; restartu nie wykonano.

**DIRECT_EVIDENCE:** bieżący source, asercje testów, wyniki i freshness MCP. **CODE_PATH_PROVED:** shutdown check po nabyciu globalnego locka poprzedza mutację env i dispatch; handler `AnalysisCancelled` poprzedza ogólny handler. **CONTRACT_PROVED:** focused testy i dokumentacja. **UNKNOWN:** realna adopcja kodu przez działający serwer, zachowanie nietypowego callbacka rzucającego `AnalysisCancelled` po commit oraz pełna semantyka efektów wcześniejszych raportów. Nie zgłaszam FINAL PASS runtime. Następny etap po `proceduj`.

`FILES_CHANGED` (walkthrough.md jako raport pominięty):

- `contextor/core/api/facade.py`
- `contextor/mcp/analysis_jobs.py`
- `contextor/mcp/query_helpers.py`
- `contextor/mcp/diagnostics.py`
- `contextor/mcp/docs/analyze_project.json`
- `contextor/mcp/docs/analyze_layer.json`
- `contextor/mcp/docs/analyze_single_file.json`
- `contextor/mcp/docs/get_analysis_status.json`
- `tests/mcp/tools/test_analysis_status_concurrency.py`
- `tests/test_full_analysis_coordination.py`
- `tests/test_mcp_child_process_cleanup.py`

## ACTUAL_DIFF / FULL_DIFFS

```diff
diff --git a/contextor/core/api/facade.py b/contextor/core/api/facade.py
index d45396c..762b710 100644
--- a/contextor/core/api/facade.py
+++ b/contextor/core/api/facade.py
@@ -7,6 +7,7 @@ so they don't have to couple with internal analyzers.
 """
 
 import json
+from collections.abc import Callable
 import os
 import time
 from pathlib import Path
@@ -1866,6 +1867,8 @@ class ContextorFacade:
         log=None,
         progress_callback=None,
         additional_excludes: list[str] | None = None,
+        *,
+        is_cancelled: Callable[[], bool] | None = None,
     ) -> str:
         from contextor.core.analysis.full_analysis_lease import (
             acquire_full_analysis,
@@ -1883,6 +1886,7 @@ class ContextorFacade:
             owner="scoped_layer_analysis",
             writer_kind="scoped_analysis",
             timeout=10.0,
+            is_cancelled=is_cancelled,
         )
         try:
             return ContextorFacade._analyze_layer_uncoordinated(
@@ -2105,6 +2109,8 @@ class ContextorFacade:
         progress_callback=None,
         additional_excludes: list[str] | None = None,
         publication_result: dict[str, Any] | None = None,
+        *,
+        is_cancelled: Callable[[], bool] | None = None,
     ) -> str:
         if publication_result is not None:
             publication_result.update(
@@ -2132,6 +2138,7 @@ class ContextorFacade:
             owner="scoped_single_file_analysis",
             writer_kind="scoped_analysis",
             timeout=10.0,
+            is_cancelled=is_cancelled,
         )
         try:
             return ContextorFacade._analyze_single_file_uncoordinated(
diff --git a/contextor/mcp/analysis_jobs.py b/contextor/mcp/analysis_jobs.py
index f3c5713..0837b4e 100644
--- a/contextor/mcp/analysis_jobs.py
+++ b/contextor/mcp/analysis_jobs.py
@@ -10,6 +10,7 @@ from uuid import uuid4
 
 from contextor.core.analysis.full_analysis_coordinator import run_full_analysis_exclusive
 from contextor.core.api.facade import ContextorFacade
+from contextor.core.errors import AnalysisCancelled
 from contextor.mcp import runtime as mcp_runtime
 from contextor.mcp.query_helpers import bounded_items
 from contextor.mcp_process_registry import registry_dir
@@ -239,6 +240,8 @@ async def _run_analysis_worker(
 
     def run() -> dict:
         with _analysis_lock:
+            if _analysis_shutdown_requested():
+                raise AnalysisCancelled("Analysis cancelled before execution.")
             previous_cache = os.environ.get("CONTEXTOR_CACHE_DIR")
             previous_registry = os.environ.get("CONTEXTOR_MCP_PROCESS_REGISTRY")
             os.environ["CONTEXTOR_CACHE_DIR"] = str(_mcp_cache_root(root))
@@ -290,12 +293,16 @@ async def _run_analysis_worker(
                 if operation == "layer":
                     ContextorFacade.analyze_layer(
                         str(root), str(target), log=effective_log,
+                        progress_callback=_analysis_progress_callback,
                         additional_excludes=exclude_paths,
+                        is_cancelled=_analysis_shutdown_requested,
                     )
                 elif operation == "single_file":
                     ContextorFacade.analyze_single_file(
                         str(target), str(root), log=effective_log,
+                        progress_callback=_analysis_progress_callback,
                         additional_excludes=exclude_paths,
+                        is_cancelled=_analysis_shutdown_requested,
                     )
                 else:
                     raise ValueError(f"Unsupported analysis operation: {operation}")
@@ -442,6 +449,19 @@ async def _execute_analysis_job(
             "completed_at": _utc_now(), "message": completed_message, "error": None,
         }
         persist_job("completed")
+    except AnalysisCancelled as exc:
+        live_publish_status = job.get("live_publish_status")
+        if live_publish_status == "pending":
+            live_publish_status = "not_attempted"
+        job = {
+            **job,
+            "status": "cancelled",
+            "completed_at": _utc_now(),
+            "message": str(exc),
+            "error": None,
+            "live_publish_status": live_publish_status,
+        }
+        persist_job("cancelled")
     except Exception as exc:
         live_publish_status = job.get("live_publish_status")
         if job.get("operation") == "project" and live_publish_status == "pending":
diff --git a/contextor/mcp/diagnostics.py b/contextor/mcp/diagnostics.py
index 489d2ed..125ad8c 100644
--- a/contextor/mcp/diagnostics.py
+++ b/contextor/mcp/diagnostics.py
@@ -189,6 +189,7 @@ def inject_diagnostics_summary(
         "error",
         "queued",
         "running",
+        "cancelled",
         "accepted",
         "missing_repository",
     }:
diff --git a/contextor/mcp/docs/analyze_layer.json b/contextor/mcp/docs/analyze_layer.json
index 584c136..d29182f 100644
--- a/contextor/mcp/docs/analyze_layer.json
+++ b/contextor/mcp/docs/analyze_layer.json
@@ -11,7 +11,8 @@
   ],
   "behavior": [
     "1. Starts layer-scoped analysis asynchronously and returns job identity and status immediately.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, status, and results are polled through get_analysis_status.\n4. Exclusions are merged with existing configuration for this run only without altering persistent defaults. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates.",
-    "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false."
+    "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false.",
+    "Cancellation before the commit boundary is a terminal cancelled job, not an analysis failure. It does not roll back earlier auxiliary reports or confirm publication of a new generation. A worker waiting to execute stops after acquiring the analysis lock if shutdown was requested. After the commit boundary, the progress callback still runs, but its false return does not interrupt finalization."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/analyze_project.json b/contextor/mcp/docs/analyze_project.json
index 1448f73..b75402b 100644
--- a/contextor/mcp/docs/analyze_project.json
+++ b/contextor/mcp/docs/analyze_project.json
@@ -11,7 +11,8 @@
   "behavior": [
     "After the durable committed snapshot is saved, FULL publication submits the exact state_id and revision to the existing LIVE mutation queue with a deterministic generation idempotency key. The service acknowledges admission before loading the snapshot; its existing mutation worker performs committed-snapshot validation and installation. The analysis job may complete while publication remains pending_verification. The original synchronous publish API remains available to other consumers.",
     "1. Starts global architectural analysis asynchronously/non-blocking and immediately returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request is rejected with status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, completion, and coverage metrics are read through get_analysis_status.\n4. Tool does not require the LLM to poll source files directly.\n5. Initial queued acceptance is durably persisted before the worker starts. After acceptance, running, progress, and terminal job-metadata persistence are best-effort observability updates; failure to persist those updates does not abort an otherwise valid repository analysis. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates.",
-    "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false."
+    "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false.",
+    "Cancellation before the commit boundary is a terminal cancelled job, not an analysis failure. It does not roll back earlier auxiliary reports or confirm publication of a new generation. A worker waiting to execute stops after acquiring the analysis lock if shutdown was requested. After the commit boundary, the progress callback still runs, but its false return does not interrupt finalization."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/analyze_single_file.json b/contextor/mcp/docs/analyze_single_file.json
index 1bbbd48..1812427 100644
--- a/contextor/mcp/docs/analyze_single_file.json
+++ b/contextor/mcp/docs/analyze_single_file.json
@@ -11,7 +11,8 @@
   ],
   "behavior": [
     "1. Starts deep analysis for a single Python file asynchronously and returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Deep analysis semantics match existing single-file analysis implementation.\n4. Progress, status, and completion are polled through get_analysis_status.\n5. Tool triggers architectural analysis and does not replace bounded implementation retrieval (get_symbol_implementation) or textual search (search_source). If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates.",
-    "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false."
+    "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false.",
+    "Cancellation before the commit boundary is a terminal cancelled job, not an analysis failure. It does not roll back earlier auxiliary reports or confirm publication of a new generation. A worker waiting to execute stops after acquiring the analysis lock if shutdown was requested. After the commit boundary, the progress callback still runs, but its false return does not interrupt finalization."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/get_analysis_status.json b/contextor/mcp/docs/get_analysis_status.json
index c3b39b6..f62dbbc 100644
--- a/contextor/mcp/docs/get_analysis_status.json
+++ b/contextor/mcp/docs/get_analysis_status.json
@@ -11,7 +11,8 @@
     "allow_large_output (boolean, optional, default false): override to approve emission of outputs exceeding the 15 KiB warning threshold."
   ],
   "behavior": [
-    "Returns durable status for a specified or latest analysis job without any cardinality hard limit.\nThe source field is 'mcp' for MCP jobs (including historical records without source) or 'desktop' for Desktop FULL records. Desktop FULL is recorded after the complete coordinator call; failed calls expose null publication fields because publication cannot be inferred. Desktop FULL runs before this registration change are not reconstructed.\nResolution & ambiguity:\n1. Explicit job_id: returns the exact requested durable job without enumerating active jobs; missing jobs return status='not_found'.\n2. Omitted job_id: enumerates persisted queued/running jobs. When multiple active jobs exist, returns read-only status='ambiguous_job' with job_id=null, repo_path, active_job_count, bounded active_jobs list (max 5 candidates ordered newest mtime first, tie-broken by ascending job_id, each containing job_id, operation, target, status, created_at, updated_at), truncated boolean flag, and guidance message to repeat with one listed job_id.\n3. One active job is preferred; with no active jobs, the latest durable record from either source is selected by file modification time.\nOutput <= 15 KiB (15360 UTF-8 bytes) returns the status payload normally.\nWhen output > 15 KiB with ``allow_large_output=false``, oversized status responses automatically single-shot reduce ``skipped_files`` evidence to the largest prefix fitting within 15360 UTF-8 bytes (adding top-level ``_output.auto_bounded=true``, ``bounded_collection='skipped_files'``, and ``returned_count``); scalar job metadata and progress state are never truncated. If minimal status with zero skipped files still exceeds 15360 bytes, ``status: 'confirmation_required'`` is returned.\nPassing ``allow_large_output=true`` returns the complete lossless status response without auto-bounding.\nFor running jobs, note that status and progress may advance between preflight and retry."
+    "Returns durable status for a specified or latest analysis job without any cardinality hard limit.\nThe source field is 'mcp' for MCP jobs (including historical records without source) or 'desktop' for Desktop FULL records. Desktop FULL is recorded after the complete coordinator call; failed calls expose null publication fields because publication cannot be inferred. Desktop FULL runs before this registration change are not reconstructed.\nResolution & ambiguity:\n1. Explicit job_id: returns the exact requested durable job without enumerating active jobs; missing jobs return status='not_found'.\n2. Omitted job_id: enumerates persisted queued/running jobs. When multiple active jobs exist, returns read-only status='ambiguous_job' with job_id=null, repo_path, active_job_count, bounded active_jobs list (max 5 candidates ordered newest mtime first, tie-broken by ascending job_id, each containing job_id, operation, target, status, created_at, updated_at), truncated boolean flag, and guidance message to repeat with one listed job_id.\n3. One active job is preferred; with no active jobs, the latest durable record from either source is selected by file modification time.\nOutput <= 15 KiB (15360 UTF-8 bytes) returns the status payload normally.\nWhen output > 15 KiB with ``allow_large_output=false``, oversized status responses automatically single-shot reduce ``skipped_files`` evidence to the largest prefix fitting within 15360 UTF-8 bytes (adding top-level ``_output.auto_bounded=true``, ``bounded_collection='skipped_files'``, and ``returned_count``); scalar job metadata and progress state are never truncated. If minimal status with zero skipped files still exceeds 15360 bytes, ``status: 'confirmation_required'`` is returned.\nPassing ``allow_large_output=true`` returns the complete lossless status response without auto-bounding.\nFor running jobs, note that status and progress may advance between preflight and retry.",
+    "Cancelled is a terminal analysis-job status for cancellation before the commit boundary, not an analysis failure. It does not roll back earlier auxiliary writes and does not confirm publication of a new generation. A worker waiting to execute stops after acquiring the analysis lock if shutdown was requested. After the commit boundary, progress callbacks still run, but a false return does not interrupt finalization. The historical success contract is unchanged."
   ],
   "freshness": [
     "For an explicit completed job with live_publish_status=pending_verification and saved publication correlation, this read-only tool reconnects to the existing verified LIVE authority with endpoint reconciliation disabled and verifies service instance and process start identity. If the mutation job ID was lost, it verifies the canonical generation key against the authority repository identity and performs a read-only lookup in the existing mutation coordinator. A recovered job ID is durably saved; only its exact receipt can resolve publication status. It never submits a publication, update, or FULL analysis.",
@@ -20,7 +21,7 @@
     "Where diagnostics_summary.cycles is exposed, its count is the number of unique normalized DFS back-edge paths after rotational deduplication, not the SCC count, cyclic-module count, cyclic-edge count, runtime failure count, or exhaustive number of simple cycles. The additive soft_dependent_potential_cycles field describes cyclic SCCs in the restricted hard/soft union graph with internal soft-only edges; it does not prove CPython execution. Its count is unavailable rather than zero when graph authority is insufficient. diagnostics_attention_required can include this independent potential-cycle signal."
   ],
   "errors": [
-    "Explicit ``job_id`` bypasses active job ambiguity detection. When ``job_id`` is omitted and multiple active jobs exist, ``status: 'ambiguous_job'`` is returned.\nTerminal states are ``completed``, ``failed`` and ``interrupted``. A job\nleft running by a previous MCP server process is marked ``interrupted``\nrather than remaining permanently ambiguous. A queued/running job owned by the current MCP process is also reconciled to `interrupted` with `error='worker_not_active'` when its in-memory worker is no longer alive. If persistence of the reconciled interrupted state fails, the current call still returns the interrupted state and reports the persistence failure in `message` instead of returning stale queued/running status. Analyze admission reuses a live job only when operation, target, and the ordered additional exclusion sequence match (null and empty are equivalent); a different request or an unreadable or inconsistent active record returns rejected with reason='another_analysis_active' and active_job_id instead of starting another worker. A worker-start exception rolls back in-memory registration, attempts a failed durable record on a best-effort basis, and propagates the original exception.",
+    "Explicit ``job_id`` bypasses active job ambiguity detection. When ``job_id`` is omitted and multiple active jobs exist, ``status: 'ambiguous_job'`` is returned.\nTerminal states are ``completed``, ``failed``, ``interrupted`` and ``cancelled``. A job\nleft running by a previous MCP server process is marked ``interrupted``\nrather than remaining permanently ambiguous. A queued/running job owned by the current MCP process is also reconciled to `interrupted` with `error='worker_not_active'` when its in-memory worker is no longer alive. If persistence of the reconciled interrupted state fails, the current call still returns the interrupted state and reports the persistence failure in `message` instead of returning stale queued/running status. Analyze admission reuses a live job only when operation, target, and the ordered additional exclusion sequence match (null and empty are equivalent); a different request or an unreadable or inconsistent active record returns rejected with reason='another_analysis_active' and active_job_id instead of starting another worker. A worker-start exception rolls back in-memory registration, attempts a failed durable record on a best-effort basis, and propagates the original exception.",
     "A completed global project job includes ``analysis_coverage`` when its\nindexer finished: ``skipped_python_files`` reports files that could not be\nstatically analyzed, their parser/read reason, structured ``line_number``\nand ``column_number`` when parser coordinates exist, and\n``syntax_error_count``.\n``max_skipped_files`` bounds returned entries (default 10); pass ``None``\nfor every skipped file. ``total`` and ``truncated`` make the coverage gap\nexplicit. Layer and single-file jobs do not claim global coverage."
   ],
 
diff --git a/contextor/mcp/query_helpers.py b/contextor/mcp/query_helpers.py
index 7d706ae..abdd2e5 100644
--- a/contextor/mcp/query_helpers.py
+++ b/contextor/mcp/query_helpers.py
@@ -619,7 +619,9 @@ def build_state_freshness(
             )
     else:
         latest_job = analysis_jobs._latest_analysis_job(root_path)
-        if latest_job and latest_job.get("status") in {"interrupted", "failed"}:
+        if latest_job and latest_job.get("status") in {
+            "interrupted", "failed", "cancelled"
+        }:
             if latest_job.get("live_publish_status") != "success":
                 rev_str = f"revision {canonical_revision}" if canonical_revision is not None else "an earlier snapshot"
                 advisory_warning = f"The last analysis job was {latest_job.get('status')}. Canonical state reflects {rev_str}."
diff --git a/tests/mcp/tools/test_analysis_status_concurrency.py b/tests/mcp/tools/test_analysis_status_concurrency.py
index 8df86be..d74955e 100644
--- a/tests/mcp/tools/test_analysis_status_concurrency.py
+++ b/tests/mcp/tools/test_analysis_status_concurrency.py
@@ -240,6 +240,74 @@ def test_analysis_admission__shutdown_rejects_reuse(held_analysis_worker, monkey
     assert not task.is_alive()
 
 
+@pytest.mark.parametrize("operation", ["project", "layer", "single_file"])
+def test_analysis_execution__cancellation_is_terminal(tmp_path, monkeypatch, operation):
+    from contextor.core.errors import AnalysisCancelled
+
+    async def worker(*args, **kwargs):
+        raise AnalysisCancelled("Cancelled before commit.")
+
+    monkeypatch.setattr(analysis_jobs, "_run_analysis_worker", worker)
+
+    target = None
+    if operation == "layer":
+        target = tmp_path / "pkg"
+    elif operation == "single_file":
+        target = tmp_path / "module.py"
+
+    with analysis_jobs._analysis_job_lock:
+        accepted = analysis_jobs._start_analysis_job(operation, tmp_path, target)
+        job_id = accepted["job_id"]
+        task = analysis_jobs._analysis_tasks[job_id]
+
+    task.join(timeout=5)
+    assert not task.is_alive()
+
+    record = analysis_jobs._read_analysis_job(tmp_path, job_id)
+
+    assert record["status"] == "cancelled"
+    assert record["completed_at"] is not None
+    assert record["error"] is None
+    assert record["message"] == "Cancelled before commit."
+    assert record["live_publish_status"] == (
+        "not_attempted" if operation == "project" else "not_applicable"
+    )
+    assert analysis_jobs._active_analysis_jobs(tmp_path) == []
+
+    result = json.loads(get_analysis_status(str(tmp_path), job_id=job_id))
+    assert result["status"] == "cancelled"
+    assert result["error"] is None
+
+    with analysis_jobs._analysis_job_lock:
+        assert job_id not in analysis_jobs._analysis_tasks
+        assert job_id not in analysis_jobs._analysis_requests
+        assert str(tmp_path) not in analysis_jobs._analysis_jobs_by_repo
+
+
+@pytest.mark.parametrize("operation", ["project", "layer", "single_file"])
+def test_analysis_worker__shutdown_prevents_execution(tmp_path, monkeypatch, operation):
+    from contextor.core.errors import AnalysisCancelled
+
+    shutdown = threading.Event()
+    shutdown.set()
+    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)
+
+    def unexpected_execution(*args, **kwargs):
+        pytest.fail("Analysis executed after shutdown.")
+
+    monkeypatch.setattr(analysis_jobs, "run_full_analysis_exclusive", unexpected_execution)
+    monkeypatch.setattr(analysis_jobs.ContextorFacade, "analyze_layer", unexpected_execution)
+    monkeypatch.setattr(analysis_jobs.ContextorFacade, "analyze_single_file", unexpected_execution)
+    monkeypatch.setattr(analysis_jobs, "_mcp_cache_root", unexpected_execution)
+
+    with pytest.raises(AnalysisCancelled):
+        asyncio.run(
+            analysis_jobs._run_analysis_worker(
+                operation, tmp_path, target=tmp_path / "target"
+            )
+        )
+
+
 def _create_job(
     root: Path,
     job_id_suffix: int,
diff --git a/tests/test_full_analysis_coordination.py b/tests/test_full_analysis_coordination.py
index f23dd7e..e53bf55 100644
--- a/tests/test_full_analysis_coordination.py
+++ b/tests/test_full_analysis_coordination.py
@@ -194,14 +194,16 @@ def test_acyclic_lease_import_contract():
     assert "contextor.core.analysis.full_analysis_lease" in imported_modules(coordinator)
     assert str(inspect.signature(facade.ContextorFacade.analyze_layer)) == (
         "(root_dir: str, layer_dir: str, log=None, progress_callback=None, "
-        "additional_excludes: list[str] | None = None) -> str"
+        "additional_excludes: list[str] | None = None, *, "
+        "is_cancelled: collections.abc.Callable[[], bool] | None = None) -> str"
     )
     assert str(inspect.signature(facade.ContextorFacade.analyze_single_file)).replace(
         "typing.Any", "Any"
     ) == (
         "(file_path: str, repo_root: str, log=None, progress_callback=None, "
         "additional_excludes: list[str] | None = None, "
-        "publication_result: dict[str, Any] | None = None) -> str"
+        "publication_result: dict[str, Any] | None = None, *, "
+        "is_cancelled: collections.abc.Callable[[], bool] | None = None) -> str"
     )
 
 
diff --git a/tests/test_mcp_child_process_cleanup.py b/tests/test_mcp_child_process_cleanup.py
index f832878..4a0d465 100644
--- a/tests/test_mcp_child_process_cleanup.py
+++ b/tests/test_mcp_child_process_cleanup.py
@@ -69,6 +69,8 @@ def test_analysis_worker_preserves_preconfigured_server_registry(
         log=None,
         progress_callback=None,
         additional_excludes=None,
+        *,
+        is_cancelled=None,
     ):
         seen.append(
             os.environ.get(
```
