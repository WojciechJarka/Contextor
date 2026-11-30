# A05-FINAL-I5 — DIRECT_EVIDENCE

## Findings and actions

- `tests/test_live_single_file_reuse.py:138-225`: dodano warianty fallback analizy pojedynczego pliku z anulowaniem przed granicą zatwierdzenia i po rzeczywistym zapisie raportów. Dostępność stanu autorytatywnego i hydrated engine jest zastąpiona; wrappery `build_index`, `_StagedProgress.enter_non_cancellable_phase` i `save_single_file_report` wywołują oryginalne implementacje. Test potwierdza jedno wywołanie hydratacji, rzeczywiste indeksowanie, odpowiednio zero lub dwa zapisy i odczyt raportu JSON po zatwierdzeniu.
- `tests/test_cancellation.py:297-355`: dodano warianty `layer` i `single_file` dla anulowania przy `acquire_full_analysis`. Wykonanie analiz poza koordynatorem jest zastąpione asercją zabraniającą wejścia. Po `AnalysisCancelled` test zdobywa i zwalnia rzeczywisty scoped lease.
- `contextor/core/api/facade.py:1874-1899,2118-2153`: publiczne metody przekazują `is_cancelled` do prawdziwego `acquire_full_analysis`. `contextor/core/analysis/full_analysis_lease.py:102-120` sprawdza flagę anulowania przed próbą nabycia lokalnego zamka.
- `contextor/core/api/facade.py:2307-2314,2378-2382`: fallback wykonuje `build_index`, a raport jest zapisywany po granicy zatwierdzenia.

## Test results

- `tests/test_cancellation.py tests/test_live_single_file_reuse.py tests/test_full_analysis_coordination.py tests/test_full_analysis_source_fingerprint_atomicity.py tests/test_layer_state_only_hydration.py`: **87 passed** (60.43 s).
- `git diff --check -- tests/test_cancellation.py tests/test_live_single_file_reuse.py`: bez błędów.

## Classification and limits

- `DIRECT_EVIDENCE`: kod testowy i produkcyjny z anchorami, wynik pytest.
- `CODE_PATH_PROVED`: fallback bez hydrated engine indeksuje źródła i respektuje granicę zapisu; anulowanie przed nabyciem scoped lease blokuje wejście do obu analiz i nie zostawia zajętej dzierżawy.
- `UNKNOWN`: test scoped lease nie zajmuje dzierżawy przed zgłoszeniem anulowania, więc nie dowodzi anulowania workera już oczekującego na zajęty lease. Nie wolno wyciągać z niego takiego wniosku.

## Files changed

FILES_CHANGED:
- `tests/test_cancellation.py`
- `tests/test_live_single_file_reuse.py`

`walkthrough.md` stanowi raport bieżącego zadania.

## FULL_DIFFS / ACTUAL_DIFF

```diff
diff --git a/tests/test_cancellation.py b/tests/test_cancellation.py
index b651ef8..112179e 100644
--- a/tests/test_cancellation.py
+++ b/tests/test_cancellation.py
@@ -294,6 +294,64 @@ def test_layer_analysis__cancellation_respects_commit_boundary(
     assert cancelled_callbacks
 
 
+@pytest.mark.parametrize("operation", ["layer", "single_file"])
+def test_scoped_analysis__lease_cancellation_prevents_execution(
+    sample_repo, isolated_dirs, monkeypatch, operation
+):
+    from contextor.core.api.facade import ContextorFacade
+    from contextor.core.analysis.full_analysis_lease import (
+        acquire_full_analysis,
+        release_full_analysis,
+    )
+
+    cancellation_checks = []
+
+    def is_cancelled():
+        cancellation_checks.append(True)
+        return True
+
+    def unexpected_execution(*args, **kwargs):
+        pytest.fail("Scoped analysis entered execution after cancellation.")
+
+    monkeypatch.setattr(
+        ContextorFacade,
+        "_analyze_layer_uncoordinated",
+        staticmethod(unexpected_execution),
+    )
+    monkeypatch.setattr(
+        ContextorFacade,
+        "_analyze_single_file_uncoordinated",
+        staticmethod(unexpected_execution),
+    )
+
+    with pytest.raises(AnalysisCancelled):
+        if operation == "layer":
+            ContextorFacade.analyze_layer(
+                str(sample_repo),
+                str(sample_repo / "core"),
+                is_cancelled=is_cancelled,
+            )
+        else:
+            ContextorFacade.analyze_single_file(
+                str(sample_repo / "core" / "alpha.py"),
+                str(sample_repo),
+                is_cancelled=is_cancelled,
+            )
+
+    assert cancellation_checks
+
+    lease = acquire_full_analysis(
+        sample_repo,
+        owner="test_after_cancellation",
+        writer_kind="scoped_analysis",
+        timeout=0.0,
+    )
+    try:
+        assert lease is not None
+    finally:
+        release_full_analysis(lease)
+
+
 def test_checkpoint_is_a_noop_without_a_callback():
     checkpoint(None, "working")
 
diff --git a/tests/test_live_single_file_reuse.py b/tests/test_live_single_file_reuse.py
index 75858b5..93012e1 100644
--- a/tests/test_live_single_file_reuse.py
+++ b/tests/test_live_single_file_reuse.py
@@ -135,6 +135,93 @@ def test_single_file_state_only__cancellation_respects_commit_boundary(
     assert cancelled_callbacks
 
 
+@pytest.mark.parametrize("cancel_before_commit", [True, False])
+def test_single_file_fallback__cancellation_respects_commit_boundary(
+    sample_repo, isolated_dirs, monkeypatch, cancel_before_commit
+):
+    import json
+    import contextor.core.api.facade as facade_module
+    from contextor.core.errors import AnalysisCancelled
+
+    target = sample_repo / "core" / "alpha.py"
+
+    cancelled = False
+    hydration_calls = []
+    index_calls = []
+    writes = []
+    cancelled_callbacks = []
+
+    original_index = facade_module.build_index
+    original_save = facade_module.save_single_file_report
+    original_boundary = facade_module._StagedProgress.enter_non_cancellable_phase
+
+    def unavailable_state(*args, **kwargs):
+        return None
+
+    def unavailable_engine(*args, **kwargs):
+        hydration_calls.append(True)
+        return None
+
+    def observed_index(*args, **kwargs):
+        index_calls.append(True)
+        return original_index(*args, **kwargs)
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
+    monkeypatch.setattr(
+        facade_module, "resolve_authoritative_repository_state", unavailable_state
+    )
+    monkeypatch.setattr(facade_module, "hydrate_repository_engine", unavailable_engine)
+    monkeypatch.setattr(facade_module, "build_index", observed_index)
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
+    assert hydration_calls == [True]
+    assert index_calls
+    assert cancelled_callbacks
+
+
 def test_single_file_changed_target_falls_back_to_incremental_engine(
     sample_repo, isolated_dirs, monkeypatch
 ):
```
