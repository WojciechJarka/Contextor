# A01–A03-I2 — DIRECT_EVIDENCE

## Findings / action

`tests/mcp/tools/test_analysis_status_concurrency.py:154-162` miał odczyt `_analysis_tasks[job_id]` po `release.set()`. Worker mógł w tym czasie zakończyć `finally` i usunąć wpis. Zmieniono wyłącznie wskazany test: referencja do wątku jest pobierana pod `_analysis_job_lock` przed zwolnieniem workera; po `join` test sprawdza koniec wątku i brak wpisów we wszystkich trzech rejestrach pod tym samym zamkiem. Brak zmian produkcyjnych i innych testów.

## Test / result

`\.venv\Scripts\python.exe -m pytest -q tests/mcp/tools/test_analysis_status_concurrency.py::test_analysis_admission__worker_completion_clears_request_identity` — **1 passed**, exit 0, 2 ostrzeżenia deprecation z zależności FastMCP/Authlib. Nie uruchamiano pozostałych testów. Następny etap: STOP; czekam na `proceduj`.

`FILES_CHANGED`: `tests/mcp/tools/test_analysis_status_concurrency.py`.

## ACTUAL_DIFF / FULL_DIFF

```diff
diff --git a/tests/mcp/tools/test_analysis_status_concurrency.py b/tests/mcp/tools/test_analysis_status_concurrency.py
index e6e9991..37a2ec7 100644
--- a/tests/mcp/tools/test_analysis_status_concurrency.py
+++ b/tests/mcp/tools/test_analysis_status_concurrency.py
@@ -155,11 +155,19 @@ def test_analysis_admission__worker_completion_clears_request_identity(held_anal
     root, entered, release, _ = held_analysis_worker
     first = analysis_jobs._start_analysis_job("project", root)
     assert entered.wait(timeout=5)
-    release.set()
+    job_id = first["job_id"]
     with analysis_jobs._analysis_job_lock:
-        task = analysis_jobs._analysis_tasks[first["job_id"]]
+        task = analysis_jobs._analysis_tasks[job_id]
+
+    release.set()
     task.join(timeout=5)
-    assert first["job_id"] not in analysis_jobs._analysis_requests
+
+    assert not task.is_alive()
+
+    with analysis_jobs._analysis_job_lock:
+        assert job_id not in analysis_jobs._analysis_requests
+        assert job_id not in analysis_jobs._analysis_tasks
+        assert str(root) not in analysis_jobs._analysis_jobs_by_repo
 
 
 def _create_job(
```
