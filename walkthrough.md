# CONTEXTOR — F8-I1-R1

Data: 2026-11-30
Zakres: osiem korekt kontraktów w sześciu plikach testowych.

## FILES_CHANGED

- tests/test_repository_storage_admission.py
- tests/test_cycle_semantics_optional_child_full_preview.py
- tests/test_original_worker_full_optional_receipt_optin.py
- tests/test_original_worker_full_partial_receipt_optin.py
- tests/test_original_worker_full_preparation_optin.py
- tests/test_original_worker_full_receipt_optin.py
- walkthrough.md — wyłącznie raport, wyłączony z FULL_DIFFS.

Przed etapem istniały lokalne modyfikacje CHANGELOG.md, audyt.txt i walkthrough.md. CHANGELOG.md oraz audyt.txt nie zostały dotknięte. Kod produkcyjny, konfiguracja i niezależny test test_full_analysis_source_fingerprint_atomicity.py nie zostały zmienione. Bez staging, commit, push, restartu, migracji i cleanup.

## EIGHT_CORRECTIONS

1. test_resolver_preserves_default_location: Windows sprawdza delegację do _ensure_default_windows_registry_root przez izolowany tmp_path; poza Windows oczekiwanie pochodzi od canonical _legacy_installation_registry_path. Usunięto wcześniejsze nieuzasadnione założenie resolve().
2. test_migration_default_preserves_lexical_location: Windows sprawdza _default_windows_registry_path bez wykonania legacy reset; poza Windows używa canonical _legacy_installation_registry_path.
3. test_optional_source_drift_fails_closed: oczekuje RuntimeError dla pkg.child i braku committed metadata.
4. test_optional_import_graph_drift_fails_closed: oczekuje RuntimeError dla pkg.child i braku committed metadata.
5. test_t08_source_drift_persists_without_receipt: oczekuje RuntimeError dla pkg.child i braku committed metadata.
6. test_t10_unavailable_preview_persists_ordinary_full[drift]: oczekuje RuntimeError dla a i braku committed metadata. Wariant missing_capture zachowuje dotychczasowe asercje zwykłego FULL.
7. test_p1d2f_t05_second_pass_source_drift_rejected: oczekuje RuntimeError dla helper i braku committed metadata.
8. test_p1d2i_t08_second_pass_source_drift_not_published: oczekuje RuntimeError dla helper i braku committed metadata.

DIRECT_EVIDENCE: wcześniejsze F8-D1 wykazało, że FileState SHA-256 jest obliczany po opcjonalnym drugim przebiegu, a guard porównuje go z fingerprintem pierwszego indeksu przed save_engine_state i LIVE. Dla nowych izolowanych repozytoriów read_metadata(repo_cache_dir(root)) pozostaje None. Korekty nie usuwają ani nie obchodzą guardu.

## TARGETED_TEST_RESULTS

Polecenie: .venv/Scripts/python.exe -m pytest -q tests/test_repository_storage_admission.py tests/test_private_default_registry_root.py tests/test_cycle_semantics_optional_child_full_preview.py tests/test_original_worker_full_optional_receipt_optin.py tests/test_original_worker_full_partial_receipt_optin.py tests/test_original_worker_full_preparation_optin.py tests/test_original_worker_full_receipt_optin.py tests/test_full_analysis_source_fingerprint_atomicity.py

CPython 3.15.2; 91 passed in 51.63s; exit code 0. Obejmuje osiem wskazanych przypadków i niezależny test zachowania poprzedniej generacji. FULL suite nie uruchomiono.

## FULL_DIFFS

~~~diff
diff --git a/tests/test_cycle_semantics_optional_child_full_preview.py b/tests/test_cycle_semantics_optional_child_full_preview.py
index b4d5b11..ea0de12 100644
--- a/tests/test_cycle_semantics_optional_child_full_preview.py
+++ b/tests/test_cycle_semantics_optional_child_full_preview.py
@@ -4,6 +4,9 @@ from dataclasses import replace
 
 import pytest
 
+from contextor.core.live_state.store import read_metadata
+from contextor.core.paths import repo_cache_dir
+
 import contextor.core.api.facade as facade_module
 
 from contextor.core.api.facade import ContextorFacade
@@ -222,22 +225,17 @@ def test_optional_source_drift_fails_closed(
         facade_module, "index_repository", drifted
     )
 
-    result = _run(
-        root,
-        cycle_source_preparation_preview=True,
-        cycle_source_selection="OPTIONAL_NAMED_CHILDREN",
-    )
-
-    preview = result.cycle_source_preparation_preview
-
-    assert preview.status == "UNAVAILABLE"
-    assert preview.reason == "VERIFY_REINDEX_SOURCE_CHANGED"
-    assert preview.manifest is None
-    assert preview.source_selection == "OPTIONAL_NAMED_CHILDREN"
+    with pytest.raises(
+        RuntimeError,
+        match=r"^Source changed during full analysis: pkg\.child$",
+    ):
+        _run(
+            root,
+            cycle_source_preparation_preview=True,
+            cycle_source_selection="OPTIONAL_NAMED_CHILDREN",
+        )
 
-    state, _ = _persisted(root)
-    assert state.cycle_source_publication is None
-    assert state.cycle_partial_source_publication is None
+    assert read_metadata(repo_cache_dir(root)) is None
 
 
 def test_optional_import_graph_drift_fails_closed(
@@ -257,22 +255,17 @@ def test_optional_import_graph_drift_fails_closed(
         facade_module, "index_repository", drifted
     )
 
-    result = _run(
-        root,
-        cycle_source_preparation_preview=True,
-        cycle_source_selection="OPTIONAL_NAMED_CHILDREN",
-    )
-
-    preview = result.cycle_source_preparation_preview
-
-    assert preview.status == "UNAVAILABLE"
-    assert preview.reason == "VERIFY_REINDEX_GRAPH_CHANGED"
-    assert preview.manifest is None
-    assert preview.source_selection == "OPTIONAL_NAMED_CHILDREN"
+    with pytest.raises(
+        RuntimeError,
+        match=r"^Source changed during full analysis: pkg\.child$",
+    ):
+        _run(
+            root,
+            cycle_source_preparation_preview=True,
+            cycle_source_selection="OPTIONAL_NAMED_CHILDREN",
+        )
 
-    state, _ = _persisted(root)
-    assert state.cycle_source_publication is None
-    assert state.cycle_partial_source_publication is None
+    assert read_metadata(repo_cache_dir(root)) is None
 
 
 def test_legacy_default_source_selection_unchanged(
diff --git a/tests/test_original_worker_full_optional_receipt_optin.py b/tests/test_original_worker_full_optional_receipt_optin.py
index 21d94b6..587251f 100644
--- a/tests/test_original_worker_full_optional_receipt_optin.py
+++ b/tests/test_original_worker_full_optional_receipt_optin.py
@@ -6,6 +6,9 @@ from dataclasses import replace
 
 import pytest
 
+from contextor.core.live_state.store import read_metadata
+from contextor.core.paths import repo_cache_dir
+
 import contextor.core.api.facade as facade_module
 import contextor.core.analysis.state_manager as state_manager
 import contextor.core.cycle_semantics.original_worker_preparation as preparation_module
@@ -269,16 +272,13 @@ def test_t08_source_drift_persists_without_receipt(
         drifted,
     )
 
-    result = _full(root, publication=True)
-    state, metadata = _persisted(root)
-
-    assert result.cycle_source_preparation_preview.status == "UNAVAILABLE"
-    assert result.cycle_source_preparation_preview.reason == (
-        "VERIFY_REINDEX_SOURCE_CHANGED"
-    )
+    with pytest.raises(
+        RuntimeError,
+        match=r"^Source changed during full analysis: pkg\.child$",
+    ):
+        _full(root, publication=True)
 
-    assert state.cycle_optional_source_publication is None
-    assert not _verified(state, metadata)
+    assert read_metadata(repo_cache_dir(root)) is None
 
 
 def test_t09_forged_manifest_not_forwarded(
diff --git a/tests/test_original_worker_full_partial_receipt_optin.py b/tests/test_original_worker_full_partial_receipt_optin.py
index 37c97ae..5e792af 100644
--- a/tests/test_original_worker_full_partial_receipt_optin.py
+++ b/tests/test_original_worker_full_partial_receipt_optin.py
@@ -7,6 +7,9 @@ from dataclasses import replace
 
 import pytest
 
+from contextor.core.live_state.store import read_metadata
+from contextor.core.paths import repo_cache_dir
+
 import contextor.core.api.facade as facade_module
 import contextor.core.analysis.state_manager as state_manager
 import contextor.core.cycle_semantics.original_worker_preparation as preparation_module
@@ -186,6 +189,16 @@ def test_t10_unavailable_preview_persists_ordinary_full(
             (root / "a.py").write_bytes(b"import b\nvalue = 300\n")
         return original(*args, **kwargs)
     monkeypatch.setattr(facade_module, "index_repository", changed)
+    if failure == "drift":
+        with pytest.raises(
+            RuntimeError,
+            match=r"^Source changed during full analysis: a$",
+        ):
+            _full(root, preview=True, partial=True)
+
+        assert read_metadata(repo_cache_dir(root)) is None
+        return
+
     result = _full(root, preview=True, partial=True)
     assert result.cycle_source_preparation_preview.status == "UNAVAILABLE"
     state, metadata = _persisted(root)
diff --git a/tests/test_original_worker_full_preparation_optin.py b/tests/test_original_worker_full_preparation_optin.py
index 98ed54f..3b020e7 100644
--- a/tests/test_original_worker_full_preparation_optin.py
+++ b/tests/test_original_worker_full_preparation_optin.py
@@ -239,19 +239,13 @@ def test_p1d2f_t05_second_pass_source_drift_rejected(
         drifted,
     )
 
-    _, result = _full(root, preview=True)
-
-    prepared = result.cycle_source_preparation_preview
+    with pytest.raises(
+        RuntimeError,
+        match=r"^Source changed during full analysis: helper$",
+    ):
+        _full(root, preview=True)
 
-    assert prepared.status == "UNAVAILABLE"
-    assert prepared.reason == (
-        "VERIFY_REINDEX_SOURCE_CHANGED"
-    )
-    assert prepared.manifest is None
-    assert prepared.source_modules == ()
-
-    state = _stored(root)
-    assert state.cycle_source_publication is None
+    assert read_metadata(repo_cache_dir(root)) is None
 
 
 def test_p1d2f_t06_second_pass_exception_fails_closed(
diff --git a/tests/test_original_worker_full_receipt_optin.py b/tests/test_original_worker_full_receipt_optin.py
index c18e6fe..ca79017 100644
--- a/tests/test_original_worker_full_receipt_optin.py
+++ b/tests/test_original_worker_full_receipt_optin.py
@@ -281,20 +281,17 @@ def test_p1d2i_t08_second_pass_source_drift_not_published(
         drifted,
     )
 
-    result = _run(
-        root,
-        preview=True,
-        publication=True,
-    )
-
-    preview = result.cycle_source_preparation_preview
-
-    assert preview.status == "UNAVAILABLE"
-    assert preview.reason == "VERIFY_REINDEX_SOURCE_CHANGED"
-    assert preview.manifest is None
+    with pytest.raises(
+        RuntimeError,
+        match=r"^Source changed during full analysis: helper$",
+    ):
+        _run(
+            root,
+            preview=True,
+            publication=True,
+        )
 
-    state, _metadata = _persisted(root)
-    assert state.cycle_source_publication is None
+    assert read_metadata(repo_cache_dir(root)) is None
 
 
 def test_p1d2i_t09_invalid_manifest_rejects_store_commit(
diff --git a/tests/test_repository_storage_admission.py b/tests/test_repository_storage_admission.py
index 7efd514..6403e8a 100644
--- a/tests/test_repository_storage_admission.py
+++ b/tests/test_repository_storage_admission.py
@@ -194,22 +194,25 @@ def test_provider_preserves_dynamic_configuration(
 
 
 def test_resolver_preserves_default_location(
-    monkeypatch,
+    monkeypatch, tmp_path,
 ):
-    from pathlib import Path
-
     monkeypatch.delenv(
         "CONTEXTOR_REGISTRY_DIR",
         raising=False,
     )
 
-    expected = (
-        Path(repository_storage.__file__)
-        .resolve()
-        .parents[2]
-        / ".contextor"
-        / "repositories"
-    )
+    if os.name == "nt":
+        expected = tmp_path / "private-registry"
+        monkeypatch.setattr(
+            repository_storage,
+            "_ensure_default_windows_registry_root",
+            lambda: expected,
+        )
+    else:
+        expected = (
+            repository_storage
+            ._legacy_installation_registry_path()
+        )
 
     assert (
         repository_storage
@@ -476,22 +479,30 @@ def test_migration_path_preserves_parent_components(
 
 
 def test_migration_default_preserves_lexical_location(
-    monkeypatch,
+    monkeypatch, tmp_path,
 ):
-    from pathlib import Path
-
     monkeypatch.delenv(
         "CONTEXTOR_REGISTRY_DIR",
         raising=False,
     )
 
-    expected = (
-        Path(repository_storage.__file__)
-        .absolute()
-        .parents[2]
-        / ".contextor"
-        / "repositories"
-    )
+    if os.name == "nt":
+        expected = tmp_path / "private-registry"
+        monkeypatch.setattr(
+            repository_storage,
+            "_default_windows_registry_path",
+            lambda: expected,
+        )
+        monkeypatch.setattr(
+            repository_storage,
+            "_assert_legacy_registry_reset",
+            lambda: None,
+        )
+    else:
+        expected = (
+            repository_storage
+            ._legacy_installation_registry_path()
+        )
 
     assert (
         repository_storage
~~~

## VERDICT

TARGETED_PASS. Osiem wskazanych korekt zostało wdrożonych bez zmian produkcji; 91 testów celowanych przechodzi. Brak nowych niezgodności w tym zakresie. Zatrzymuję się po etapie i czekam na „proceduj”.
