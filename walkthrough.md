# R01-FINAL-F2 — explicit child process storage isolation

## CHILD_PROCESS_ISOLATION

- DIRECT_EVIDENCE: selected process constructors in durable publication, FULL coordination, LIVE e2e, LIVE mutation, migration, and MCP hydration tests now use the existing `isolated_registry_process` wrapper. Worker targets, positional arguments, IPC objects, ordering, and process options were retained.
- DIRECT_EVIDENCE: the direct `_hold_snapshot_lock` and snapshot lock process tests remain on their original constructors. `durable_harness` and four selected FULL coordination tests now depend on `isolated_dirs`.
- DIRECT_EVIDENCE: targeted cleanup paths now guard `join` on unstarted contender processes/threads and terminate a surviving orphan contender. No production lease or lock code changed.

## LIVE_SUBPROCESS_ISOLATION

- DIRECT_EVIDENCE: the second desktop startup test and H3A autouse fixture now depend on `isolate_live_child_registry`. The real LIVE lifecycle calls and assertions remain.
- CODE_PATH_PROVED: the explicit process wrappers install child registry and storage routing before invoking the unchanged worker targets. This is the existing helper's contract, not a new test mechanism.

## BACKEND_SECRET_TEST_ISOLATION

- DIRECT_EVIDENCE: the cross-process first-create test wraps only the Python child command with `isolated_python_command`, retaining the supplied environment, cwd, pipes, barrier and token API. No token values were printed or read by this task.

## PRESERVED_SEMANTIC_ASSERTIONS

- DIRECT_EVIDENCE: no publication, lease admission, timeout, mutual exclusion, FULL/LIVE ordering, LKG, migration, rollback, or backend token assertions were changed. No production file, global conftest fixture, or `registry_process_isolation.py` was changed.

## TEST_RESULTS

Command: `.venv/Scripts/python.exe -m pytest tests/test_durable_verified_publish.py tests/test_full_analysis_coordination.py tests/test_live_e2e_corrections.py tests/test_live_mutation_coordinator.py tests/test_gui_live_startup.py tests/test_h3a_workspace_canonical_freshness.py tests/test_mcp_backend_secret.py tests/test_mcp_incremental_hydration.py tests/test_live_state_store.py -q --tb=long`.

- First run: 317 passed, 37 failed, 8 errors, 1 skipped, 3 warnings in 233.10 s. The failure output included LIVE child exits with code 1, `CryptProtectData` WinError 2, and a thread exception involving permission denial under the user Contextor cache. These observations do not establish a common cause.
- Focused rerun with `--lf`: 45 passed, 124 deselected, 2 warnings in 136.40 s. Output was captured at `C:\Temp\r01_final_f2_failures.txt`.
- Exact full command repeated with output captured: 362 passed, 1 skipped, 2 warnings in 242.76 s. Output is at `C:\Temp\r01_final_f2_full_repeat.txt`.
- `git diff --check` on all nine changed test files passed; Git emitted only line-ending conversion notices.

## REMAINING_FAILURES

No failure remained in the focused rerun or full repeat. The first run's failures are unresolved as a reproducibility question; a successful repeat does not prove a flaky, timeout, ACL, DPAPI, or other root cause. The initial console output was truncated by the tool, so its complete traceback text was not retained. The captured reruns contain no failure tracebacks. No additional repairs were made.

## FILES_CHANGED

- `tests/test_durable_verified_publish.py`
- `tests/test_full_analysis_coordination.py`
- `tests/test_live_e2e_corrections.py`
- `tests/test_live_mutation_coordinator.py`
- `tests/test_gui_live_startup.py`
- `tests/test_h3a_workspace_canonical_freshness.py`
- `tests/test_mcp_backend_secret.py`
- `tests/test_mcp_incremental_hydration.py`
- `tests/test_live_state_store.py`

## EXACT_DIFFS / FULL_DIFF

```diff
diff --git a/tests/test_durable_verified_publish.py b/tests/test_durable_verified_publish.py
index ef47a4b..78d8e9a 100644
--- a/tests/test_durable_verified_publish.py
+++ b/tests/test_durable_verified_publish.py
@@ -20,6 +20,7 @@ from contextor.core.live_state.store import (
     save_snapshot,
 )
 from contextor.core.repository_identity import ensure_repository_identity
+from tests.registry_process_isolation import isolated_registry_process
 
 
 def _hold_snapshot_lock(lock_path, ready, release):
@@ -86,7 +87,8 @@ def test_raw_ipc_publish_origin_is_explicitly_unverified(
         metadata_before = read_metadata(durable_harness.cache)
         context = get_context("spawn")
         response_queue = context.Queue()
-        raw = context.Process(
+        raw = isolated_registry_process(
+            context,
             target=_raw_publish_without_writer_lease,
             args=(
                 str(durable_harness.repo), server.endpoint, response_queue,
@@ -139,7 +141,7 @@ def test_raw_ipc_publish_origin_is_explicitly_unverified(
 
 
 @pytest.fixture
-def durable_harness(tmp_path):
+def durable_harness(tmp_path, isolated_dirs):
     repo = tmp_path / "repo"
     repo.mkdir()
     identity = ensure_repository_identity(repo)[0]
@@ -473,7 +475,8 @@ def test_raw_ipc_publish_front_runs_lease_owner_same_committed_generation(
 
         context = get_context("spawn")
         response_queue = context.Queue()
-        raw = context.Process(
+        raw = isolated_registry_process(
+            context,
             target=_raw_publish_without_writer_lease,
             args=(str(durable_harness.repo), server.endpoint, response_queue),
         )
@@ -572,7 +575,8 @@ def test_raw_ipc_front_run_gets_validated_owner_already_installed_ack(
         )
         context = get_context("spawn")
         response_queue = context.Queue()
-        raw = context.Process(
+        raw = isolated_registry_process(
+            context,
             target=_raw_publish_without_writer_lease,
             args=(str(durable_harness.repo), server.endpoint, response_queue),
         )
diff --git a/tests/test_full_analysis_coordination.py b/tests/test_full_analysis_coordination.py
index e53bf55..3584c36 100644
--- a/tests/test_full_analysis_coordination.py
+++ b/tests/test_full_analysis_coordination.py
@@ -40,6 +40,7 @@ from contextor.core.runtime_trace import capture_trace_events, trace_operation
 from contextor.core.live_state.ipc import CanonicalLiveServer, LiveStateClient
 from contextor.mcp import analysis_jobs
 from contextor.mcp import runtime as mcp_runtime
+from tests.registry_process_isolation import isolated_registry_process
 
 
 def test_desktop_history_success_visible_via_mcp(tmp_path):
@@ -373,7 +374,8 @@ def test_scoped_facade_excludes_cross_process_canonical_writer(
 
     def body(*_args, **_kwargs):
         results = context.Queue()
-        process = context.Process(
+        process = isolated_registry_process(
+            context,
             target=_worker_try_writer_kind,
             args=(str(repo), writer_kind, results),
         )
@@ -1055,7 +1057,8 @@ def test_cross_process_os_lock_and_process_death_recovery(tmp_path: Path, isolat
     results_c = ctx.Queue()
 
     # 1. Process A acquires repo1
-    p_a = ctx.Process(
+    p_a = isolated_registry_process(
+        ctx,
         target=_worker_os_lock_hold,
         args=(str(repo1), "proc_a", ready_a, results_a, 15.0),
     )
@@ -1067,7 +1070,8 @@ def test_cross_process_os_lock_and_process_death_recovery(tmp_path: Path, isolat
         assert res_a["status"] == "acquired", f"Process A failed to acquire repo1: {res_a}"
 
         # 2. Process B attempts repo1 while A is alive -> busy
-        p_b1 = ctx.Process(
+        p_b1 = isolated_registry_process(
+            ctx,
             target=_worker_try_acquire,
             args=(str(repo1), "proc_b1", 0.5, results_b1),
         )
@@ -1078,7 +1082,8 @@ def test_cross_process_os_lock_and_process_death_recovery(tmp_path: Path, isolat
         assert res_b1["status"] == "busy", f"Process B1 was not blocked: {res_b1}"
 
         # 3. Process C attempts repo2 (different repo) concurrently -> succeeds immediately
-        p_c = ctx.Process(
+        p_c = isolated_registry_process(
+            ctx,
             target=_worker_try_acquire,
             args=(str(repo2), "proc_c", 1.0, results_c),
         )
@@ -1093,7 +1098,8 @@ def test_cross_process_os_lock_and_process_death_recovery(tmp_path: Path, isolat
         p_a.join(timeout=3.0)
 
         # 5. Process B attempts repo1 now -> OS automatically unlocked, acquires without unlinking lock file!
-        p_b2 = ctx.Process(
+        p_b2 = isolated_registry_process(
+            ctx,
             target=_worker_try_acquire,
             args=(str(repo1), "proc_b2", 2.0, results_b2),
         )
@@ -1120,7 +1126,8 @@ def test_live_owner_is_reported_and_cannot_be_stolen(tmp_path: Path, isolated_di
     ready_a = ctx.Event()
     results_a = ctx.Queue()
     results_b = ctx.Queue()
-    p_a = ctx.Process(
+    p_a = isolated_registry_process(
+        ctx,
         target=_worker_os_lock_hold,
         args=(str(repo), "live_owner", ready_a, results_a, 15.0),
     )
@@ -1130,7 +1137,8 @@ def test_live_owner_is_reported_and_cannot_be_stolen(tmp_path: Path, isolated_di
         assert ready_a.wait(timeout=15.0)
         assert results_a.get(timeout=2.0)["status"] == "acquired"
 
-        p_b = ctx.Process(
+        p_b = isolated_registry_process(
+            ctx,
             target=_worker_try_acquire_with_log,
             args=(str(repo), "contender", 0.5, results_b),
         )
@@ -1162,7 +1170,8 @@ def test_live_owner_with_no_timeout_is_not_treated_as_unknown(
     results_a = ctx.Queue()
     results_b = ctx.Queue()
     active_owner_b = ctx.Event()
-    p_a = ctx.Process(
+    p_a = isolated_registry_process(
+        ctx,
         target=_worker_os_lock_hold,
         args=(str(repo), "live_owner", ready_a, results_a, 15.0),
     )
@@ -1173,7 +1182,8 @@ def test_live_owner_with_no_timeout_is_not_treated_as_unknown(
         assert ready_a.wait(timeout=15.0)
         assert results_a.get(timeout=2.0)["status"] == "acquired"
 
-        p_b = ctx.Process(
+        p_b = isolated_registry_process(
+            ctx,
             target=_worker_try_acquire_with_log,
             args=(str(repo), "contender", None, results_b, active_owner_b),
         )
@@ -1298,7 +1308,8 @@ def test_orphan_recovery_is_atomic_for_two_contenders(
     ctx = multiprocessing.get_context("spawn")
     ready_a = ctx.Event()
     results_a = ctx.Queue()
-    p_a = ctx.Process(
+    p_a = isolated_registry_process(
+        ctx,
         target=_worker_os_lock_hold,
         args=(str(repo), "orphan_owner", ready_a, results_a, 15.0),
     )
@@ -1308,7 +1319,8 @@ def test_orphan_recovery_is_atomic_for_two_contenders(
     release_event = ctx.Event()
     results = ctx.Queue()
     contenders = [
-        ctx.Process(
+        isolated_registry_process(
+            ctx,
             target=_worker_race_for_orphan_recovery,
             args=(str(repo), f"contender_{index}", start_event, release_event, results),
         )
@@ -1333,7 +1345,11 @@ def test_orphan_recovery_is_atomic_for_two_contenders(
     finally:
         release_event.set()
         for contender in contenders:
-            contender.join(timeout=3.0)
+            if contender.pid is not None:
+                contender.join(timeout=3.0)
+                if contender.is_alive():
+                    contender.terminate()
+                    contender.join(timeout=3.0)
         if p_a.is_alive():
             p_a.terminate()
             p_a.join(timeout=3.0)
@@ -1583,13 +1599,14 @@ def test_exception_in_analysis_releases_lease(tmp_path: Path):
     assert executed is True
 
 
-def test_waiting_full_analysis_runs_before_next_live_mutation(tmp_path: Path):
+def test_waiting_full_analysis_runs_before_next_live_mutation(tmp_path: Path, isolated_dirs):
     repo = tmp_path / "repo_admission_order"
     repo.mkdir()
     ctx = multiprocessing.get_context("spawn")
     ready = ctx.Event()
     results = ctx.Queue()
-    holder = ctx.Process(
+    holder = isolated_registry_process(
+        ctx,
         target=_worker_os_lock_hold,
         args=(str(repo), "mutation_a", ready, results, 30.0),
     )
@@ -1646,17 +1663,20 @@ def test_waiting_full_analysis_runs_before_next_live_mutation(tmp_path: Path):
         if holder.is_alive():
             holder.terminate()
         holder.join(timeout=3)
-        full_thread.join(timeout=5)
-        mutation_thread.join(timeout=5)
+        if full_thread.ident is not None:
+            full_thread.join(timeout=5)
+        if mutation_thread.ident is not None:
+            mutation_thread.join(timeout=5)
 
 
-def test_admission_timeout_does_not_leak_locks(tmp_path: Path):
+def test_admission_timeout_does_not_leak_locks(tmp_path: Path, isolated_dirs):
     repo = tmp_path / "repo_admission_timeout"
     repo.mkdir()
     ctx = multiprocessing.get_context("spawn")
     ready = ctx.Event()
     results = ctx.Queue()
-    holder = ctx.Process(
+    holder = isolated_registry_process(
+        ctx,
         target=_worker_os_lock_hold,
         args=(str(repo), "a", ready, results, 30.0),
     )
@@ -1695,15 +1715,16 @@ def test_admission_timeout_does_not_leak_locks(tmp_path: Path):
         if holder.is_alive():
             holder.terminate()
         holder.join(timeout=3)
-        thread.join(timeout=5)
+        if thread.ident is not None:
+            thread.join(timeout=5)
 
 
-def test_admission_cancellation_does_not_leak_locks(tmp_path: Path):
+def test_admission_cancellation_does_not_leak_locks(tmp_path: Path, isolated_dirs):
     repo = tmp_path / "repo_admission_cancel"
     repo.mkdir()
     ctx = multiprocessing.get_context("spawn")
     ready, results = ctx.Event(), ctx.Queue()
-    holder = ctx.Process(target=_worker_os_lock_hold, args=(str(repo), "a", ready, results, 30.0))
+    holder = isolated_registry_process(ctx, target=_worker_os_lock_hold, args=(str(repo), "a", ready, results, 30.0))
     full_waiting, full_acquired, release_full = threading.Event(), threading.Event(), threading.Event()
 
     def wait_for_full():
@@ -1746,17 +1767,17 @@ def test_admission_cancellation_does_not_leak_locks(tmp_path: Path):
     release_full_analysis(lease)
 
 
-def test_cross_process_waiting_full_analysis_precedes_later_live_mutation(tmp_path: Path):
+def test_cross_process_waiting_full_analysis_precedes_later_live_mutation(tmp_path: Path, isolated_dirs):
     repo = tmp_path / "repo_admission_cross_process"
     repo.mkdir()
     ctx = multiprocessing.get_context("spawn")
     ready, holder_results = ctx.Event(), ctx.Queue()
-    holder = ctx.Process(target=_worker_os_lock_hold, args=(str(repo), "a", ready, holder_results, 30.0))
+    holder = isolated_registry_process(ctx, target=_worker_os_lock_hold, args=(str(repo), "a", ready, holder_results, 30.0))
     full_waiting, full_acquired, release_full = ctx.Event(), ctx.Event(), ctx.Event()
     mutation_waiting, mutation_acquired, release_mutation = ctx.Event(), ctx.Event(), ctx.Event()
     results = ctx.Queue()
-    full = ctx.Process(target=_worker_acquire_writer_kind, args=(str(repo), "full", "full_analysis", full_waiting, full_acquired, release_full, results))
-    mutation = ctx.Process(target=_worker_acquire_writer_kind, args=(str(repo), "mutation_b", "live_mutation", mutation_waiting, mutation_acquired, release_mutation, results))
+    full = isolated_registry_process(ctx, target=_worker_acquire_writer_kind, args=(str(repo), "full", "full_analysis", full_waiting, full_acquired, release_full, results))
+    mutation = isolated_registry_process(ctx, target=_worker_acquire_writer_kind, args=(str(repo), "mutation_b", "live_mutation", mutation_waiting, mutation_acquired, release_mutation, results))
     holder.start()
     try:
         assert ready.wait(timeout=15)
@@ -1777,7 +1798,8 @@ def test_cross_process_waiting_full_analysis_precedes_later_live_mutation(tmp_pa
         release_full.set()
         release_mutation.set()
         for process in (holder, full, mutation):
-            if process.is_alive():
-                process.terminate()
-            process.join(timeout=5)
-            assert not process.is_alive()
+            if process.pid is not None:
+                if process.is_alive():
+                    process.terminate()
+                process.join(timeout=5)
+                assert not process.is_alive()
diff --git a/tests/test_gui_live_startup.py b/tests/test_gui_live_startup.py
index 9d30f09..e6d3cfa 100644
--- a/tests/test_gui_live_startup.py
+++ b/tests/test_gui_live_startup.py
@@ -330,7 +330,7 @@ def test_initial_success(tmp_path, monkeypatch):
     assert len(root.scheduled) == 0
 
 
-def test_second_desktop_is_rejected_before_gui_cache_touch(tmp_path, monkeypatch):
+def test_second_desktop_is_rejected_before_gui_cache_touch(tmp_path, monkeypatch, isolate_live_child_registry):
     repo = tmp_path / "repo"
     repo.mkdir()
     PersistentIdentityRegistry(str(repo))
diff --git a/tests/test_h3a_workspace_canonical_freshness.py b/tests/test_h3a_workspace_canonical_freshness.py
index 3688c5b..a385808 100644
--- a/tests/test_h3a_workspace_canonical_freshness.py
+++ b/tests/test_h3a_workspace_canonical_freshness.py
@@ -9,7 +9,7 @@ pytestmark = pytest.mark.live
 
 
 @pytest.fixture(autouse=True)
-def _isolate_h3a_runtime_storage(tmp_path, monkeypatch):
+def _isolate_h3a_runtime_storage(tmp_path, monkeypatch, isolate_live_child_registry):
     monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))
     monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))
 
diff --git a/tests/test_live_e2e_corrections.py b/tests/test_live_e2e_corrections.py
index d63bb47..e01df65 100644
--- a/tests/test_live_e2e_corrections.py
+++ b/tests/test_live_e2e_corrections.py
@@ -4,6 +4,7 @@ from dataclasses import replace
 from types import SimpleNamespace
 
 import pytest
+from tests.registry_process_isolation import isolated_registry_process
 
 from contextor import mcp_server
 from contextor.mcp import runtime as mcp_runtime
@@ -653,7 +654,8 @@ def test_l03_fresh_process_lkg_parse_diagnostic_and_recovery(tmp_path):
     # generation. It must not receive the parent engine or state.
     ctx = multiprocessing.get_context("spawn")
 
-    worker = ctx.Process(
+    worker = isolated_registry_process(
+        ctx,
         target=_l03_fresh_process_hydration_worker,
         args=(
             str(tmp_path),
diff --git a/tests/test_live_mutation_coordinator.py b/tests/test_live_mutation_coordinator.py
index 8be316b..84dd2fa 100644
--- a/tests/test_live_mutation_coordinator.py
+++ b/tests/test_live_mutation_coordinator.py
@@ -10,7 +10,7 @@ from contextor.core.live_state import CanonicalLiveServer, LiveStateClient
 from contextor.core.live_state.ipc import CanonicalMutationCoordinator
 from contextor.core.live_state.runtime import _repository_mutation_guard
 from contextor.core.live_state.store import SnapshotRevisionConflict
-from tests.registry_process_isolation import isolated_python_command
+from tests.registry_process_isolation import isolated_python_command, isolated_registry_process
 
 
 pytestmark = pytest.mark.live
@@ -1057,7 +1057,8 @@ def test_direct_live_update_fails_fast_behind_cross_process_writer(tmp_path):
     acquired = context.Event()
     release = context.Event()
     outcome = context.Queue()
-    holder = context.Process(
+    holder = isolated_registry_process(
+        context,
         target=_hold_full_analysis_lease_process,
         args=(str(repo), acquired, release, outcome),
     )
diff --git a/tests/test_live_state_store.py b/tests/test_live_state_store.py
index 99b0750..9531417 100644
--- a/tests/test_live_state_store.py
+++ b/tests/test_live_state_store.py
@@ -11,6 +11,7 @@ import time
 from types import SimpleNamespace
 
 import pytest
+from tests.registry_process_isolation import isolated_registry_process
 
 from contextor.core.api.facade import ContextorFacade
 from contextor.core.analysis.state_manager import canonical_artifact_consumption_targets
@@ -2646,11 +2647,13 @@ def test_migration_does_not_enter_snapshot_write_while_full_analysis_lease_is_he
     snapshot_write_entered = context.Event()
     allow_snapshot_write = context.Event()
     results = context.Queue()
-    holder = context.Process(
+    holder = isolated_registry_process(
+        context,
         target=_migration_race_full_analysis_holder,
         args=(str(repo), str(cache_root), lease_held, release_lease, results),
     )
-    migrator = context.Process(
+    migrator = isolated_registry_process(
+        context,
         target=_migration_race_migrate_worker,
         args=(
             str(repo),
diff --git a/tests/test_mcp_backend_secret.py b/tests/test_mcp_backend_secret.py
index 0cfcde7..8787758 100644
--- a/tests/test_mcp_backend_secret.py
+++ b/tests/test_mcp_backend_secret.py
@@ -10,6 +10,7 @@ import subprocess
 import time
 
 import pytest
+from tests.registry_process_isolation import isolated_python_command
 
 from contextor.mcp_backend_secret import (
     BackendSecretError,
@@ -223,7 +224,7 @@ def test_cross_process_first_create_is_serialized_and_stable(
             child_env["CONTEXTOR_TEST_START_PATH"] = str(start_path)
             helpers.append(
                 subprocess.Popen(
-                    [str(PYTHON_EXE), "-c", child_code],
+                    isolated_python_command([str(PYTHON_EXE), "-c", child_code]),
                     cwd=Path(__file__).resolve().parents[1],
                     env=child_env,
                     stdout=subprocess.PIPE,
diff --git a/tests/test_mcp_incremental_hydration.py b/tests/test_mcp_incremental_hydration.py
index b65aa1c..a23ad41 100644
--- a/tests/test_mcp_incremental_hydration.py
+++ b/tests/test_mcp_incremental_hydration.py
@@ -7,6 +7,7 @@ import os
 from pathlib import Path
 
 import pytest
+from tests.registry_process_isolation import isolated_registry_process
 import threading
 import multiprocessing
 from contextlib import contextmanager
@@ -467,7 +468,8 @@ def test_full_analysis_os_lock_excludes_other_process_during_local_persistence(
     full_body = ctx.Event()
     release_full = ctx.Event()
     full_results = ctx.Queue()
-    full = ctx.Process(
+    full = isolated_registry_process(
+        ctx,
         target=_cross_process_full_writer_worker,
         args=(str(repo), ready, full_body, release_full, full_results),
     )
@@ -766,14 +768,16 @@ def test_two_mcp_processes_cannot_enter_local_candidate_concurrently(
     update_started = ctx.Event()
     results = ctx.Queue()
     cache_root = os.environ["CONTEXTOR_CACHE_DIR"]
-    first = ctx.Process(
+    first = isolated_registry_process(
+        ctx,
         target=_cross_process_local_candidate_worker,
         args=(
             str(repo), str(provider), cache_root, entered, release, ready,
             update_started, results, True,
         ),
     )
-    second = ctx.Process(
+    second = isolated_registry_process(
+        ctx,
         target=_cross_process_local_candidate_worker,
         args=(
             str(repo), str(extra), cache_root, entered, release, ready,
@@ -1730,7 +1734,8 @@ def test_cold_wait_for_full_analysis_releases_mcp_cache_lock(tmp_path, monkeypat
     context = multiprocessing.get_context("spawn")
     ready, entered, release = (context.Event() for _ in range(3))
     results = context.Queue()
-    holder = context.Process(
+    holder = isolated_registry_process(
+        context,
         target=_cross_process_full_writer_worker,
         args=(str(root), ready, entered, release, results),
     )
```
