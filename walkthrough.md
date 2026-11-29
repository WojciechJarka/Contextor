# P17-F3-FINAL-I1 — disable unsafe startup cache deletion

## FILES_CHANGED

- `contextor/core/paths.py`
- `tests/test_paths_and_cache.py`
- `walkthrough.md` — tylko raport, poza FULL_DIFFS.

## CONTRACT_PROVED

- `prune_startup_caches()` zachowuje dotychczasowy format trzech sekcji wynikowych. Nadal wywołuje `prune_orphaned_repository_caches()`, która nie usuwa repo-ID cache. Dla superseded legacy i test cache zwraca puste wyniki bez wywołania destrukcyjnych funkcji.
- Test z rzeczywistymi katalogami w `tmp_path` zachowuje legacy cache oraz repo-ID cache mimo obecności niepoprawnego `engine_state.meta.json` z zawartością `{}`. Drugi test przechwytuje bezpośrednie funkcje cleanup i potwierdza, że startup ich nie wywołuje.
- Bezpośrednie funkcje `prune_superseded_legacy_repo_caches` i `prune_test_cache_entries` oraz ich wcześniejsze testy pozostają bez zmian. Nie zmieniono migratora, ACL, routingu ani admission.
- **LIMITATION:** Bezpośredni caller tych dwóch funkcji nadal może uruchomić ich dotychczasowy destrukcyjny kontrakt. Ten etap wyłącza je tylko z automatycznego startupu, zgodnie z zadanym zakresem.

## TEST_RESULTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_paths_and_cache.py`: **13 passed**, exit 0.
- `git diff --check`: exit 0; ostrzeżenia Git o przyszłej konwersji LF/CRLF, bez błędów whitespace.
- Nie uruchomiono produkcyjnego cleanup ani FULL suite.

## FULL_DIFFS

```diff
diff --git a/contextor/core/paths.py b/contextor/core/paths.py
index a7d8e78..3af64ed 100644
--- a/contextor/core/paths.py
+++ b/contextor/core/paths.py
@@ -278,12 +278,20 @@ def prune_superseded_legacy_repo_caches() -> dict[str, list[str]]:
 
 
 def prune_startup_caches() -> dict[str, dict[str, list[str]]]:
-    """Run the safe cache cleanup policy used when desktop Contextor starts."""
+    """Run startup cleanup without deleting unverified cache data.
+
+    Neither a missing registry identity, the presence of a
+    snapshot metadata file, nor a test-like directory name
+    establishes that a cache directory may be deleted.
+    """
+    empty_result = lambda: {"removed": [], "errors": []}
 
     return {
-        "orphaned_repository_caches": prune_orphaned_repository_caches(),
-        "superseded_legacy_repo_caches": prune_superseded_legacy_repo_caches(),
-        "test_cache_entries": prune_test_cache_entries(),
+        "orphaned_repository_caches": (
+            prune_orphaned_repository_caches()
+        ),
+        "superseded_legacy_repo_caches": empty_result(),
+        "test_cache_entries": empty_result(),
     }
 
 
diff --git a/tests/test_paths_and_cache.py b/tests/test_paths_and_cache.py
index df28c19..cb9faef 100644
--- a/tests/test_paths_and_cache.py
+++ b/tests/test_paths_and_cache.py
@@ -118,23 +118,99 @@ def test_startup_preserves_repo_id_cache_when_registry_is_empty(
     )
 
 
-def test_startup_cleanup_removes_only_pytest_cache_directories(tmp_path, monkeypatch):
+def test_startup_preserves_cache_without_deletion_authority(
+    tmp_path, monkeypatch
+):
     cache_root = tmp_path / "cache"
-    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache_root))
-    test_cache = cache_root / "test_symbol_lookup0-0123456789abcdef"
-    real_cache = cache_root / "Spiral-Prophet_Repo-0123456789abcdef"
-    for directory in (test_cache, real_cache):
-        directory.mkdir(parents=True)
-        (directory / "marker.txt").write_text("cache", encoding="utf-8")
+
+    monkeypatch.setenv(
+        "CONTEXTOR_CACHE_DIR",
+        str(cache_root),
+    )
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(tmp_path / "registry"),
+    )
+
+    repo = tmp_path / "test_repo"
+    repo.mkdir()
+
+    registry = PersistentIdentityRegistry(str(repo))
+
+    legacy = legacy_repo_cache_dir(repo)
+    legacy.mkdir(parents=True)
+
+    legacy_marker = legacy / "important.json"
+    legacy_marker.write_bytes(b"preserve")
+
+    current = (
+        cache_root
+        / "repositories"
+        / registry.repo_id
+    )
+    current.mkdir(parents=True)
+
+    # Metadata existence is not proof of a valid
+    # committed generation.
+    (current / "engine_state.meta.json").write_bytes(
+        b"{}"
+    )
+
+    current_marker = current / "important.json"
+    current_marker.write_bytes(b"preserve")
 
     result = prune_startup_caches()
 
+    assert result == {
+        "orphaned_repository_caches": {
+            "removed": [],
+            "errors": [],
+        },
+        "superseded_legacy_repo_caches": {
+            "removed": [],
+            "errors": [],
+        },
+        "test_cache_entries": {
+            "removed": [],
+            "errors": [],
+        },
+    }
+
+    assert legacy_marker.read_bytes() == b"preserve"
+    assert current_marker.read_bytes() == b"preserve"
+
+
+def test_startup_does_not_invoke_unsafe_cleanup(
+    monkeypatch,
+):
+    from contextor.core import paths
+
+    def unexpected_cleanup():
+        pytest.fail(
+            "Unsafe destructive cleanup invoked at startup"
+        )
+
+    monkeypatch.setattr(
+        paths,
+        "prune_superseded_legacy_repo_caches",
+        unexpected_cleanup,
+    )
+    monkeypatch.setattr(
+        paths,
+        "prune_test_cache_entries",
+        unexpected_cleanup,
+    )
+
+    result = paths.prune_startup_caches()
+
+    assert result["superseded_legacy_repo_caches"] == {
+        "removed": [],
+        "errors": [],
+    }
     assert result["test_cache_entries"] == {
-        "removed": [test_cache.name],
+        "removed": [],
         "errors": [],
     }
-    assert not test_cache.exists()
-    assert real_cache.is_dir()
 
 
 def test_superseded_legacy_cache_requires_matching_registry_and_snapshot(
```

## VERDICT

**PASS** — automatyczny startup nie wykonuje dwóch cleanupów, których warunki usunięcia danych nie były zweryfikowane. Ocena dotyczy tylko F3-FINAL-I1.
