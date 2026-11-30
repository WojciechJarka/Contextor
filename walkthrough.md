# A04–A06-FINAL-I1 — DIRECT_EVIDENCE

## Findings and evidence

- `tests/mcp/tools/test_analysis_status_concurrency.py:391-511`: nowy test uruchamia dwa zadania `layer` przez rzeczywiste `_start_analysis_job`, `_run_analysis_worker` i `_execute_analysis_job`. Nie zastępuje tych symboli ani `_analysis_execution`, funkcji shutdownu, trwałego odczytu/zapisu lub publicznego odczytu statusu. Zastępuje wyłącznie `ContextorFacade.analyze_layer`; dlatego nie dowodzi wykonania rzeczywistej analizy warstwy.
- `contextor/mcp/analysis_jobs.py:36-59`: `_analysis_execution` pozwala na jeden aktywny przebieg, oczekuje przez `Condition.wait_for`, sprawdza shutdown po obudzeniu i zgłasza `AnalysisCancelled` przed wejściem do analizy. Wrapper testu sygnalizuje wejście w `Condition.wait`, po czym wywołuje oryginalną metodę.
- `contextor/mcp/analysis_jobs.py:66-93`: `request_analysis_shutdown` ustawia event i budzi oczekujących; `timeout=0` nie oczekuje na zakończenie aktywnego workera.
- `contextor/mcp/analysis_jobs.py:473-508`: `_execute_analysis_job` zapisuje terminalny `cancelled` z `completed_at` i `error=None`, a w `finally` usuwa rejestry zadania pod `_analysis_job_lock`.
- Test potwierdza, że drugi worker kończy się jako `cancelled` w trwałym rekordzie i `get_analysis_status`, gdy pierwszy worker nadal działa; po zwolnieniu pierwszego potwierdza `completed` i wyczyszczenie rejestrów.

## Test results

- `tests/mcp/tools/test_analysis_status_concurrency.py::test_analysis_shutdown__waiting_job_is_cancelled_before_active_job_finishes`: **1 passed**, 2 zewnętrzne ostrzeżenia AuthlibDeprecationWarning.
- `tests/mcp/tools/test_analysis_status_concurrency.py`: **86 passed**, te same 2 ostrzeżenia.
- `git diff --check -- tests/mcp/tools/test_analysis_status_concurrency.py`: bez błędów.

## Classification and limits

- `DIRECT_EVIDENCE`: kod testu i wynik uruchomienia powyżej.
- `CODE_PATH_PROVED`: rzeczywiste przyjęcie obu zadań, oczekiwanie drugiego workera, shutdown, terminalny zapis i odczyt statusu oraz usunięcie wpisów.
- `UNKNOWN`: zachowanie rzeczywistego `ContextorFacade.analyze_layer` pod shutdownem; test celowo używa kontrolowanego zastępstwa tej funkcji.

## Files changed

FILES_CHANGED:
- `tests/mcp/tools/test_analysis_status_concurrency.py`

`walkthrough.md` jest wyłącznie raportem bieżącego zadania.

## FULL_DIFFS / ACTUAL_DIFF

```diff
diff --git a/tests/mcp/tools/test_analysis_status_concurrency.py b/tests/mcp/tools/test_analysis_status_concurrency.py
index fd32636..c7344d8 100644
--- a/tests/mcp/tools/test_analysis_status_concurrency.py
+++ b/tests/mcp/tools/test_analysis_status_concurrency.py
@@ -388,6 +388,128 @@ def test_analysis_execution__shutdown_wakes_waiter(monkeypatch):
     assert not analysis_jobs._analysis_execution_active
 
 
+def test_analysis_shutdown__waiting_job_is_cancelled_before_active_job_finishes(
+    tmp_path, monkeypatch, isolated_dirs
+):
+    shutdown = threading.Event()
+    entered = threading.Event()
+    release = threading.Event()
+    waiting = threading.Event()
+    calls = []
+
+    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)
+
+    first_root = tmp_path / "first_repo"
+    second_root = tmp_path / "second_repo"
+    first_target = first_root / "pkg"
+    second_target = second_root / "pkg"
+    first_target.mkdir(parents=True)
+    second_target.mkdir(parents=True)
+
+    original_wait = analysis_jobs._analysis_lock.wait
+
+    def observed_wait(*args, **kwargs):
+        waiting.set()
+        return original_wait(*args, **kwargs)
+
+    monkeypatch.setattr(analysis_jobs._analysis_lock, "wait", observed_wait)
+
+    def held_layer_analysis(
+        root_dir,
+        layer_dir,
+        log=None,
+        progress_callback=None,
+        additional_excludes=None,
+        *,
+        is_cancelled=None,
+    ):
+        calls.append((root_dir, layer_dir))
+        entered.set()
+        if not release.wait(timeout=10):
+            raise RuntimeError("Test did not release active analysis.")
+        return str(Path(root_dir) / "report.json")
+
+    monkeypatch.setattr(
+        analysis_jobs.ContextorFacade,
+        "analyze_layer",
+        staticmethod(held_layer_analysis),
+    )
+
+    tasks = []
+    try:
+        with analysis_jobs._analysis_job_lock:
+            first = analysis_jobs._start_analysis_job(
+                "layer", first_root, first_target
+            )
+            first_id = first["job_id"]
+            first_task = analysis_jobs._analysis_tasks[first_id]
+            tasks.append(first_task)
+
+        assert entered.wait(timeout=5)
+
+        with analysis_jobs._analysis_job_lock:
+            second = analysis_jobs._start_analysis_job(
+                "layer", second_root, second_target
+            )
+            second_id = second["job_id"]
+            second_task = analysis_jobs._analysis_tasks[second_id]
+            tasks.append(second_task)
+
+        assert first_id != second_id
+        assert waiting.wait(timeout=5)
+        assert len(calls) == 1
+
+        analysis_jobs.request_analysis_shutdown(timeout=0)
+        second_task.join(timeout=5)
+
+        assert not second_task.is_alive()
+        assert first_task.is_alive()
+        assert not release.is_set()
+        assert calls == [(str(first_root), str(first_target))]
+
+        second_record = analysis_jobs._read_analysis_job(second_root, second_id)
+        assert second_record["status"] == "cancelled"
+        assert second_record["completed_at"] is not None
+        assert second_record["error"] is None
+        assert second_record["live_publish_status"] == "not_applicable"
+
+        second_status = json.loads(
+            get_analysis_status(str(second_root), job_id=second_id)
+        )
+        assert second_status["status"] == "cancelled"
+
+        with analysis_jobs._analysis_job_lock:
+            assert second_id not in analysis_jobs._analysis_tasks
+            assert second_id not in analysis_jobs._analysis_requests
+            assert str(second_root) not in analysis_jobs._analysis_jobs_by_repo
+            assert analysis_jobs._analysis_tasks[first_id] is first_task
+            assert first_id in analysis_jobs._analysis_requests
+            assert analysis_jobs._analysis_jobs_by_repo[str(first_root)] == first_id
+
+        with analysis_jobs._analysis_lock:
+            assert analysis_jobs._analysis_execution_active
+
+        release.set()
+        first_task.join(timeout=5)
+        assert not first_task.is_alive()
+
+        first_record = analysis_jobs._read_analysis_job(first_root, first_id)
+        assert first_record["status"] == "completed"
+        assert first_record["error"] is None
+
+        with analysis_jobs._analysis_job_lock:
+            assert first_id not in analysis_jobs._analysis_tasks
+            assert first_id not in analysis_jobs._analysis_requests
+            assert str(first_root) not in analysis_jobs._analysis_jobs_by_repo
+
+        with analysis_jobs._analysis_lock:
+            assert not analysis_jobs._analysis_execution_active
+    finally:
+        release.set()
+        for task in tasks:
+            task.join(timeout=5)
+
+
 def test_analysis_execution__exception_releases_execution(monkeypatch):
     monkeypatch.setattr(
         analysis_jobs, "_analysis_shutdown_event", threading.Event()
```
