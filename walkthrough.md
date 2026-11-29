# P17-F3-I6-I8-I1 — central registry inventory

## FILES_CHANGED

- `contextor/core/registry_root_inventory.py` — read-only aggregation of identity inventories and location-independent payload comparison.
- `tests/test_registry_root_inventory.py` — 17 isolated tests.

## TESTS

- `tests/test_registry_root_inventory.py`: **17 passed**.
- Plus `tests/test_registry_migration_inventory.py`: **27 passed**.
- Wskazany zestaw regresyjny: **158 passed** (Windows, CPython z lokalnego `.venv`).

## EVIDENCE

- **CONTRACT_PROVED:** Każdy wpis centralnego root przechodzi przez `_inventory_repository` i istniejące `inspect_registry_for_migration`; testy odrzucają plik na poziomie root, niepoprawny katalog identity, brak JSON, niedokończoną transakcję i nieznany plik w identity. Pozostały identity lock na poziomie root także jest wpisem niebędącym katalogiem i powoduje odmowę.
- **CONTRACT_PROVED:** Zbiory repo_id i znormalizowanych root_path wykrywają duplikaty; oba testy odmowy przeszły. Iteracja jest posortowana po nazwie katalogu; test potwierdza kolejność.
- **CONTRACT_PROVED:** Porównanie używa nazwy katalogu identity, danych identity i hashy/rozmiarów plików, pomijając fizyczny parent oraz opcjonalny `.lock`. Testy potwierdzają równość payloadu w dwóch lokalizacjach, wykrycie różnicy pliku i braku identity.
- **CONTRACT_PROVED:** Test porównania bajtów przed/po potwierdza odczytowy charakter na fixture. Testy kontrolowanej zmiany metadanych i listy wpisów potwierdzają wykrycie tych dwóch zmian w trakcie inwentaryzacji.
- **DIRECT_EVIDENCE MCP:** `get_module_context` potwierdził nowy moduł i jedną zależność od `registry_migration_inventory`. Cztery symbole: `RegistryRootInventory` (21–24), `_inventory_repository` (27–76), `inspect_registry_root_for_migration` (79–160), `registry_root_payload_matches` (163–186) odpowiadają bieżącemu źródłu; `workspace_sync=verified`, canonical revision 1638, zero błędów składni. Pierwsza celowana analiza pliku zakończyła się `FullAnalysisBusyError`; późniejszy świeży model udostępnił symbole bez ponawiania analizy.

## LIMITATIONS / UNKNOWN

- Inventory nie jest atomowym snapshotem systemu plików, nie dowodzi historycznego pochodzenia danych i nie autoryzuje migracji; caller odpowiada za admission i zaufanie do lokalizacji.
- Testy wykrywania zmian są deterministycznymi przykładami, nie dowodem odporności na każdy wyścig. Nie uruchomiono migracji ani nie odczytano aktywnego registry.
- Nie weryfikowano adopcji nowego modułu przez już uruchomiony backend; zmiana kodu repo wymaga odrębnej oceny restartu przed jego użyciem w runtime.

## FULL_DIFFS

```diff
diff --git a/contextor/core/registry_root_inventory.py b/contextor/core/registry_root_inventory.py
new file mode 100644
index 0000000..7271418
--- /dev/null
+++ b/contextor/core/registry_root_inventory.py
@@ -0,0 +1,194 @@
+
+"""Read-only inventory of a complete central repository registry."""
+
+from __future__ import annotations
+
+import hashlib
+import json
+import os
+from dataclasses import dataclass
+from pathlib import Path
+
+from contextor.core.registry_migration_inventory import (
+    RegistryMigrationError,
+    RegistryMigrationInventory,
+    _assert_plain_directory_path,
+    _read_stable_file,
+    inspect_registry_for_migration,
+)
+
+
+@dataclass(frozen=True)
+class RegistryRootInventory:
+    directory: Path
+    repositories: tuple[RegistryMigrationInventory, ...]
+
+
+def _inventory_repository(
+    directory: Path,
+) -> RegistryMigrationInventory:
+    directory = _assert_plain_directory_path(
+        directory
+    )
+
+    metadata = _read_stable_file(
+        directory / "repo.meta.json"
+    )
+
+    payload = json.loads(metadata)
+
+    if not isinstance(payload, dict):
+        raise RegistryMigrationError(
+            "Repository metadata is not an object"
+        )
+
+    root_path = payload.get("root_path")
+
+    if (
+        not isinstance(root_path, str)
+        or not root_path
+        or not Path(root_path).is_absolute()
+    ):
+        raise RegistryMigrationError(
+            "Repository metadata has an invalid root path"
+        )
+
+    inventory = inspect_registry_for_migration(
+        root_path,
+        directory,
+    )
+
+    metadata_evidence = next(
+        item
+        for item in inventory.files
+        if item.name == "repo.meta.json"
+    )
+
+    if (
+        metadata_evidence.size != len(metadata)
+        or metadata_evidence.sha256
+        != hashlib.sha256(metadata).hexdigest()
+    ):
+        raise RegistryMigrationError(
+            "Repository metadata changed during root inventory"
+        )
+
+    return inventory
+
+
+def inspect_registry_root_for_migration(
+    registry_root: str | Path,
+) -> RegistryRootInventory:
+    """Inventory all identities without modifying the registry.
+
+    The caller must separately establish migration admission
+    and trust in the filesystem location.
+    """
+    try:
+        directory = _assert_plain_directory_path(
+            registry_root
+        )
+
+        entries = tuple(
+            sorted(
+                directory.iterdir(),
+                key=lambda entry: entry.name,
+            )
+        )
+
+        names = tuple(
+            entry.name for entry in entries
+        )
+
+        repositories = []
+        repository_ids = set()
+        repository_roots = set()
+
+        for entry in entries:
+            inventory = _inventory_repository(entry)
+
+            identity = inventory.identity
+
+            root_key = os.path.normcase(
+                str(
+                    Path(identity.root_path).resolve()
+                )
+            )
+
+            if identity.repo_id in repository_ids:
+                raise RegistryMigrationError(
+                    "Duplicate repository identity identifier"
+                )
+
+            if root_key in repository_roots:
+                raise RegistryMigrationError(
+                    "Duplicate repository root"
+                )
+
+            repository_ids.add(identity.repo_id)
+            repository_roots.add(root_key)
+
+            repositories.append(inventory)
+
+        final_names = tuple(
+            sorted(
+                entry.name
+                for entry in directory.iterdir()
+            )
+        )
+
+        if final_names != names:
+            raise RegistryMigrationError(
+                "Central registry entries changed during inventory"
+            )
+
+        _assert_plain_directory_path(
+            registry_root
+        )
+
+        return RegistryRootInventory(
+            directory=directory,
+            repositories=tuple(repositories),
+        )
+
+    except RegistryMigrationError:
+        raise
+
+    except (OSError, ValueError, TypeError) as exc:
+        raise RegistryMigrationError(
+            "Cannot inspect central registry for migration"
+        ) from exc
+
+
+def registry_root_payload_matches(
+    first: RegistryRootInventory,
+    second: RegistryRootInventory,
+) -> bool:
+    """Compare registry identities and payload evidence.
+
+    Physical central registry locations are intentionally
+    excluded from the comparison.
+    """
+    return tuple(
+        (
+            item.directory.name,
+            item.identity,
+            item.files,
+        )
+        for item in first.repositories
+    ) == tuple(
+        (
+            item.directory.name,
+            item.identity,
+            item.files,
+        )
+        for item in second.repositories
+    )
+
+
+__all__ = [
+    "RegistryRootInventory",
+    "inspect_registry_root_for_migration",
+    "registry_root_payload_matches",
+]
+
diff --git a/tests/test_registry_root_inventory.py b/tests/test_registry_root_inventory.py
new file mode 100644
index 0000000..e6fcf2a
--- /dev/null
+++ b/tests/test_registry_root_inventory.py
@@ -0,0 +1,547 @@
+
+import json
+import shutil
+import uuid
+
+import pytest
+
+from contextor.core.registry_migration_inventory import (
+    REGISTRY_JSON_FILES,
+    RegistryMigrationError,
+)
+
+from contextor.core import registry_root_inventory as inventory
+
+
+def _create_repository(
+    registry_root,
+    repo_root,
+    *,
+    repo_id=None,
+):
+    repo_root.mkdir(
+        parents=True,
+        exist_ok=True,
+    )
+
+    if repo_id is None:
+        repo_id = f"ctx_{uuid.uuid4().hex[:8]}"
+
+    directory = (
+        registry_root
+        / f"{repo_root.name}__{repo_id}"
+    )
+
+    directory.mkdir(
+        parents=True,
+        exist_ok=False,
+    )
+
+    for name in REGISTRY_JSON_FILES:
+        payload = {
+            "schema_version": 1,
+        }
+
+        if name == "repo.meta.json":
+            payload.update({
+                "repo_id": repo_id,
+                "repo_name": repo_root.name,
+                "root_path": str(repo_root.resolve()),
+            })
+
+        if name.endswith("_registry.json"):
+            payload.update({
+                "path_to_id": {},
+                "id_to_path": {},
+            })
+
+        (directory / name).write_text(
+            json.dumps(payload),
+            encoding="utf-8",
+        )
+
+    return directory
+
+
+@pytest.fixture
+def registry_root(tmp_path):
+    root = tmp_path / "registry"
+    root.mkdir()
+    return root
+
+
+def test_empty_registry_is_valid(registry_root):
+    result = (
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+    )
+
+    assert result.directory == registry_root
+    assert result.repositories == ()
+
+
+def test_missing_registry_is_rejected(tmp_path):
+    with pytest.raises(RegistryMigrationError):
+        inventory.inspect_registry_root_for_migration(
+            tmp_path / "missing"
+        )
+
+
+def test_inventory_aggregates_all_identities(
+    registry_root,
+    tmp_path,
+):
+    second = _create_repository(
+        registry_root,
+        tmp_path / "second",
+    )
+
+    first = _create_repository(
+        registry_root,
+        tmp_path / "first",
+    )
+
+    result = (
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+    )
+
+    assert tuple(
+        item.directory
+        for item in result.repositories
+    ) == (first, second)
+
+    for item in result.repositories:
+        assert {
+            evidence.name
+            for evidence in item.files
+        } == REGISTRY_JSON_FILES
+
+
+def test_unexpected_root_file_is_rejected(
+    registry_root,
+):
+    unexpected = registry_root / "unexpected"
+    unexpected.write_bytes(b"preserved")
+
+    with pytest.raises(RegistryMigrationError):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
+    assert unexpected.read_bytes() == b"preserved"
+
+
+def test_invalid_identity_directory_is_rejected(
+    registry_root,
+):
+    (registry_root / "unexpected").mkdir()
+
+    with pytest.raises(RegistryMigrationError):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
+
+def test_duplicate_repository_identifier_is_rejected(
+    registry_root,
+    tmp_path,
+):
+    repo_id = f"ctx_{uuid.uuid4().hex[:8]}"
+
+    _create_repository(
+        registry_root,
+        tmp_path / "first",
+        repo_id=repo_id,
+    )
+
+    _create_repository(
+        registry_root,
+        tmp_path / "second",
+        repo_id=repo_id,
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="Duplicate repository identity identifier",
+    ):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
+
+def test_duplicate_repository_root_is_rejected(
+    registry_root,
+    tmp_path,
+):
+    repo_root = tmp_path / "repository"
+
+    _create_repository(
+        registry_root,
+        repo_root,
+    )
+
+    _create_repository(
+        registry_root,
+        repo_root,
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="Duplicate repository root",
+    ):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
+
+def test_missing_payload_rejects_entire_registry(
+    registry_root,
+    tmp_path,
+):
+    _create_repository(
+        registry_root,
+        tmp_path / "first",
+    )
+
+    invalid = _create_repository(
+        registry_root,
+        tmp_path / "second",
+    )
+
+    (invalid / "module_slots.json").unlink()
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="missing required files",
+    ):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
+
+def test_pending_transaction_rejects_entire_registry(
+    registry_root,
+    tmp_path,
+):
+    directory = _create_repository(
+        registry_root,
+        tmp_path / "repository",
+    )
+
+    marker = directory / "transaction.tmp"
+    marker.write_bytes(b"preserved")
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="unfinished transaction",
+    ):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
+    assert marker.read_bytes() == b"preserved"
+
+
+def test_unknown_identity_file_is_rejected(
+    registry_root,
+    tmp_path,
+):
+    directory = _create_repository(
+        registry_root,
+        tmp_path / "repository",
+    )
+
+    unknown = directory / "unknown"
+    unknown.write_bytes(b"preserved")
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="unexpected files",
+    ):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
+    assert unknown.read_bytes() == b"preserved"
+
+
+def test_inventory_is_read_only(
+    registry_root,
+    tmp_path,
+):
+    directory = _create_repository(
+        registry_root,
+        tmp_path / "repository",
+    )
+
+    lock = directory / ".lock"
+    lock.write_bytes(b"preserved")
+
+    before = {
+        file.relative_to(registry_root): file.read_bytes()
+        for file in registry_root.rglob("*")
+        if file.is_file()
+    }
+
+    result = (
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+    )
+
+    after = {
+        file.relative_to(registry_root): file.read_bytes()
+        for file in registry_root.rglob("*")
+        if file.is_file()
+    }
+
+    assert after == before
+
+    assert {
+        item.name
+        for item in result.repositories[0].files
+    } == REGISTRY_JSON_FILES
+
+
+def test_payload_matches_across_physical_locations(
+    registry_root,
+    tmp_path,
+):
+    directory = _create_repository(
+        registry_root,
+        tmp_path / "repository",
+    )
+
+    (directory / ".lock").write_bytes(
+        b"source lock"
+    )
+
+    destination = tmp_path / "destination"
+
+    shutil.copytree(
+        registry_root,
+        destination,
+        ignore=shutil.ignore_patterns(".lock"),
+    )
+
+    first = (
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+    )
+
+    second = (
+        inventory.inspect_registry_root_for_migration(
+            destination
+        )
+    )
+
+    assert first.directory != second.directory
+    assert first != second
+
+    assert inventory.registry_root_payload_matches(
+        first,
+        second,
+    )
+
+
+def test_payload_difference_is_detected(
+    registry_root,
+    tmp_path,
+):
+    directory = _create_repository(
+        registry_root,
+        tmp_path / "repository",
+    )
+
+    destination = tmp_path / "destination"
+
+    shutil.copytree(
+        registry_root,
+        destination,
+    )
+
+    changed = (
+        destination
+        / directory.name
+        / "module_slots.json"
+    )
+
+    changed.write_text(
+        json.dumps({
+            "schema_version": 1,
+            "additional_value": True,
+        }),
+        encoding="utf-8",
+    )
+
+    first = (
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+    )
+
+    second = (
+        inventory.inspect_registry_root_for_migration(
+            destination
+        )
+    )
+
+    assert not inventory.registry_root_payload_matches(
+        first,
+        second,
+    )
+
+
+def test_missing_identity_is_detected_by_comparison(
+    registry_root,
+    tmp_path,
+):
+    _create_repository(
+        registry_root,
+        tmp_path / "repository",
+    )
+
+    destination = tmp_path / "destination"
+    destination.mkdir()
+
+    first = (
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+    )
+
+    second = (
+        inventory.inspect_registry_root_for_migration(
+            destination
+        )
+    )
+
+    assert not inventory.registry_root_payload_matches(
+        first,
+        second,
+    )
+
+
+def test_metadata_change_is_detected(
+    registry_root,
+    tmp_path,
+    monkeypatch,
+):
+    directory = _create_repository(
+        registry_root,
+        tmp_path / "repository",
+    )
+
+    original = (
+        inventory.inspect_registry_for_migration
+    )
+
+    def changed_inventory(repo_root, registry_directory):
+        metadata = (
+            directory / "repo.meta.json"
+        )
+
+        payload = json.loads(
+            metadata.read_bytes()
+        )
+
+        payload["additional_value"] = True
+
+        metadata.write_text(
+            json.dumps(payload),
+            encoding="utf-8",
+        )
+
+        return original(
+            repo_root,
+            registry_directory,
+        )
+
+    monkeypatch.setattr(
+        inventory,
+        "inspect_registry_for_migration",
+        changed_inventory,
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="metadata changed during root inventory",
+    ):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
+
+def test_root_entry_change_is_detected(
+    registry_root,
+    tmp_path,
+    monkeypatch,
+):
+    _create_repository(
+        registry_root,
+        tmp_path / "repository",
+    )
+
+    original = (
+        inventory.inspect_registry_for_migration
+    )
+
+    def changed_inventory(repo_root, registry_directory):
+        result = original(
+            repo_root,
+            registry_directory,
+        )
+
+        (registry_root / "unexpected").mkdir()
+
+        return result
+
+    monkeypatch.setattr(
+        inventory,
+        "inspect_registry_for_migration",
+        changed_inventory,
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="entries changed during inventory",
+    ):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
+
+def test_relative_metadata_root_is_rejected(
+    registry_root,
+    tmp_path,
+):
+    directory = _create_repository(
+        registry_root,
+        tmp_path / "repository",
+    )
+
+    metadata = directory / "repo.meta.json"
+
+    payload = json.loads(
+        metadata.read_bytes()
+    )
+
+    payload["root_path"] = "relative-repository"
+
+    metadata.write_text(
+        json.dumps(payload),
+        encoding="utf-8",
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="invalid root path",
+    ):
+        inventory.inspect_registry_root_for_migration(
+            registry_root
+        )
+
```

## VERDICT

**PASS** — dosłowna implementacja dwóch nowych plików, wszystkie wskazane testy i celowana kontrola modelu przeszły.
