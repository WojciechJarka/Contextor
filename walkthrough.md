# A06-I1 — DIRECT_EVIDENCE

## Findings / actions

Przed patchem `request_analysis_shutdown` ustawiał event przed wejściem w `_analysis_job_lock` (`contextor/mcp/analysis_jobs.py:38-44`), a `_start_analysis_job` wchodził w ten sam zamek przed odczytem aktywnego zadania (`:464-475`). Zmiana umieszcza ustawienie eventu i snapshot workerów w jednej sekcji zamka oraz odmawia każdego przyjęcia pod tym zamkiem, gdy event jest ustawiony. `join` pozostaje poza zamkiem. To porządkuje admission i shutdown: worker zarejestrowany przed ustawieniem eventu jest w snapshot; żądanie po ustawieniu eventu jest odrzucone, także gdy mogłoby zostać użyte ponownie. Kod produkcyjny nie resetuje eventu.

Trzy JSON docs zawierają wskazane zdanie o `rejected/analysis_shutdown_requested/reused=false`. Dodano dwa testy mechanizmowe: odmowa wszystkich operacji bez rekordu/workera oraz odmowa reuse przy żywym workerze po shutdown. Nie zmieniano publicznych sygnatur ani pozostałych mechanizmów wymienionych w zadaniu.

## Test / MCP evidence

Uruchomiono `\.venv\Scripts\python.exe -m pytest -q tests/mcp/tools/test_analysis_status_concurrency.py tests/mcp/tools/test_analysis_trigger_docs.py tests/test_mcp_child_process_cleanup.py`: **86 passed**, exit 0, dwa ostrzeżenia deprecation z FastMCP/Authlib. `git diff --check` dla zmienionych source/docs/test: exit 0.

Contextor MCP `get_symbol_implementation` dla `contextor.mcp.analysis_jobs::request_analysis_shutdown` i `::_start_analysis_job`: `resolved`, kompletne implementacje, `workspace_sync=verified`, canonical revision 17, odpowiednio linie 38–62 i 464–565. To potwierdza synchronizację źródła z kanonicznym stanem dla tego pliku, nie załadowanie nowej implementacji przez uruchomiony proces serwera. Kod serwera MCP wymaga reloadu przed runtime certification; restartu nie wykonano zgodnie z poleceniem.

## Ograniczenia / STOP

**DIRECT_EVIDENCE:** aktualne anchory, testy i MCP freshness. **CODE_PATH_PROVED:** ustawienie eventu i admission są wzajemnie wykluczające przez `_analysis_job_lock`; snapshot jest pobierany pod tym samym zamkiem. **CONTRACT_PROVED:** 86 focused testów i docs. **UNKNOWN:** runtime adoption przez działający backend oraz zachowanie workerów layer/single-file już przyjętych przed shutdown (poza zakresem tej zmiany). Testy nie są dowodem identyfikacji konkretnej wersji kodu w żywym serwerze. Następny etap po `proceduj`.

`FILES_CHANGED` (walkthrough.md jest raportem):

- `contextor/mcp/analysis_jobs.py`
- `contextor/mcp/docs/analyze_project.json`
- `contextor/mcp/docs/analyze_layer.json`
- `contextor/mcp/docs/analyze_single_file.json`
- `tests/mcp/tools/test_analysis_status_concurrency.py`

## ACTUAL_DIFF / FULL_DIFFS

```diff
diff --git a/contextor/mcp/analysis_jobs.py b/contextor/mcp/analysis_jobs.py
index 5bbb002..f3c5713 100644
--- a/contextor/mcp/analysis_jobs.py
+++ b/contextor/mcp/analysis_jobs.py
@@ -39,8 +39,8 @@ def request_analysis_shutdown(
     *,
     timeout: float = 1.5,
 ) -> int:
-    _analysis_shutdown_event.set()
     with _analysis_job_lock:
+        _analysis_shutdown_event.set()
         tasks = tuple(_analysis_tasks.values())
     deadline = time.monotonic() + max(
         0.0,
@@ -471,6 +471,16 @@ def _start_analysis_job(
     request_identity = (operation, target, request_excludes)
     repo_key = str(root)
     with _analysis_job_lock:
+        if _analysis_shutdown_event.is_set():
+            return {
+                "status": "rejected",
+                "reason": "analysis_shutdown_requested",
+                "reused": False,
+                "message": (
+                    "The analysis service is shutting down "
+                    "and cannot accept analysis requests."
+                ),
+            }
         active_id = _analysis_jobs_by_repo.get(repo_key)
         active_task = _analysis_tasks.get(active_id) if active_id else None
         if active_id and active_task is not None and active_task.is_alive():
diff --git a/contextor/mcp/docs/analyze_layer.json b/contextor/mcp/docs/analyze_layer.json
index 76c5a38..584c136 100644
--- a/contextor/mcp/docs/analyze_layer.json
+++ b/contextor/mcp/docs/analyze_layer.json
@@ -10,7 +10,8 @@
     "exclude_paths (array of strings or null, optional, default null): additional exclusions; null preserves existing default behavior."
   ],
   "behavior": [
-    "1. Starts layer-scoped analysis asynchronously and returns job identity and status immediately.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, status, and results are polled through get_analysis_status.\n4. Exclusions are merged with existing configuration for this run only without altering persistent defaults. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates."
+    "1. Starts layer-scoped analysis asynchronously and returns job identity and status immediately.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, status, and results are polled through get_analysis_status.\n4. Exclusions are merged with existing configuration for this run only without altering persistent defaults. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates.",
+    "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/analyze_project.json b/contextor/mcp/docs/analyze_project.json
index 0250bef..1448f73 100644
--- a/contextor/mcp/docs/analyze_project.json
+++ b/contextor/mcp/docs/analyze_project.json
@@ -10,7 +10,8 @@
   ],
   "behavior": [
     "After the durable committed snapshot is saved, FULL publication submits the exact state_id and revision to the existing LIVE mutation queue with a deterministic generation idempotency key. The service acknowledges admission before loading the snapshot; its existing mutation worker performs committed-snapshot validation and installation. The analysis job may complete while publication remains pending_verification. The original synchronous publish API remains available to other consumers.",
-    "1. Starts global architectural analysis asynchronously/non-blocking and immediately returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request is rejected with status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, completion, and coverage metrics are read through get_analysis_status.\n4. Tool does not require the LLM to poll source files directly.\n5. Initial queued acceptance is durably persisted before the worker starts. After acceptance, running, progress, and terminal job-metadata persistence are best-effort observability updates; failure to persist those updates does not abort an otherwise valid repository analysis. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates."
+    "1. Starts global architectural analysis asynchronously/non-blocking and immediately returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request is rejected with status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Progress, completion, and coverage metrics are read through get_analysis_status.\n4. Tool does not require the LLM to poll source files directly.\n5. Initial queued acceptance is durably persisted before the worker starts. After acceptance, running, progress, and terminal job-metadata persistence are best-effort observability updates; failure to persist those updates does not abort an otherwise valid repository analysis. If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates.",
+    "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/docs/analyze_single_file.json b/contextor/mcp/docs/analyze_single_file.json
index fc2d0b4..1bbbd48 100644
--- a/contextor/mcp/docs/analyze_single_file.json
+++ b/contextor/mcp/docs/analyze_single_file.json
@@ -10,7 +10,8 @@
     "exclude_paths (array of strings or null, optional, default null): additional exclusions; null preserves existing default behavior."
   ],
   "behavior": [
-    "1. Starts deep analysis for a single Python file asynchronously and returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Deep analysis semantics match existing single-file analysis implementation.\n4. Progress, status, and completion are polled through get_analysis_status.\n5. Tool triggers architectural analysis and does not replace bounded implementation retrieval (get_symbol_implementation) or textual search (search_source). If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates."
+    "1. Starts deep analysis for a single Python file asynchronously and returns job identity and initial status.\n2. A live job is reused only for the same operation, target, and ordered sequence of additional exclusions; null and an empty exclusion list have the same request identity. A different request returns status='rejected', reason='another_analysis_active', and active_job_id. An unreadable or inconsistent active record does not permit a new job.\n3. Deep analysis semantics match existing single-file analysis implementation.\n4. Progress, status, and completion are polled through get_analysis_status.\n5. Tool triggers architectural analysis and does not replace bounded implementation retrieval (get_symbol_implementation) or textual search (search_source). If worker start raises, in-memory registration is rolled back and a failed record is written on a best-effort basis; the original start exception propagates.",
+    "Once analysis shutdown has been requested, analysis admission rejects new and repeated requests with status='rejected', reason='analysis_shutdown_requested', and reused=false."
   ],
   "freshness": [],
   "errors": [],
diff --git a/tests/mcp/tools/test_analysis_status_concurrency.py b/tests/mcp/tools/test_analysis_status_concurrency.py
index 37a2ec7..8df86be 100644
--- a/tests/mcp/tools/test_analysis_status_concurrency.py
+++ b/tests/mcp/tools/test_analysis_status_concurrency.py
@@ -170,6 +170,76 @@ def test_analysis_admission__worker_completion_clears_request_identity(held_anal
         assert str(root) not in analysis_jobs._analysis_jobs_by_repo
 
 
+def test_analysis_admission__shutdown_rejects_all_operations(tmp_path, monkeypatch):
+    shutdown = threading.Event()
+    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)
+
+    def unexpected_start(*args, **kwargs):
+        pytest.fail("Shutdown admission started a worker.")
+
+    monkeypatch.setattr(threading.Thread, "start", unexpected_start)
+
+    assert analysis_jobs.request_analysis_shutdown() == 0
+    assert shutdown.is_set()
+
+    for operation, target in (
+        ("project", None),
+        ("layer", tmp_path / "pkg"),
+        ("single_file", tmp_path / "module.py"),
+    ):
+        result = analysis_jobs._start_analysis_job(operation, tmp_path, target)
+        assert result["status"] == "rejected"
+        assert result["reason"] == "analysis_shutdown_requested"
+        assert result["reused"] is False
+        assert "job_id" not in result
+
+    assert not analysis_jobs._analysis_job_dir(tmp_path).exists()
+
+    with analysis_jobs._analysis_job_lock:
+        assert str(tmp_path) not in analysis_jobs._analysis_jobs_by_repo
+        assert not analysis_jobs._analysis_tasks
+        assert not analysis_jobs._analysis_requests
+
+
+def test_analysis_admission__shutdown_rejects_reuse(held_analysis_worker, monkeypatch):
+    root, entered, release, calls = held_analysis_worker
+
+    shutdown = threading.Event()
+    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)
+
+    first = analysis_jobs._start_analysis_job("project", root)
+    assert entered.wait(timeout=5)
+
+    job_id = first["job_id"]
+
+    with analysis_jobs._analysis_job_lock:
+        task = analysis_jobs._analysis_tasks[job_id]
+
+    try:
+        assert analysis_jobs.request_analysis_shutdown(timeout=0) == 1
+        assert shutdown.is_set()
+
+        result = analysis_jobs._start_analysis_job("project", root)
+
+        assert result["status"] == "rejected"
+        assert result["reason"] == "analysis_shutdown_requested"
+        assert result["reused"] is False
+        assert len(calls) == 1
+
+        with analysis_jobs._analysis_job_lock:
+            assert analysis_jobs._analysis_tasks[job_id] is task
+            assert analysis_jobs._analysis_jobs_by_repo[str(root)] == job_id
+            assert job_id in analysis_jobs._analysis_requests
+
+        assert len(list(analysis_jobs._analysis_job_dir(root).glob("*.json"))) == 1
+
+    finally:
+        release.set()
+        task.join(timeout=5)
+
+    assert not task.is_alive()
+
+
 def _create_job(
     root: Path,
     job_id_suffix: int,
```
