# A04–A05-FINAL-I3 — DIRECT_EVIDENCE

## Findings and actions

- `tests/test_cancellation.py:218`: dodano rzeczywisty test analizy warstwy z anulowaniem przed granicą zapisu i po `write_layer_reports`. Wrappery wywołują oryginalne implementacje; wariant po zapisie sprawdza istniejące pliki pakietu.
- `tests/test_live_single_file_reuse.py:67`: dodano test ścieżki state-only. Hydratacja jest zabroniona asercją testu; wrapper oryginalnego `save_single_file_report` potwierdza zero zapisów przed granicą oraz dwa po niej, a zapisany JSON jest odczytywany.
- `tests/test_live_single_file_reuse.py:205`: istniejący test prawdziwego `CanonicalLiveServer` i `LiveStateClient` rozszerzono o zgłoszenie anulowania po wywołaniu oryginalnej publikacji. Dotychczasowe asercje dzierżawy, statusu i revision pozostały; test sprawdza także callback i plik raportu.
- `contextor/core/api/facade.py:2078-2087,2252-2267,2378-2382`: granice i wywołania zapisu/publikacji odpowiadają punktom przechwycenia. `execute_layer_pipeline` poprzedza `write_layer_reports`; `contextor/core/reporting_engine/layer_pipeline.py:16-60` przetwarza dane bez zapisu pakietu.

## Test results

- Wspólne uruchomienie `tests/test_cancellation.py tests/test_live_single_file_reuse.py tests/test_layer_state_only_hydration.py`: **32 passed, 1 failed**. Niepowodzenie dotyczy istniejącego testu `test_full_analysis__cancellation_respects_commit_boundary[False]`, dodanego w poprzednim etapie. Asercja wymagała różnego `state_id`; oba zatwierdzone przebiegi miały `state_id='20261130_214821'`, choć revision wzrosła z 1 do 2.
- Skupione uruchomienie trzech nowych/rozszerzonych testów (oba parametry każdego): **6 passed**.
- `git diff --check -- tests/test_cancellation.py tests/test_live_single_file_reuse.py`: bez błędów.

## Classification and limits

- `DIRECT_EVIDENCE`: wynik pytest oraz kod źródłowy i testowy z anchorami powyżej.
- `CODE_PATH_PROVED`: nowe testy przeszły przez rzeczywiste ścieżki częściowych analiz i publikacji LIVE z kontrolowanym momentem anulowania.
- `BLOCKED_SEMANTIC_INTEGRITY`: poprzednia asercja o zmianie `state_id` w każdym kolejnym FULL jest nieuzasadniona. `contextor/core/api/facade.py:1096` tworzy `datestamp` z rozdzielczością jednej sekundy, `contextor/core/api/facade.py:1642` przekazuje go do zapisu, a `contextor/core/live_state/store.py:1688` zapisuje jako `state_id`. Dwa przebiegi w tej samej sekundzie mogą mieć różne revision i identyczny `state_id`. Nie zmieniono wcześniejszego testu, ponieważ obecne polecenie dotyczy testów analiz częściowych. Pełny wymagany zakres nie jest zielony; nie deklaruję FINAL PASS.
- `UNKNOWN`: czy poprzedni test powinien opierać się wyłącznie na revision i zatwierdzonym snapshotcie; wymaga poprawionego kontraktu testowego.

## Files changed

FILES_CHANGED:
- `tests/test_cancellation.py`
- `tests/test_live_single_file_reuse.py`

`walkthrough.md` stanowi raport bieżącego zadania.

## FULL_DIFFS / ACTUAL_DIFF

```diff
diff --git a/tests/test_cancellation.py b/tests/test_cancellation.py
index c00a944..fa311e9 100644
--- a/tests/test_cancellation.py
+++ b/tests/test_cancellation.py
@@ -215,6 +215,73 @@ def test_full_analysis__cancellation_respects_commit_boundary(
         assert metadata.state_id == expected_metadata.state_id
 
 
+@pytest.mark.parametrize("cancel_before_commit", [True, False])
+def test_layer_analysis__cancellation_respects_commit_boundary(
+    sample_repo, isolated_dirs, monkeypatch, cancel_before_commit
+):
+    from pathlib import Path
+    from contextor.core.api.facade import ContextorFacade, _StagedProgress
+    from contextor.core.reporting_engine import io_manager
+
+    root = sample_repo
+    ContextorFacade.analyze_project(str(root))
+
+    cancelled = False
+    writes = []
+    cancelled_callbacks = []
+
+    original_boundary = _StagedProgress.enter_non_cancellable_phase
+    original_write = io_manager.write_layer_reports
+
+    def observed_boundary(self):
+        nonlocal cancelled
+        if cancel_before_commit:
+            cancelled = True
+        return original_boundary(self)
+
+    def observed_write(*args, **kwargs):
+        nonlocal cancelled
+        result = original_write(*args, **kwargs)
+        writes.append(True)
+        if not cancel_before_commit:
+            cancelled = True
+        return result
+
+    def progress_callback(*args):
+        if cancelled:
+            cancelled_callbacks.append(args)
+            return False
+        return True
+
+    monkeypatch.setattr(
+        _StagedProgress, "enter_non_cancellable_phase", observed_boundary
+    )
+    monkeypatch.setattr(io_manager, "write_layer_reports", observed_write)
+
+    if cancel_before_commit:
+        with pytest.raises(AnalysisCancelled):
+            ContextorFacade.analyze_layer(
+                str(root),
+                str(root / "core"),
+                progress_callback=progress_callback,
+            )
+        assert writes == []
+    else:
+        pattern = ContextorFacade.analyze_layer(
+            str(root),
+            str(root / "core"),
+            progress_callback=progress_callback,
+        )
+        assert writes == [True]
+
+        report_pattern = Path(pattern)
+        reports = list(report_pattern.parent.glob(report_pattern.name))
+        assert reports
+        assert all(report.is_file() for report in reports)
+
+    assert cancelled_callbacks
+
+
 def test_checkpoint_is_a_noop_without_a_callback():
     checkpoint(None, "working")
 
diff --git a/tests/test_live_single_file_reuse.py b/tests/test_live_single_file_reuse.py
index 6bf9448..75858b5 100644
--- a/tests/test_live_single_file_reuse.py
+++ b/tests/test_live_single_file_reuse.py
@@ -3,8 +3,11 @@
 from types import SimpleNamespace
 from dataclasses import replace
 from copy import copy
+from pathlib import Path
 import threading
 
+import pytest
+
 from contextor.core.live_state.ipc import CanonicalLiveServer, LiveStateClient
 
 from contextor.core.reporting_engine.canonical_artifacts import (
@@ -61,6 +64,77 @@ def test_single_file_reuses_snapshot_without_global_reanalysis(
     assert output.endswith("single_core.alpha.json")
 
 
+@pytest.mark.parametrize("cancel_before_commit", [True, False])
+def test_single_file_state_only__cancellation_respects_commit_boundary(
+    sample_repo, isolated_dirs, monkeypatch, cancel_before_commit
+):
+    import json
+    import contextor.core.api.facade as facade_module
+    from contextor.core.errors import AnalysisCancelled
+
+    target = sample_repo / "core" / "alpha.py"
+    ContextorFacade.analyze_project(str(sample_repo))
+
+    cancelled = False
+    writes = []
+    cancelled_callbacks = []
+
+    original_boundary = facade_module._StagedProgress.enter_non_cancellable_phase
+    original_save = facade_module.save_single_file_report
+
+    def forbidden(*args, **kwargs):
+        pytest.fail("State-only analysis attempted engine hydration.")
+
+    def observed_boundary(self):
+        nonlocal cancelled
+        if cancel_before_commit:
+            cancelled = True
+        return original_boundary(self)
+
+    def observed_save(*args, **kwargs):
+        nonlocal cancelled
+        result = original_save(*args, **kwargs)
+        writes.append(True)
+        if not cancel_before_commit:
+            cancelled = True
+        return result
+
+    def progress_callback(*args):
+        if cancelled:
+            cancelled_callbacks.append(args)
+            return False
+        return True
+
+    monkeypatch.setattr(facade_module, "hydrate_repository_engine", forbidden)
+    monkeypatch.setattr(
+        facade_module._StagedProgress,
+        "enter_non_cancellable_phase",
+        observed_boundary,
+    )
+    monkeypatch.setattr(facade_module, "save_single_file_report", observed_save)
+
+    if cancel_before_commit:
+        with pytest.raises(AnalysisCancelled):
+            ContextorFacade.analyze_single_file(
+                str(target),
+                str(sample_repo),
+                progress_callback=progress_callback,
+            )
+        assert writes == []
+    else:
+        output = ContextorFacade.analyze_single_file(
+            str(target),
+            str(sample_repo),
+            progress_callback=progress_callback,
+        )
+        assert len(writes) == 2
+        report = json.loads(Path(output).read_text(encoding="utf-8"))
+        assert report["module_name"] == "core.alpha"
+        assert report["module_id"]
+
+    assert cancelled_callbacks
+
+
 def test_single_file_changed_target_falls_back_to_incremental_engine(
     sample_repo, isolated_dirs, monkeypatch
 ):
@@ -128,8 +202,9 @@ def test_single_file_reports_accepted_recovery_without_changing_string_return(
     }
 
 
+@pytest.mark.parametrize("cancel_after_publish", [False, True])
 def test_scoped_single_file_publishes_to_real_live_server_under_writer_lease(
-    sample_repo, isolated_dirs, monkeypatch
+    sample_repo, isolated_dirs, monkeypatch, cancel_after_publish
 ):
     import contextor.core.api.facade as facade_module
     from contextor.core.analysis import full_analysis_coordinator as coordinator
@@ -148,12 +223,21 @@ def test_scoped_single_file_publishes_to_real_live_server_under_writer_lease(
     original_hydrate = facade_module.hydrate_repository_engine
     original_publish = client.publish
     observed = []
+    cancelled = False
+    cancelled_callbacks = []
+
+    def progress_callback(*args):
+        if cancelled:
+            cancelled_callbacks.append(args)
+            return False
+        return True
 
     def hydrate_with_server(root, **kwargs):
         hydrated = original_hydrate(root, **kwargs)
         return replace(hydrated, client=client)
 
     def publish_while_held(*args, **kwargs):
+        nonlocal cancelled
         observed.append("publish")
         try:
             coordinator.acquire_full_analysis(
@@ -163,9 +247,11 @@ def test_scoped_single_file_publishes_to_real_live_server_under_writer_lease(
             observed.append("lease_held")
         else:
             pytest.fail("LIVE publication ran outside scoped lease")
-        return original_publish(*args, **kwargs)
+        result = original_publish(*args, **kwargs)
+        if cancel_after_publish:
+            cancelled = True
+        return result
 
-    import pytest
     monkeypatch.setattr(facade_module, "hydrate_repository_engine", hydrate_with_server)
     monkeypatch.setattr(client, "publish", publish_while_held)
     target.write_text(
@@ -175,12 +261,18 @@ def test_scoped_single_file_publishes_to_real_live_server_under_writer_lease(
     publication = {}
     try:
         output = ContextorFacade.analyze_single_file(
-            str(target), str(sample_repo), publication_result=publication
+            str(target), str(sample_repo), publication_result=publication,
+            progress_callback=progress_callback,
         )
         assert output.endswith("single_core.alpha.json")
         assert observed == ["publish", "lease_held"]
         assert publication["status"] == "success", publication
         assert publication["revision"] == initial_revision + 1
+        if cancel_after_publish:
+            assert cancelled_callbacks
+        else:
+            assert not cancelled_callbacks
+        assert Path(output).is_file()
     finally:
         client.request("shutdown")
         server_thread.join(timeout=5)
```
