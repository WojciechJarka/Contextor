# A04–A05-FINAL-I2 — DIRECT_EVIDENCE

## Findings and actions

- `tests/test_cancellation.py:114-217`: dodano parametryzowany test rzeczywistej analizy FULL. Pierwszy przebieg tworzy bazowy zatwierdzony stan, a zmiana `core/alpha.py` wymusza następną generację.
- `contextor/core/api/facade.py:1640-1642`: granica `enter_non_cancellable_phase()` następuje bezpośrednio przed wywołaniem `save_engine_state`. Wrapper granicy w teście wywołuje oryginalną metodę i zgłasza anulowanie tuż przed nią w wariancie `cancel_before_commit=True`.
- `contextor/core/api/facade.py:1152-1159`: `save_engine_state` jest importowane z `state_manager` wewnątrz `analyze_project`. Wrapper na `state_manager.save_engine_state` wywołuje oryginalny zapis, rejestruje zwrócone metadane i zgłasza anulowanie po zapisie w wariancie `False`.
- `contextor/core/live_state/store.py:1411,2040`: test odczytuje trwałe metadane i otwiera rzeczywisty `locked_committed_snapshot`. W wariancie przed granicą metadane pozostają identyczne z bazowymi; w wariancie po zapisie mają nową revision i state_id, a analiza kończy się wynikiem pomimo późniejszego `False` z callbacku.
- Nie zastąpiono analizy, koordynatora, dzierżawy, zapisu ani odczytu snapshotu. Test nie jest zależny od nazw lub numerów etapów.

## Test results

- `tests/test_cancellation.py` oraz `tests/test_full_analysis_source_fingerprint_atomicity.py`: **16 passed** (wspólne uruchomienie, 9.39 s).
- `git diff --check -- tests/test_cancellation.py`: bez błędów.

## Classification and limits

- `DIRECT_EVIDENCE`: kod testu, źródłowe punkty przechwycenia i wynik pytest.
- `CODE_PATH_PROVED`: brak nowego zatwierdzonego snapshotu po anulowaniu na granicy; trwały nowy snapshot i wynik po żądaniu anulowania już po zapisie.
- `UNKNOWN`: test nie potwierdza skutecznej publikacji LIVE; nie był to warunek tego testu.

## Files changed

FILES_CHANGED:
- `tests/test_cancellation.py`

`walkthrough.md` stanowi raport bieżącego zadania.

## FULL_DIFFS / ACTUAL_DIFF

```diff
diff --git a/tests/test_cancellation.py b/tests/test_cancellation.py
index 46b668b..c00a944 100644
--- a/tests/test_cancellation.py
+++ b/tests/test_cancellation.py
@@ -111,6 +111,110 @@ def test_staged_progress_commit_boundary_is_idempotent():
     assert calls[-1][0] == calls[-1][1]
 
 
+@pytest.mark.parametrize("cancel_before_commit", [True, False])
+def test_full_analysis__cancellation_respects_commit_boundary(
+    sample_repo, isolated_dirs, monkeypatch, cancel_before_commit
+):
+    from contextor.core.analysis import state_manager
+    from contextor.core.analysis.full_analysis_coordinator import (
+        run_full_analysis_exclusive,
+    )
+    from contextor.core.api.facade import _StagedProgress
+    from contextor.core.live_state.store import (
+        locked_committed_snapshot,
+        read_metadata,
+    )
+    from contextor.core.paths import repo_cache_dir
+
+    root = sample_repo
+
+    _, initial_result = run_full_analysis_exclusive(str(root))
+    assert initial_result is not None
+
+    cache = repo_cache_dir(root)
+    metadata_before = read_metadata(cache)
+    assert metadata_before is not None
+
+    source = root / "core" / "alpha.py"
+    source.write_text(
+        source.read_text(encoding="utf-8")
+        + "\n\ncancellation_test_value = 42\n",
+        encoding="utf-8",
+    )
+
+    cancelled = False
+    boundary_calls = []
+    saved_generations = []
+    cancelled_callback_calls = []
+
+    original_boundary = _StagedProgress.enter_non_cancellable_phase
+    original_save = state_manager.save_engine_state
+
+    def observed_boundary(self):
+        nonlocal cancelled
+        boundary_calls.append(True)
+        if cancel_before_commit:
+            cancelled = True
+        return original_boundary(self)
+
+    def observed_save(*args, **kwargs):
+        nonlocal cancelled
+        metadata = original_save(*args, **kwargs)
+        assert metadata is not None
+        saved_generations.append(metadata)
+        if not cancel_before_commit:
+            cancelled = True
+        return metadata
+
+    def progress_callback(*args):
+        if cancelled:
+            cancelled_callback_calls.append(args)
+            return False
+        return True
+
+    monkeypatch.setattr(
+        _StagedProgress,
+        "enter_non_cancellable_phase",
+        observed_boundary,
+    )
+    monkeypatch.setattr(state_manager, "save_engine_state", observed_save)
+
+    if cancel_before_commit:
+        with pytest.raises(AnalysisCancelled):
+            run_full_analysis_exclusive(
+                str(root), progress_callback=progress_callback
+            )
+
+        assert boundary_calls == [True]
+        assert saved_generations == []
+        assert cancelled_callback_calls
+        assert read_metadata(cache) == metadata_before
+
+        expected_metadata = metadata_before
+    else:
+        _, result = run_full_analysis_exclusive(
+            str(root), progress_callback=progress_callback
+        )
+
+        assert result is not None
+        assert boundary_calls == [True]
+        assert len(saved_generations) == 1
+        assert cancelled_callback_calls
+
+        expected_metadata = saved_generations[0]
+        assert expected_metadata.revision > metadata_before.revision
+        assert expected_metadata.state_id != metadata_before.state_id
+        assert read_metadata(cache) == expected_metadata
+
+    with locked_committed_snapshot(
+        cache,
+        expected_repo_id=expected_metadata.repo_id,
+        expected_root_path=str(root.resolve()),
+    ) as (state, metadata):
+        assert metadata.revision == expected_metadata.revision
+        assert metadata.state_id == expected_metadata.state_id
+
+
 def test_checkpoint_is_a_noop_without_a_callback():
     checkpoint(None, "working")
 
```
