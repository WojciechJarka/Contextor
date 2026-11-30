# A04-I1 — DIRECT_EVIDENCE

## Findings / action

`contextor/core/api/facade.py:511-548` przed zmianą podnosił `AnalysisCancelled` przy `progress.begin`, gdy callback zwracał `False`. `ContextorFacade.analyze_project` sprawdza fingerprinty plików w `:1594-1624`, po czym wywołuje trwałe `save_engine_state :1627-1637`, LIVE publish w `:1688-1707` i jeszcze `progress.begin("Finalizing analysis") :1834`. Zatem anulowanie przez `False` przy finalizacji mogło zostać zgłoszone po skutecznym commit/publish. Przed zapisem dodano jednorazowy checkpoint, który jeszcze może anulować; po jego przejściu `_StagedProgress` nadal wywołuje callback, lecz nie interpretuje jego `False` jako anulowania. Wyjątek callbacka nadal propaguje. Skalowanie, numeracja i istniejące końcowe wywołania pozostały bez zmian.

**Granica semantyczna:** ochrona dotyczy anulowania sygnalizowanego wartością `False` przez callback `_StagedProgress`. Nie neutralizuje wyjątków rzuconych przez callback ani błędów zapisu/publikacji. Nie zmieniono ścieżek layer/single-file, statusów MCP, lease, receiptów ani shutdownu. Checkpoint jest po walidacji źródeł i bezpośrednio przed `save_engine_state`; istniejące wcześniejsze zapisy raportów z `execute_global_pipeline` nie są objęte tą granicą.

## Tests / evidence

`\.venv\Scripts\python.exe -m pytest -q tests/test_cancellation.py tests/test_full_analysis_coordination.py::test_cancellation_during_wait tests/test_full_analysis_coordination.py::test_admission_cancellation_does_not_leak_locks tests/test_full_analysis_coordination.py::test_lease_is_held_during_publication tests/test_full_analysis_coordination.py::test_full_facade_acknowledges_already_installed_under_writer_lease tests/test_full_analysis_source_fingerprint_atomicity.py tests/test_async_publication_receipt.py` — **26 passed**, exit 0. Nowe testy obejmują odmowę przed commit, dalsze callbacki i brak anulowania po commit oraz propagację wyjątku callbacka. `git diff --check` dla zmienionych plików: exit 0.

Contextor MCP `get_symbol_implementation` początkowo zwrócił `stale_source`, revision 18, `workspace_sync=out_of_sync`; późniejszy selektywny odczyt obu zmienionych symboli zwrócił `resolved`, revision 20, `workspace_sync=verified` (`_StagedProgress` linie 506–561; `ContextorFacade.analyze_project` 571–1860). To dowodzi zgodności source z aktualną kanoniczną migawką tego pliku, nie załadowania kodu przez już działający serwer MCP. Nie wykonano FULL scan ani restartu backendu.

**DIRECT_EVIDENCE:** source, test output i MCP freshness. **CODE_PATH_PROVED:** `False` z końcowego `progress.begin` po granicy nie podnosi `AnalysisCancelled`. **CONTRACT_PROVED:** wybrane focused testy; brak testu end-to-end z anulowaniem dokładnie po skutecznym realnym publish. **UNKNOWN:** runtime adoption w działającym procesie, skutki uboczne wyjątków callbacka po commit. Zmiana facade wymaga reloadu runtime przed certyfikacją zachowania działającego MCP. Następny etap po `proceduj`.

`FILES_CHANGED` (poza walkthrough.md):

- `contextor/core/api/facade.py`
- `tests/test_cancellation.py`

## ACTUAL_DIFF / FULL_DIFFS

```diff
diff --git a/contextor/core/api/facade.py b/contextor/core/api/facade.py
index 6432926..85e9ad4 100644
--- a/contextor/core/api/facade.py
+++ b/contextor/core/api/facade.py
@@ -514,6 +514,16 @@ class _StagedProgress:
         self._current_stage = 0
         self._label = "Preparing analysis"
         self._log = log
+        self._cancellation_enabled = True
+
+    def enter_non_cancellable_phase(self) -> None:
+        if not self._cancellation_enabled:
+            return
+
+        if not self._emit(0.0, self._label):
+            raise AnalysisCancelled()
+
+        self._cancellation_enabled = False
 
     def begin(self, label: str):
         """Start a stage and return its bounded item-level progress callback."""
@@ -545,7 +555,10 @@ class _StagedProgress:
         total = self._total_stages * self._SCALE
         message = f"Step {self._current_stage}/{self._total_stages}: {self._label} — {detail}"
         result = self._callback(completed, total, message)
-        return result is not False
+        return (
+            not self._cancellation_enabled
+            or result is not False
+        )
 
 
 class ContextorFacade:
@@ -1623,6 +1636,7 @@ class ContextorFacade:
                         f"{module_id}"
                     )
 
+            progress.enter_non_cancellable_phase()
             component_started = time.monotonic()
             meta = save_engine_state(
                 state,
diff --git a/tests/test_cancellation.py b/tests/test_cancellation.py
index fa35633..3b6317c 100644
--- a/tests/test_cancellation.py
+++ b/tests/test_cancellation.py
@@ -35,6 +35,53 @@ def test_checkpoint_raises_when_cancelled():
         checkpoint(lambda *_: False, "working")
 
 
+def test_staged_progress_rejects_cancellation_before_commit():
+    from contextor.core.api.facade import _StagedProgress
+
+    progress = _StagedProgress(lambda *_: False, total_stages=2)
+
+    with pytest.raises(AnalysisCancelled):
+        progress.enter_non_cancellable_phase()
+
+
+def test_staged_progress_preserves_progress_after_commit():
+    from contextor.core.api.facade import _StagedProgress
+
+    cancelled = False
+    calls = []
+
+    def callback(*args):
+        calls.append(args)
+        return not cancelled
+
+    progress = _StagedProgress(callback, total_stages=2)
+    progress.begin("Preparing")
+
+    progress.enter_non_cancellable_phase()
+
+    cancelled = True
+    previous_count = len(calls)
+
+    items = progress.begin("Finalizing")
+    assert items(1, 2, "item") is True
+    progress.finish()
+
+    assert len(calls) == previous_count + 3
+    assert calls[-1][0] == calls[-1][1]
+
+
+def test_staged_progress_does_not_swallow_callback_failure():
+    from contextor.core.api.facade import _StagedProgress
+
+    def callback(*args):
+        raise RuntimeError("callback failed")
+
+    progress = _StagedProgress(callback, total_stages=2)
+
+    with pytest.raises(RuntimeError, match="callback failed"):
+        progress.enter_non_cancellable_phase()
+
+
 def test_checkpoint_is_a_noop_without_a_callback():
     checkpoint(None, "working")
 
```
