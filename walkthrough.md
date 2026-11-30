# A06-I3 — DIRECT_EVIDENCE

## Findings / action

Przed zmianą globalny `_analysis_lock = threading.Lock()` (`contextor/mcp/analysis_jobs.py:19`) był trzymany przez cały `_run_analysis_worker`, a shutdown event sprawdzano dopiero po wejściu do `with` (`:241-245` przed zmianą). Worker oczekujący na aktywną analizę nie mógł więc zaobserwować shutdownu przed końcem tej analizy. Jedyny produkcyjny direct user locka był w tym workerze; `tests/test_mcp_split_s2b.py:50,75-88` sprawdza tylko obecność nazwy w module, nie typ locka.

Zastąpiono mutex przez `threading.Condition` i osobny stan `_analysis_execution_active`. `_analysis_execution()` czeka na predykat `shutdown albo brak aktywnej analizy`, po czym albo podnosi `AnalysisCancelled` pod condition, albo ustawia aktywność. Sama analiza i tymczasowa mutacja/przywrócenie env trwają poza wewnętrznym lockiem condition; `finally` resetuje aktywność i budzi pozostałych. `request_analysis_shutdown` ustawia event i pobiera snapshot zadań pod `_analysis_job_lock`, zwalnia go, dopiero potem budzi czekających pod condition. `join` nadal są poza oboma zamkami. Nie zmieniono timeoutów, lease, callbacków, statusów ani publikacji.

**Semantyczne uzasadnienie:** `Condition.wait_for` ponownie ocenia predykat pod tym samym condition lockiem po `notify_all`; event jest ustawiany przed nabyciem condition w shutdown. Czekający worker może zatem wyjść z kolejki wskutek shutdownu bez oczekiwania na `finally` aktywnego workera. Drugi worker nie może ustawić `_analysis_execution_active=True`, dopóki pierwszy go nie wyzeruje pod condition. To zachowuje procesową serializację wszystkich operacji i env, bez trzymania condition locka podczas właściwej pracy. Testy obejmują oba kierunki, wyjątek podczas pracy i stan końcowy.

## Tests / MCP

Uruchomiono `\.venv\Scripts\python.exe -m pytest -q tests/mcp/tools/test_analysis_status_concurrency.py tests/mcp/tools/test_analysis_trigger_docs.py tests/test_mcp_child_process_cleanup.py tests/test_mcp_split_s2b.py`: **99 passed**, exit 0, dwa ostrzeżenia deprecation z FastMCP/Authlib. Trzy nowe testy używają `Event` do obserwacji oczekiwania, budzenia przez shutdown i zwolnienia po wyjątku; brak sleep/pollingu produkcyjnego. `git diff --check` dla zmienionych plików: exit 0.

Contextor MCP `get_symbol_implementation` dla `_analysis_execution`, `request_analysis_shutdown`, `_run_analysis_worker`: `resolved`, `workspace_sync=verified`, canonical revision 31, linie odpowiednio 35–57, 66–92, 261–347. To potwierdza synchronizację źródła kanonicznego dla pliku, nie załadowanie zmienionego kodu przez już uruchomiony serwer MCP. Restartu backendu ani FULL scan nie wykonano.

**DIRECT_EVIDENCE:** aktualny source, testy, MCP freshness. **CODE_PATH_PROVED:** rozdzielenie wewnętrznego condition locka od właściwej pracy i kolejność event → notify; predykat dopuszcza jednego aktywnego wykonawcę. **CONTRACT_PROVED:** focused testy i zaktualizowane JSON docs. **UNKNOWN:** runtime adoption bieżącego procesu MCP; wpływ niestandardowych wyjątków z callbacków poza tym mechanizmem. Do certyfikacji runtime potrzebny reload zmienionego kodu MCP. Następny etap po `proceduj`.

`FILES_CHANGED` (poza walkthrough.md):

- `contextor/mcp/analysis_jobs.py`
- `contextor/mcp/docs/analyze_project.json`
- `contextor/mcp/docs/analyze_layer.json`
- `contextor/mcp/docs/analyze_single_file.json`
- `contextor/mcp/docs/get_analysis_status.json`
- `tests/mcp/tools/test_analysis_status_concurrency.py`

## ACTUAL_DIFF / FULL_DIFFS

```diff
diff --git a/contextor/mcp/analysis_jobs.py b/contextor/mcp/analysis_jobs.py
index 0837b4e..cfebd1d 100644
--- a/contextor/mcp/analysis_jobs.py
+++ b/contextor/mcp/analysis_jobs.py
@@ -1,4 +1,5 @@
 import asyncio
+from contextlib import contextmanager
 import json
 import os
 import sys
@@ -16,7 +17,8 @@ from contextor.mcp.query_helpers import bounded_items
 from contextor.mcp_process_registry import registry_dir
 
 
-_analysis_lock = threading.Lock()
+_analysis_lock = threading.Condition()
+_analysis_execution_active = False
 _analysis_job_lock = threading.RLock()
 _analysis_tasks: dict[str, threading.Thread] = {}
 _analysis_jobs_by_repo: dict[str, str] = {}
@@ -30,6 +32,31 @@ def _analysis_shutdown_requested() -> bool:
     return _analysis_shutdown_event.is_set()
 
 
+@contextmanager
+def _analysis_execution():
+    global _analysis_execution_active
+
+    with _analysis_lock:
+        _analysis_lock.wait_for(
+            lambda: (
+                _analysis_shutdown_requested()
+                or not _analysis_execution_active
+            )
+        )
+
+        if _analysis_shutdown_requested():
+            raise AnalysisCancelled("Analysis cancelled before execution.")
+
+        _analysis_execution_active = True
+
+    try:
+        yield
+    finally:
+        with _analysis_lock:
+            _analysis_execution_active = False
+            _analysis_lock.notify_all()
+
+
 def _analysis_progress_callback(
     *_args,
 ) -> bool:
@@ -43,6 +70,8 @@ def request_analysis_shutdown(
     with _analysis_job_lock:
         _analysis_shutdown_event.set()
         tasks = tuple(_analysis_tasks.values())
+    with _analysis_lock:
+        _analysis_lock.notify_all()
     deadline = time.monotonic() + max(
         0.0,
         timeout,
@@ -239,9 +268,7 @@ async def _run_analysis_worker(
     effective_log = log or _stderr_log
 
     def run() -> dict:
-        with _analysis_lock:
-            if _analysis_shutdown_requested():
-                raise AnalysisCancelled("Analysis cancelled before execution.")
+        with _analysis_execution():
             previous_cache = os.environ.get("CONTEXTOR_CACHE_DIR")
             previous_registry = os.environ.get("CONTEXTOR_MCP_PROCESS_REGISTRY")
             os.environ["CONTEXTOR_CACHE_DIR"] = str(_mcp_cache_root(root))
diff --git a/contextor/mcp/docs/analyze_layer.json b/contextor/mcp/docs/analyze_layer.json
index d29182f..4f25665 100644
--- a/contextor/mcp/docs/analyze_layer.json
+++ b/contextor/mcp/docs/analyze_layer.json
@@ -12,7 +12,7 @@
   "behavior": [
     "1. Starts layer-scoped analysis asynchronously and returns job identity and status immediately.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, status, and results are polled through get_analysis_status.\n4. Exclusions are merged with existing configuration for this run only without altering persistent defaults. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates.",
     "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false.",
-    "Cancellation before the commit boundary is a terminal cancelled job, not an analysis failure. It does not roll back earlier auxiliary reports or confirm publication of a new generation. A worker waiting to execute stops after acquiring the analysis lock if shutdown was requested. After the commit boundary, the progress callback still runs, but its false return does not interrupt finalization."
+    "Cancellation before the commit boundary is a terminal cancelled job, not an analysis failure. It does not roll back earlier auxiliary reports or confirm publication of a new generation. Shutdown wakes workers waiting for serialized analysis execution. Waiting workers are cancelled without entering the analysis operation or waiting for the active analysis to finish. After the commit boundary, the progress callback still runs, but its false return does not interrupt finalization."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/analyze_project.json b/contextor/mcp/docs/analyze_project.json
index b75402b..e258130 100644
--- a/contextor/mcp/docs/analyze_project.json
+++ b/contextor/mcp/docs/analyze_project.json
@@ -12,7 +12,7 @@
     "After the durable committed snapshot is saved, FULL publication submits the exact state_id and revision to the existing LIVE mutation queue with a deterministic generation idempotency key. The service acknowledges admission before loading the snapshot; its existing mutation worker performs committed-snapshot validation and installation. The analysis job may complete while publication remains pending_verification. The original synchronous publish API remains available to other consumers.",
     "1. Starts global architectural analysis asynchronously/non-blocking and immediately returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request is rejected with status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, completion, and coverage metrics are read through get_analysis_status.\n4. Tool does not require the LLM to poll source files directly.\n5. Initial queued acceptance is durably persisted before the worker starts. After acceptance, running, progress, and terminal job-metadata persistence are best-effort observability updates; failure to persist those updates does not abort an otherwise valid repository analysis. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates.",
     "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false.",
-    "Cancellation before the commit boundary is a terminal cancelled job, not an analysis failure. It does not roll back earlier auxiliary reports or confirm publication of a new generation. A worker waiting to execute stops after acquiring the analysis lock if shutdown was requested. After the commit boundary, the progress callback still runs, but its false return does not interrupt finalization."
+    "Cancellation before the commit boundary is a terminal cancelled job, not an analysis failure. It does not roll back earlier auxiliary reports or confirm publication of a new generation. Shutdown wakes workers waiting for serialized analysis execution. Waiting workers are cancelled without entering the analysis operation or waiting for the active analysis to finish. After the commit boundary, the progress callback still runs, but its false return does not interrupt finalization."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/analyze_single_file.json b/contextor/mcp/docs/analyze_single_file.json
index 1812427..8d53c1a 100644
--- a/contextor/mcp/docs/analyze_single_file.json
+++ b/contextor/mcp/docs/analyze_single_file.json
@@ -12,7 +12,7 @@
   "behavior": [
     "1. Starts deep analysis for a single Python file asynchronously and returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Deep analysis semantics match existing single-file analysis implementation.\n4. Progress, status, and completion are polled through get_analysis_status.\n5. Tool triggers architectural analysis and does not replace bounded implementation retrieval (get_symbol_implementation) or textual search (search_source). If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates.",
     "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false.",
-    "Cancellation before the commit boundary is a terminal cancelled job, not an analysis failure. It does not roll back earlier auxiliary reports or confirm publication of a new generation. A worker waiting to execute stops after acquiring the analysis lock if shutdown was requested. After the commit boundary, the progress callback still runs, but its false return does not interrupt finalization."
+    "Cancellation before the commit boundary is a terminal cancelled job, not an analysis failure. It does not roll back earlier auxiliary reports or confirm publication of a new generation. Shutdown wakes workers waiting for serialized analysis execution. Waiting workers are cancelled without entering the analysis operation or waiting for the active analysis to finish. After the commit boundary, the progress callback still runs, but its false return does not interrupt finalization."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/get_analysis_status.json b/contextor/mcp/docs/get_analysis_status.json
index f62dbbc..a926c4a 100644
--- a/contextor/mcp/docs/get_analysis_status.json
+++ b/contextor/mcp/docs/get_analysis_status.json
@@ -12,7 +12,7 @@
   ],
   "behavior": [
     "Returns durable status for a specified or latest analysis job without any cardinality hard limit.\nThe source field is 'mcp' for MCP jobs (including historical records without source) or 'desktop' for Desktop FULL records. Desktop FULL is recorded after the complete coordinator call; failed calls expose null publication fields because publication cannot be inferred. Desktop FULL runs before this registration change are not reconstructed.\nResolution & ambiguity:\n1. Explicit job_id: returns the exact requested durable job without enumerating active jobs; missing jobs return status='not_found'.\n2. Omitted job_id: enumerates persisted queued/running jobs. When multiple active jobs exist, returns read-only status='ambiguous_job' with job_id=null, repo_path, active_job_count, bounded active_jobs list (max 5 candidates ordered newest mtime first, tie-broken by ascending job_id, each containing job_id, operation, target, status, created_at, updated_at), truncated boolean flag, and guidance message to repeat with one listed job_id.\n3. One active job is preferred; with no active jobs, the latest durable record from either source is selected by file modification time.\nOutput <= 15 KiB (15360 UTF-8 bytes) returns the status payload normally.\nWhen output > 15 KiB with ``allow_large_output=false``, oversized status responses automatically single-shot reduce ``skipped_files`` evidence to the largest prefix fitting within 15360 UTF-8 bytes (adding top-level ``_output.auto_bounded=true``, ``bounded_collection='skipped_files'``, and ``returned_count``); scalar job metadata and progress state are never truncated. If minimal status with zero skipped files still exceeds 15360 bytes, ``status: 'confirmation_required'`` is returned.\nPassing ``allow_large_output=true`` returns the complete lossless status response without auto-bounding.\nFor running jobs, note that status and progress may advance between preflight and retry.",
-    "Cancelled is a terminal analysis-job status for cancellation before the commit boundary, not an analysis failure. It does not roll back earlier auxiliary writes and does not confirm publication of a new generation. A worker waiting to execute stops after acquiring the analysis lock if shutdown was requested. After the commit boundary, progress callbacks still run, but a false return does not interrupt finalization. The historical success contract is unchanged."
+    "Cancelled is a terminal analysis-job status for cancellation before the commit boundary, not an analysis failure. It does not roll back earlier auxiliary writes and does not confirm publication of a new generation. Shutdown wakes workers waiting for serialized analysis execution. Waiting workers are cancelled without entering the analysis operation or waiting for the active analysis to finish. After the commit boundary, progress callbacks still run, but a false return does not interrupt finalization. The historical success contract is unchanged."
   ],
   "freshness": [
     "For an explicit completed job with live_publish_status=pending_verification and saved publication correlation, this read-only tool reconnects to the existing verified LIVE authority with endpoint reconciliation disabled and verifies service instance and process start identity. If the mutation job ID was lost, it verifies the canonical generation key against the authority repository identity and performs a read-only lookup in the existing mutation coordinator. A recovered job ID is durably saved; only its exact receipt can resolve publication status. It never submits a publication, update, or FULL analysis.",
diff --git a/tests/mcp/tools/test_analysis_status_concurrency.py b/tests/mcp/tools/test_analysis_status_concurrency.py
index d74955e..fd32636 100644
--- a/tests/mcp/tools/test_analysis_status_concurrency.py
+++ b/tests/mcp/tools/test_analysis_status_concurrency.py
@@ -308,6 +308,105 @@ def test_analysis_worker__shutdown_prevents_execution(tmp_path, monkeypatch, ope
         )
 
 
+def test_analysis_execution__serializes_workers(monkeypatch):
+    shutdown = threading.Event()
+    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)
+
+    waiting = threading.Event()
+    entered = threading.Event()
+    original_wait = analysis_jobs._analysis_lock.wait
+
+    def observed_wait(*args, **kwargs):
+        waiting.set()
+        return original_wait(*args, **kwargs)
+
+    monkeypatch.setattr(analysis_jobs._analysis_lock, "wait", observed_wait)
+
+    def worker():
+        with analysis_jobs._analysis_execution():
+            entered.set()
+
+    task = threading.Thread(target=worker, daemon=True)
+
+    try:
+        with analysis_jobs._analysis_execution():
+            task.start()
+            assert waiting.wait(timeout=5)
+            assert not entered.is_set()
+    finally:
+        task.join(timeout=5)
+
+    assert not task.is_alive()
+    assert entered.is_set()
+    assert not analysis_jobs._analysis_execution_active
+
+
+def test_analysis_execution__shutdown_wakes_waiter(monkeypatch):
+    from contextor.core.errors import AnalysisCancelled
+
+    shutdown = threading.Event()
+    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)
+
+    waiting = threading.Event()
+    entered = threading.Event()
+    cancelled = threading.Event()
+
+    original_wait = analysis_jobs._analysis_lock.wait
+
+    def observed_wait(*args, **kwargs):
+        waiting.set()
+        return original_wait(*args, **kwargs)
+
+    monkeypatch.setattr(analysis_jobs._analysis_lock, "wait", observed_wait)
+
+    def worker():
+        try:
+            with analysis_jobs._analysis_execution():
+                entered.set()
+        except AnalysisCancelled:
+            cancelled.set()
+
+    task = threading.Thread(target=worker, daemon=True)
+
+    try:
+        with analysis_jobs._analysis_execution():
+            task.start()
+            assert waiting.wait(timeout=5)
+
+            analysis_jobs.request_analysis_shutdown(timeout=0)
+
+            task.join(timeout=5)
+
+            assert not task.is_alive()
+            assert cancelled.is_set()
+            assert not entered.is_set()
+
+            assert analysis_jobs._analysis_execution_active
+    finally:
+        task.join(timeout=5)
+
+    assert not analysis_jobs._analysis_execution_active
+
+
+def test_analysis_execution__exception_releases_execution(monkeypatch):
+    monkeypatch.setattr(
+        analysis_jobs, "_analysis_shutdown_event", threading.Event()
+    )
+
+    with pytest.raises(RuntimeError, match="execution failed"):
+        with analysis_jobs._analysis_execution():
+            raise RuntimeError("execution failed")
+
+    with analysis_jobs._analysis_lock:
+        assert not analysis_jobs._analysis_execution_active
+
+    with analysis_jobs._analysis_execution():
+        with analysis_jobs._analysis_lock:
+            assert analysis_jobs._analysis_execution_active
+
+    assert not analysis_jobs._analysis_execution_active
+
+
 def _create_job(
     root: Path,
     job_id_suffix: int,
```
