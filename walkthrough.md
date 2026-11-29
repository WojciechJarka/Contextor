# P17-F3-FINAL-I2 — remove unauthorized cache deletion

## FILES_CHANGED

- `contextor/core/paths.py`
- `tests/test_paths_and_cache.py`
- `walkthrough.md` — tylko raport, poza FULL_DIFFS.

## TEST_RESULTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_paths_and_cache.py`: **14 passed**, exit 0.
- Testy obejmują bezpośrednie wywołania obu funkcji cleanup i automatyczny startup. Fixture używają wyłącznie katalogów tymczasowych.
- Nie uruchomiono produkcyjnego cleanup, migracji ani FULL suite.

## CONTRACT_PROVED

- `prune_superseded_legacy_repo_caches()` i `prune_test_cache_entries()` zwracają `{"removed": [], "errors": []}` bez operacji na katalogach. Testy zachowują bajty markerów legacy cache mimo niepoprawnego pliku metadata i nazwy repo `test_repo`.
- `prune_startup_caches()` pozostaje z poprzedniego I1: zachowuje trzy sekcje wyniku, nie wywołuje destrukcyjnych cleanupów. `prune_orphaned_repository_caches()` także zachowuje repo-ID cache.
- `repo_cache_dir()` i `legacy_repo_cache_dir()` nie były zmieniane; ich istniejące testy z pliku przeszły. Usunięto martwy regex `_TEST_CACHE_DIRECTORY` oraz importy `re` i `shutil`, których pozostały kod `paths.py` nie używa. Nie dodano wyjątków zależnych od konkretnych repozytoriów.
- **LIMITATION:** Weryfikacja dotyczy kontraktu funkcji i testów izolowanych. Nie uruchomiono aktywnego Desktop/LIVE ani produkcyjnego cache.

## FULL_DIFFS

```diff
diff --git a/contextor/core/paths.py b/contextor/core/paths.py
index 3af64ed..6d5915c 100644
--- a/contextor/core/paths.py
+++ b/contextor/core/paths.py
@@ -15,8 +15,6 @@ Rules enforced here:
 
 import hashlib
 import os
-import re
-import shutil
 from pathlib import Path
 
 # ==========================================================
@@ -217,64 +215,23 @@ def prune_orphaned_repository_caches() -> dict[str, list[str]]:
     return {"removed": [], "errors": []}
 
 
-_TEST_CACHE_DIRECTORY = re.compile(
-    r"^(?:test_.+|test_repo|repo|RealMcpLiveTest|TestRepoLive)-[0-9a-f]{16}$",
-    re.IGNORECASE,
-)
-
-
 def prune_test_cache_entries() -> dict[str, list[str]]:
-    """Remove legacy cache directories created by pytest temporary repositories."""
-
-    cache_root = app_cache_dir()
-    result = {"removed": [], "errors": []}
-    if not cache_root.is_dir():
-        return result
-    resolved_root = cache_root.resolve()
-    for candidate in cache_root.iterdir():
-        if not candidate.is_dir() or not _TEST_CACHE_DIRECTORY.fullmatch(candidate.name):
-            continue
-        resolved_candidate = candidate.resolve()
-        if resolved_candidate.parent != resolved_root:
-            result["errors"].append(f"unsafe cache path: {resolved_candidate}")
-            continue
-        try:
-            shutil.rmtree(resolved_candidate)
-            result["removed"].append(candidate.name)
-        except OSError as exc:
-            result["errors"].append(f"{candidate.name}: {exc}")
-    return result
+    """Preserve caches regardless of repository name.
+
+    A test-like directory name is not evidence that the
+    directory belongs to a disposable test fixture.
+    """
+    return {"removed": [], "errors": []}
 
 
 def prune_superseded_legacy_repo_caches() -> dict[str, list[str]]:
-    """Remove path-keyed caches only after the same registered root has a snapshot by ID."""
-
-    from contextor.core.repository_identity import registered_repository_identities
-
-    cache_root = app_cache_dir()
-    result = {"removed": [], "errors": []}
-    if not cache_root.is_dir():
-        return result
-    resolved_root = cache_root.resolve()
-    for identity in registered_repository_identities():
-        legacy = legacy_repo_cache_dir(identity.root_path)
-        current = cache_root / "repositories" / identity.repo_id
-        if not legacy.is_dir() or legacy == current:
-            continue
-        # A modern cache directory alone is not proof of a completed handoff.
-        # Keep the legacy parse cache until a complete revisioned snapshot exists.
-        if not (current / "engine_state.meta.json").is_file():
-            continue
-        resolved_legacy = legacy.resolve()
-        if resolved_legacy.parent != resolved_root:
-            result["errors"].append(f"unsafe cache path: {resolved_legacy}")
-            continue
-        try:
-            shutil.rmtree(resolved_legacy)
-            result["removed"].append(legacy.name)
-        except OSError as exc:
-            result["errors"].append(f"{legacy.name}: {exc}")
-    return result
+    """Preserve legacy caches without verified deletion authority.
+
+    The existence of engine_state.meta.json does not establish
+    that a complete, usable committed generation supersedes
+    the legacy cache.
+    """
+    return {"removed": [], "errors": []}
 
 
 def prune_startup_caches() -> dict[str, dict[str, list[str]]]:
diff --git a/tests/test_paths_and_cache.py b/tests/test_paths_and_cache.py
index cb9faef..4bcc5fb 100644
--- a/tests/test_paths_and_cache.py
+++ b/tests/test_paths_and_cache.py
@@ -213,33 +213,60 @@ def test_startup_does_not_invoke_unsafe_cleanup(
     }
 
 
-def test_superseded_legacy_cache_requires_matching_registry_and_snapshot(
+def test_legacy_cache_is_preserved_without_verified_handoff(
     tmp_path, monkeypatch
 ):
     cache_root = tmp_path / "cache"
-    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache_root))
-    migrated_repo = tmp_path / "migrated"
-    incomplete_repo = tmp_path / "incomplete"
-    unknown_repo = tmp_path / "unknown"
-    for repo in (migrated_repo, incomplete_repo, unknown_repo):
-        repo.mkdir()
-    migrated = PersistentIdentityRegistry(str(migrated_repo))
-    incomplete = PersistentIdentityRegistry(str(incomplete_repo))
-    migrated_legacy = legacy_repo_cache_dir(migrated_repo)
-    incomplete_legacy = legacy_repo_cache_dir(incomplete_repo)
-    unknown_legacy = legacy_repo_cache_dir(unknown_repo)
-    for directory in (migrated_legacy, incomplete_legacy, unknown_legacy):
-        directory.mkdir(parents=True)
-    current = cache_root / "repositories" / migrated.repo_id
+    monkeypatch.setenv(
+        "CONTEXTOR_CACHE_DIR",
+        str(cache_root),
+    )
+
+    repo = tmp_path / "repository"
+    repo.mkdir()
+
+    registry = PersistentIdentityRegistry(str(repo))
+
+    legacy = legacy_repo_cache_dir(repo)
+    legacy.mkdir(parents=True)
+    marker = legacy / "important.json"
+    marker.write_bytes(b"preserve")
+
+    current = cache_root / "repositories" / registry.repo_id
     current.mkdir(parents=True)
-    (current / "engine_state.meta.json").write_text("{}", encoding="utf-8")
+
+    (current / "engine_state.meta.json").write_bytes(b"{}")
 
     result = prune_superseded_legacy_repo_caches()
 
-    assert result == {"removed": [migrated_legacy.name], "errors": []}
-    assert not migrated_legacy.exists()
-    assert incomplete_legacy.is_dir()
-    assert unknown_legacy.is_dir()
+    assert result == {"removed": [], "errors": []}
+    assert marker.read_bytes() == b"preserve"
+
+
+def test_direct_test_cache_cleanup_preserves_real_repositories(
+    tmp_path, monkeypatch
+):
+    from contextor.core.paths import prune_test_cache_entries
+
+    cache_root = tmp_path / "cache"
+    monkeypatch.setenv(
+        "CONTEXTOR_CACHE_DIR",
+        str(cache_root),
+    )
+
+    repo = tmp_path / "test_repo"
+    repo.mkdir()
+
+    legacy = legacy_repo_cache_dir(repo)
+    legacy.mkdir(parents=True)
+
+    marker = legacy / "important.json"
+    marker.write_bytes(b"preserve")
+
+    result = prune_test_cache_entries()
+
+    assert result == {"removed": [], "errors": []}
+    assert marker.read_bytes() == b"preserve"
 
 
 def test_cache_roundtrip(tmp_path, monkeypatch):
```

## VERDICT

**PASS** — bezpośrednie i startupowe ścieżki wskazanych cleanupów zachowują cache, przy niezmienionym formacie wyników.
