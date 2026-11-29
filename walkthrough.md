# P17-F3-RUNTIME-I2 — mixed registry copy contract

## FILES_CHANGED

- tests/test_registry_migration_copy.py
- walkthrough.md — tylko raport, poza FULL_DIFFS.

## TEST_RESULTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_registry_migration_copy.py tests/test_registry_migration_inventory.py tests/test_registry_root_inventory.py tests/test_registry_migration.py`: **74 passed**, exit 0.
- Nowy test wywołał rzeczywiste `_copy_registry_payload` na izolowanym źródle z pełną i metadata-only identity. Fixture `roots` utworzyła prywatny katalog celu; nie użyto aktywnego registry ani migratora produkcyjnego.

## CONTRACT_PROVED

- Skopiowano wszystkie osiem JSON pełnej identity oraz dokładnie `repo.meta.json` metadata-only identity. Nazwy katalogów identity i całe inventory źródła/celu zgadzają się, więc repo_id pozostały te same.
- Każdy skopiowany plik ma te same bajty co oryginał. Snapshot źródła przed i po kopii jest równy.
- `.lock` pozostał wyłącznie w źródle; nie znalazł się w celu. Walidator prywatnego katalogu zaakceptował obie docelowe identity. Porównanie `registry_root_payload_matches` objęło cały mieszany payload.
- Nie zmieniono kodu produkcyjnego ani istniejących testów. Wcześniejsze zmiany I1 i pozostałe niezacommitowane pliki pozostawiono bez ingerencji.

## FULL_DIFFS

```diff
diff --git a/tests/test_registry_migration_copy.py b/tests/test_registry_migration_copy.py
index b7c1f39..c38e24b 100644
--- a/tests/test_registry_migration_copy.py
+++ b/tests/test_registry_migration_copy.py
@@ -635,3 +635,89 @@ def test_failed_fsync_prevents_success(
     assert exc_info.value.__cause__ is error
     assert _snapshot(source) == before
 
+
+def test_copy_preserves_mixed_full_and_metadata_only_identities(
+    roots,
+    tmp_path,
+):
+    source, destination = roots
+
+    complete = _create_identity(
+        source,
+        tmp_path / "complete",
+    )
+
+    metadata_only = _create_identity(
+        source,
+        tmp_path / "metadata_only",
+    )
+
+    for name in REGISTRY_JSON_FILES - {"repo.meta.json"}:
+        (metadata_only / name).unlink()
+
+    lock = metadata_only / ".lock"
+    lock.write_bytes(b"")
+
+    before = _snapshot(source)
+    source_inventory = inspect_registry_root_for_migration(
+        source
+    )
+
+    result = copy._copy_registry_payload(
+        source,
+        destination,
+    )
+
+    assert _snapshot(source) == before
+
+    assert registry_root_payload_matches(
+        source_inventory,
+        result,
+    )
+
+    assert len(result.repositories) == len(
+        source_inventory.repositories
+    )
+
+    expected_files = {
+        complete.name: REGISTRY_JSON_FILES,
+        metadata_only.name: {"repo.meta.json"},
+    }
+
+    for repository in result.repositories:
+        names = {
+            evidence.name
+            for evidence in repository.files
+        }
+
+        assert names == expected_files[
+            repository.directory.name
+        ]
+
+        for evidence in repository.files:
+            original = (
+                source
+                / repository.directory.name
+                / evidence.name
+            )
+
+            copied = (
+                destination
+                / repository.directory.name
+                / evidence.name
+            )
+
+            assert copied.read_bytes() == original.read_bytes()
+
+        assert (
+            private.validate_private_directory(
+                repository.directory
+            )
+            == repository.directory
+        )
+
+    assert not (
+        destination / metadata_only.name / ".lock"
+    ).exists()
+
+    assert lock.is_file()
```

## VERDICT

**PASS** — rzeczywista izolowana kopia mieszanej domeny spełniła wskazany kontrakt.
