# A04–A05-FINAL-I4 — DIRECT_EVIDENCE

## Kontrakt i zmiana

- `contextor/core/live_state/publication_receipt.py:15-27`: `committed_publication_key(repo_id, state_id, revision)` koduje wszystkie trzy składniki i wylicza SHA-256. Dla tego samego `repo_id` oraz `state_id` wzrost `revision` oznacza inną tożsamość generacji. Tożsamość nie wymaga różnicy timestampów.
- `contextor/core/api/facade.py:1096`: `state_id` pochodzi z datestampu o rozdzielczości sekundy. Poprzednia asercja różnicy `state_id` była nieuzasadniona dla dwóch szybkich przebiegów FULL.
- `tests/test_cancellation.py:123-125,208-219`: test importuje produkcyjny helper, potwierdza stały `repo_id` i różne klucze zatwierdzonych publikacji. Zachowano wzrost revision, odczyt trwałych metadanych i snapshotu oraz brak zapisu przy anulowaniu przed granicą.

## Wyniki

- `tests/test_cancellation.py tests/test_full_analysis_source_fingerprint_atomicity.py tests/test_live_single_file_reuse.py tests/test_layer_state_only_hydration.py`: **34 passed** (24.58 s).
- `git diff --check -- tests/test_cancellation.py`: bez błędów.

## Klasyfikacja i ograniczenia

- `DIRECT_EVIDENCE`: implementacja klucza, anchor testu i wynik pytest.
- `CONTRACT_PROVED`: zmiana revision przy stałym repo_id odróżnia klucze generacji także wtedy, gdy state_id jest takie samo.
- `UNKNOWN`: test nie mierzy czasu ani nie wymusza kolizji datestampów; kontrakt klucza nie wymaga takiej kolizji.

## Files changed

FILES_CHANGED:
- `tests/test_cancellation.py`

`walkthrough.md` stanowi raport bieżącego zadania.

## FULL_DIFFS / ACTUAL_DIFF

```diff
diff --git a/tests/test_cancellation.py b/tests/test_cancellation.py
index fa311e9..b651ef8 100644
--- a/tests/test_cancellation.py
+++ b/tests/test_cancellation.py
@@ -120,6 +120,9 @@ def test_full_analysis__cancellation_respects_commit_boundary(
         run_full_analysis_exclusive,
     )
     from contextor.core.api.facade import _StagedProgress
+    from contextor.core.live_state.publication_receipt import (
+        committed_publication_key,
+    )
     from contextor.core.live_state.store import (
         locked_committed_snapshot,
         read_metadata,
@@ -203,7 +206,16 @@ def test_full_analysis__cancellation_respects_commit_boundary(
 
         expected_metadata = saved_generations[0]
         assert expected_metadata.revision > metadata_before.revision
-        assert expected_metadata.state_id != metadata_before.state_id
+        assert expected_metadata.repo_id == metadata_before.repo_id
+        assert committed_publication_key(
+            expected_metadata.repo_id,
+            expected_metadata.state_id,
+            expected_metadata.revision,
+        ) != committed_publication_key(
+            metadata_before.repo_id,
+            metadata_before.state_id,
+            metadata_before.revision,
+        )
         assert read_metadata(cache) == expected_metadata
 
     with locked_committed_snapshot(
```
