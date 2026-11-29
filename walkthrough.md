# P17-F3-RUNTIME-I1 — accept valid metadata-only identities

## FILES_CHANGED

- contextor/core/registry_migration_inventory.py
- tests/test_registry_migration_inventory.py
- tests/test_registry_root_inventory.py
- walkthrough.md — tylko raport, poza FULL_DIFFS.

## CONTRACT_PROVED

- inspect_registry_for_migration dopuszcza wyłącznie zestaw JSON z samym repo.meta.json albo pełny zestaw REGISTRY_JSON_FILES. Częściowy zestaw nadal jest odrzucany. Opcjonalny .lock pozostaje dozwolonym artefaktem, lecz nie wchodzi do inventory.files.
- Kontrola transaction.tmp, *.json.tmp, nieznanych plików, typów wpisów, identity, ponownych hashy i końcowej listy wpisów pozostaje. Walidacja mapowań module/artifact działa dla pełnego zestawu; wariant metadata-only nie ma tych rejestrów do walidacji.
- inventory.files wymienia tylko rzeczywiście obecne JSON. Istniejący _copy_registry_payload iteruje po tym evidence, tworzy prywatny katalog każdej identity, kopiuje wskazane bajty i porównuje finalne inventory źródła oraz celu. Nie wywołuje ensure_initialized ani recovery i nie przydziela repo_id. registry_root_payload_matches porównuje każdą identity i listę jej plików, więc pominięcie metadata-only jest wykrywane.
- Nowe testy potwierdzają meta-only z .lock i bez niego, niezmienność bajtów źródła podczas inventory, odmowę częściowego zestawu, odmowę niedokończonej transakcji, mieszany root i wykrycie brakującej metadata-only identity. Wcześniejsze testy pełnej identity i copy przechodzą.

## TEST_RESULTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_registry_migration_inventory.py tests/test_registry_root_inventory.py tests/test_registry_migration_copy.py tests/test_registry_migration.py`: **73 passed**, exit 0.
- `git diff --check`: exit 0; tylko ostrzeżenia Git o przyszłej konwersji LF/CRLF.
- Testy korzystały z fixture w tmp_path. Nie wykonano produkcyjnej migracji, recovery, inicjalizacji aktywnych rejestrów ani FULL suite.

## LIMITATIONS

- Nie wykonano osobnego rzeczywistego kopiowania mieszanej metadata-only/full domeny; poprawność tej ścieżki wynika z aktualnego kodu generującego evidence i iterującego po nim oraz z testu porównania inventory. Nie stanowi to dowodu autentyczności historycznej identity.
- Wcześniejsze niezacommitowane zmiany paths.py, registry_migration.py i ich testów pozostawiono bez ingerencji.

## FULL_DIFFS

```diff
diff --git a/contextor/core/registry_migration_inventory.py b/contextor/core/registry_migration_inventory.py
index 0b069b8..249e98d 100644
--- a/contextor/core/registry_migration_inventory.py
+++ b/contextor/core/registry_migration_inventory.py
@@ -173,7 +173,12 @@ def inspect_registry_for_migration(
                 "Registry contains an unfinished transaction"
             )
 
-        if not REGISTRY_JSON_FILES <= names:
+        present_json = names & REGISTRY_JSON_FILES
+
+        if present_json not in (
+            {"repo.meta.json"},
+            REGISTRY_JSON_FILES,
+        ):
             raise RegistryMigrationError(
                 "Registry is missing required files"
             )
@@ -204,7 +209,7 @@ def inspect_registry_for_migration(
         evidence = []
         payloads = {}
 
-        for name in sorted(REGISTRY_JSON_FILES):
+        for name in sorted(present_json):
             data = _read_stable_file(directory / name)
 
             try:
@@ -239,29 +244,30 @@ def inspect_registry_for_migration(
                 "Repository identity is inconsistent"
             ) from exc
 
-        for kind in ("module", "artifact"):
-            registry = payloads[f"{kind}_registry.json"]
-            forward = registry.get("path_to_id")
-            reverse = registry.get("id_to_path")
-
-            if not isinstance(forward, dict) or not isinstance(
-                reverse, dict
-            ):
-                raise RegistryMigrationError(
-                    f"Invalid {kind} registry mappings"
-                )
-
-            if (
-                len(set(forward.values())) != len(forward)
-                or len(forward) != len(reverse)
-                or any(
-                    reverse.get(identifier) != name
-                    for name, identifier in forward.items()
-                )
-            ):
-                raise RegistryMigrationError(
-                    f"Inconsistent {kind} registry mappings"
-                )
+        if present_json == REGISTRY_JSON_FILES:
+            for kind in ("module", "artifact"):
+                registry = payloads[f"{kind}_registry.json"]
+                forward = registry.get("path_to_id")
+                reverse = registry.get("id_to_path")
+
+                if not isinstance(forward, dict) or not isinstance(
+                    reverse, dict
+                ):
+                    raise RegistryMigrationError(
+                        f"Invalid {kind} registry mappings"
+                    )
+
+                if (
+                    len(set(forward.values())) != len(forward)
+                    or len(forward) != len(reverse)
+                    or any(
+                        reverse.get(identifier) != name
+                        for name, identifier in forward.items()
+                    )
+                ):
+                    raise RegistryMigrationError(
+                        f"Inconsistent {kind} registry mappings"
+                    )
 
         for item in evidence:
             current = _read_stable_file(
diff --git a/tests/test_registry_migration_inventory.py b/tests/test_registry_migration_inventory.py
index 2b6dbf0..6aa5643 100644
--- a/tests/test_registry_migration_inventory.py
+++ b/tests/test_registry_migration_inventory.py
@@ -240,3 +240,83 @@ def test_actual_junction_rejected(tmp_path):
     finally:
         if junction.exists():
             junction.rmdir()
+
+
+@pytest.mark.parametrize(
+    "with_lock",
+    [False, True],
+)
+def test_metadata_only_identity_is_valid(
+    tmp_path,
+    with_lock,
+):
+    root, directory = _registry(tmp_path)
+
+    for name in REGISTRY_JSON_FILES - {"repo.meta.json"}:
+        (directory / name).unlink()
+
+    if with_lock:
+        (directory / ".lock").write_bytes(b"")
+
+    before = {
+        item.name: item.read_bytes()
+        for item in directory.iterdir()
+    }
+
+    result = inspect_registry_for_migration(
+        root,
+        directory,
+    )
+
+    assert result.identity.repo_id == "ctx_test"
+    assert tuple(
+        item.name for item in result.files
+    ) == ("repo.meta.json",)
+
+    after = {
+        item.name: item.read_bytes()
+        for item in directory.iterdir()
+    }
+
+    assert after == before
+
+
+def test_metadata_only_with_partial_registry_is_rejected(
+    tmp_path,
+):
+    root, directory = _registry(tmp_path)
+
+    for name in REGISTRY_JSON_FILES - {
+        "repo.meta.json",
+        "module_slots.json",
+    }:
+        (directory / name).unlink()
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="missing required files",
+    ):
+        inspect_registry_for_migration(
+            root,
+            directory,
+        )
+
+
+def test_metadata_only_with_pending_transaction_is_rejected(
+    tmp_path,
+):
+    root, directory = _registry(tmp_path)
+
+    for name in REGISTRY_JSON_FILES - {"repo.meta.json"}:
+        (directory / name).unlink()
+
+    (directory / "transaction.tmp").write_bytes(b"{}")
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="unfinished transaction",
+    ):
+        inspect_registry_for_migration(
+            root,
+            directory,
+        )
diff --git a/tests/test_registry_root_inventory.py b/tests/test_registry_root_inventory.py
index e6fcf2a..1988c9a 100644
--- a/tests/test_registry_root_inventory.py
+++ b/tests/test_registry_root_inventory.py
@@ -545,3 +545,93 @@ def test_relative_metadata_root_is_rejected(
             registry_root
         )
 
+
+def test_mixed_full_and_metadata_only_registry(
+    registry_root,
+    tmp_path,
+):
+    complete = _create_repository(
+        registry_root,
+        tmp_path / "complete",
+    )
+
+    metadata_only = _create_repository(
+        registry_root,
+        tmp_path / "metadata_only",
+    )
+
+    for name in REGISTRY_JSON_FILES - {"repo.meta.json"}:
+        (metadata_only / name).unlink()
+
+    (metadata_only / ".lock").write_bytes(b"")
+
+    result = inventory.inspect_registry_root_for_migration(
+        registry_root
+    )
+
+    assert len(result.repositories) == 2
+
+    files_by_directory = {
+        item.directory.name: {
+            evidence.name for evidence in item.files
+        }
+        for item in result.repositories
+    }
+
+    assert files_by_directory[complete.name] == (
+        REGISTRY_JSON_FILES
+    )
+    assert files_by_directory[metadata_only.name] == {
+        "repo.meta.json"
+    }
+
+
+def test_metadata_only_identity_is_required_for_payload_match(
+    registry_root,
+    tmp_path,
+):
+    _create_repository(
+        registry_root,
+        tmp_path / "complete",
+    )
+
+    metadata_only = _create_repository(
+        registry_root,
+        tmp_path / "metadata_only",
+    )
+
+    for name in REGISTRY_JSON_FILES - {"repo.meta.json"}:
+        (metadata_only / name).unlink()
+
+    destination = tmp_path / "destination"
+
+    shutil.copytree(
+        registry_root,
+        destination,
+    )
+
+    first = inventory.inspect_registry_root_for_migration(
+        registry_root
+    )
+
+    second = inventory.inspect_registry_root_for_migration(
+        destination
+    )
+
+    assert inventory.registry_root_payload_matches(
+        first,
+        second,
+    )
+
+    shutil.rmtree(
+        destination / metadata_only.name
+    )
+
+    incomplete = inventory.inspect_registry_root_for_migration(
+        destination
+    )
+
+    assert not inventory.registry_root_payload_matches(
+        first,
+        incomplete,
+    )
```

## VERDICT

**PASS** — zakres I1: walidacja metadata-only przy zachowaniu odmowy częściowego/tymczasowego stanu i bez zmian publicznego migratora.
