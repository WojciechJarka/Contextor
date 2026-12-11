# R01-FINAL-F3-I1 — selective worker cache authority

## PARENT_CACHE_AUTHORITY

CODE_PATH_PROVED: `_capture_closure` resolves `repo_cache_dir(root)` in the parent only on first executor dispatch and reuses the resulting string for every module in that closure. The `executor is None` branch is unchanged.

## WORKER_DISPATCH_CONTRACT

CONTRACT_PROVED: the recording executor receives `_process_single_file` with unchanged source and root positional arguments plus `cache_dir_str` and `source_capture_max_bytes` keywords. The test runs the real worker function and verifies complete capture and exactly one cache resolution per closure.

## CACHE_RESOLUTION_FAILURE

CONTRACT_PROVED: synthetic `repo_cache_dir` failure prevents any executor submission and returns `UNAVAILABLE`, `WORKER_EXECUTION_FAILED:<first reachable module>`, empty snapshots/modes and zero retained bytes. The existing exception boundary is unchanged.

## REAL_PROCESS_POOL_RESULT

CONTRACT_PROVED: existing `test_p1d1b_t03_real_process_pool_capture` passed without mocking the pool or worker. It verifies source bytes and imports against the index through real multiprocess dispatch.

## TEST_RESULTS

`.venv/Scripts/python.exe -m pytest tests/test_cycle_semantics_selective_worker_capture.py -q --tb=long`: 19 passed in 6.49 s. Complete output: `C:\Temp\r01_final_f3_i1_pytest.txt`. `git diff --check` passed on both changed files; Git emitted only line-ending conversion notices.

## REMAINING_LIMITATIONS

The capture authority remains second-pass, non-atomic and not LIVE-certified. No full pytest, restart, staging, commit or push was performed.

## FILES_CHANGED

- `contextor/core/cycle_semantics/selective_worker_capture.py`
- `tests/test_cycle_semantics_selective_worker_capture.py`

## EXACT_DIFFS / FULL_DIFF

```diff
diff --git a/contextor/core/cycle_semantics/selective_worker_capture.py b/contextor/core/cycle_semantics/selective_worker_capture.py
index b6e3135..0d41ea2 100644
--- a/contextor/core/cycle_semantics/selective_worker_capture.py
+++ b/contextor/core/cycle_semantics/selective_worker_capture.py
@@ -15,6 +15,7 @@ from concurrent.futures import Executor
 from dataclasses import dataclass
 from pathlib import Path
 
+from contextor.core.paths import repo_cache_dir
 from contextor.core.source import SourceSnapshot
 from contextor.core.symbol_engine.indexer import (
     RepositoryIndex,
@@ -79,6 +80,7 @@ def _capture_closure(
     snapshots: dict[str, SourceSnapshot] = {}
     modes: dict[str, str] = {}
     total = 0
+    resolved_cache_dir: str | None = None
 
     def unavailable(reason: str) -> SCCWorkerCapture:
         # Never expose a partially successful SCC closure.
@@ -165,14 +167,14 @@ def _capture_closure(
                     source_capture_max_bytes=allowed,
                 )
             else:
+                if resolved_cache_dir is None:
+                    resolved_cache_dir = str(repo_cache_dir(root))
                 future = executor.submit(
                     _process_single_file,
                     str(source_path),
                     str(root),
-                    None,
-                    None,
-                    None,
-                    allowed,
+                    cache_dir_str=resolved_cache_dir,
+                    source_capture_max_bytes=allowed,
                 )
                 result = future.result()
         except Exception:
diff --git a/tests/test_cycle_semantics_selective_worker_capture.py b/tests/test_cycle_semantics_selective_worker_capture.py
index a135f09..1df7b3b 100644
--- a/tests/test_cycle_semantics_selective_worker_capture.py
+++ b/tests/test_cycle_semantics_selective_worker_capture.py
@@ -4,10 +4,12 @@ from __future__ import annotations
 
 import ast
 import hashlib
+from concurrent.futures import Future
 from dataclasses import replace
 from pathlib import Path
 
 import pytest
+from contextor.core.paths import repo_cache_dir
 
 from contextor.core.analysis.process_pool_lifecycle import (
     managed_reusable_process_pool,
@@ -73,7 +75,7 @@ def _results(root, index, edges, **kwargs):
 def _assert_complete(item, index):
     assert item.status == (
         "WORKER_SECOND_PASS_BYTES_AND_IMPORTS_MATCH_INDEX_NON_ATOMIC"
-    )
+    ), item.reason
     assert item.reason is None
     assert set(item.source_snapshots) == set(
         item.reachable_modules
@@ -151,6 +153,61 @@ def test_p1d1b_t03_real_process_pool_capture(
         terminate_active_process_pools(timeout=1.0)
 
 
+def test_worker_capture_uses_parent_resolved_cache(tmp_path, isolated_dirs, monkeypatch):
+    root = _repo(tmp_path)
+    index, edges = _analyze(root)
+    expected_cache = str(repo_cache_dir(root))
+    resolutions = []
+    submissions = []
+
+    def resolve_cache(repository):
+        resolutions.append(repository)
+        return repo_cache_dir(repository)
+
+    monkeypatch.setattr(capture, "repo_cache_dir", resolve_cache)
+
+    class RecordingExecutor:
+        def submit(self, fn, *args, **kwargs):
+            submissions.append((fn, args, kwargs))
+            future = Future()
+            future.set_result(fn(*args, **kwargs))
+            return future
+
+    (item,) = _results(root, index, edges, executor=RecordingExecutor())
+    _assert_complete(item, index)
+    assert resolutions == [root.resolve()]
+    assert len(submissions) == len(item.reachable_modules)
+    for fn, args, kwargs in submissions:
+        assert fn is capture._process_single_file
+        assert args[1] == str(root.resolve())
+        assert kwargs["cache_dir_str"] == expected_cache
+        assert kwargs["source_capture_max_bytes"] > 0
+
+
+def test_worker_capture_cache_resolution_failure_is_closed(tmp_path, isolated_dirs, monkeypatch):
+    root = _repo(tmp_path)
+    index, edges = _analyze(root)
+    submissions = []
+
+    def unavailable_cache(repository):
+        raise OSError("synthetic cache resolution failure")
+
+    monkeypatch.setattr(capture, "repo_cache_dir", unavailable_cache)
+
+    class RecordingExecutor:
+        def submit(self, *args, **kwargs):
+            submissions.append((args, kwargs))
+            raise AssertionError("unexpected worker dispatch")
+
+    (item,) = _results(root, index, edges, executor=RecordingExecutor())
+    assert item.status == "UNAVAILABLE"
+    assert item.reason == "WORKER_EXECUTION_FAILED:" + item.reachable_modules[0]
+    assert item.source_snapshots == {}
+    assert item.ast_modes == ()
+    assert item.retained_raw_bytes == 0
+    assert submissions == []
+
+
 def test_p1d1b_t04_post_index_source_drift_fails_closed(
     tmp_path, isolated_dirs,
 ):
```
