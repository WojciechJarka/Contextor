# P17-FINAL-F1-I1 — preserve source path evidence

## FILES_CHANGED

- `contextor/core/repository_storage.py`
- `contextor/core/registry_migration.py`
- `tests/test_registry_migration.py`
- `tests/test_repository_storage_admission.py`
- `walkthrough.md` — wyłącznie raport, poza FULL_DIFFS.

## Wynik i dowody

- **DIRECT_EVIDENCE:** Błąd z D1 polegał na wykonaniu `Path.resolve()` w `_resolve_repository_registry_root` przed kontrolą komponentów źródła przez `_assert_plain_directory_path`. Symlink lub reparse point znikał ze ścieżki przekazanej do walidatora.
- **CODE_PATH_PROVED:** Migrator przekazuje teraz wynik `_registry_root_before_resolution` do istniejącego walidatora. W lokalnym CPython 3.15 `Path.absolute()` zachowuje `..`, a `resolve()` je usuwa. Walidator odrzuca `..`, symlink i reparse na istniejących komponentach. Jest to kontrola ścieżkowa, nie atomowe powiązanie z uchwytem.
- **CONTRACT_PROVED:** Trzy nowe testy migratora używają rzeczywistych symlinków i parent traversal. Wszystkie potwierdziły odmowę przed publikacją i przed utworzeniem generacji oraz bajtową niezmienność źródła. Żaden test nie został pominięty.
- **CODE_PATH_PROVED:** Publiczny `repository_registry_root` i jego dotychczasowy resolver zachowują wcześniejsze `resolve()` i politykę runtime. Nowy prywatny resolver ma jeden produkcyjny caller: `migrate_registry_offline`. Nie zmieniono admission, ACL, walidatorów ani kolejności EXCLUSIVE.
- **UNKNOWN / ograniczenie:** Walidacja ścieżkowa nie rozstrzyga podmiany obiektu po sprawdzeniu komponentów. Testy nie dowodzą ochrony przed same-token/admin/SYSTEM ani integralności tożsamości źródła; F3 pozostaje nierozwiązane.

## TESTS

1. Trzy nowe testy migratora: **3 passed**, exit 0.
2. `test_registry_migration.py` i `test_repository_storage_admission.py`: **30 passed**, exit 0.
3. Zatwierdzony subset 15 plików: **218 passed**, exit 0.
4. `git diff --check`: exit 0; tylko ostrzeżenia Git o przyszłej konwersji LF/CRLF.

## MCP

- **DIRECT_EVIDENCE:** Sekwencyjne odczyty `_configured_registry_root`, `_registry_root_before_resolution`, `_resolve_repository_registry_root` zwróciły `resolved`, `workspace_sync=verified`, rewizję 1649; pobrane implementacje odpowiadają source. Diagnostyka składni: 0. Graf i rodzina cycles: fresh; wykaz 52 cykli nie stanowi dowodu nowego cyklu po tej zmianie, a cycle_semantics pozostaje stale.
- **BLOCKER:** `get_symbol_implementation` dla `migrate_registry_offline` zwraca `status=stale_source`, `workspace_sync=out_of_sync` przy rewizji 1649. Powtórna wąska kontrola po testach dała ten sam wynik. Narzędzie fail-closed nie zwróciło implementacji, więc nie potwierdzono zgodności modelu tego symbolu ze źródłem ani świeżego grafu zależności dla zmienionego migratora. Desktop watcher był używany; nie wykonano `update_file`, FULL ani restartu. Literalny diff i testy potwierdzają lokalną zmianę, lecz nie zastępują wymaganego MCP evidence.

## FULL_DIFFS

```diff
diff --git a/contextor/core/registry_migration.py b/contextor/core/registry_migration.py
index 07ccb0f..b8c8c65 100644
--- a/contextor/core/registry_migration.py
+++ b/contextor/core/registry_migration.py
@@ -28,7 +28,7 @@ from contextor.core.registry_root_inventory import (
     inspect_registry_root_for_migration,
 )
 from contextor.core.repository_storage import (
-    _resolve_repository_registry_root,
+    _registry_root_before_resolution,
 )
 from contextor.core.windows_private_directory import (
     PrivateDirectoryError,
@@ -65,7 +65,7 @@ def migrate_registry_offline() -> Path:
                 )
 
             source = _assert_plain_directory_path(
-                _resolve_repository_registry_root()
+                _registry_root_before_resolution()
             )
 
             _assert_disjoint_roots(
diff --git a/contextor/core/repository_storage.py b/contextor/core/repository_storage.py
index f6c6e0e..6d14a90 100644
--- a/contextor/core/repository_storage.py
+++ b/contextor/core/repository_storage.py
@@ -6,15 +6,39 @@ import os
 from pathlib import Path
 
 
-def _resolve_repository_registry_root() -> Path:
-    """Resolve the configured registry location without admission."""
+def _configured_registry_root() -> Path | None:
+    """Return the configured path without following links."""
 
     configured = os.environ.get(
         "CONTEXTOR_REGISTRY_DIR", ""
     ).strip()
 
-    if configured:
-        return Path(configured).expanduser().resolve()
+    if not configured:
+        return None
+
+    return Path(configured).expanduser()
+
+
+def _registry_root_before_resolution() -> Path:
+    """Preserve path components for migration validation."""
+
+    configured = _configured_registry_root()
+
+    if configured is not None:
+        return configured.absolute()
+
+    installation_root = Path(__file__).absolute().parents[2]
+
+    return installation_root / ".contextor" / "repositories"
+
+
+def _resolve_repository_registry_root() -> Path:
+    """Resolve the configured registry location without admission."""
+
+    configured = _configured_registry_root()
+
+    if configured is not None:
+        return configured.resolve()
 
     installation_root = Path(__file__).resolve().parents[2]
 
diff --git a/tests/test_registry_migration.py b/tests/test_registry_migration.py
index 406d6fc..5ca1e3a 100644
--- a/tests/test_registry_migration.py
+++ b/tests/test_registry_migration.py
@@ -638,3 +638,115 @@ def test_source_inside_admission_is_rejected(
     assert not _routing_file(directory).exists()
     assert _generations(directory) == set()
 
+
+def test_source_symlink_is_rejected_before_publication(
+    migration_domain,
+    monkeypatch,
+    tmp_path,
+):
+    source, directory, _ = migration_domain
+
+    _create_identity(
+        source,
+        tmp_path / "repository",
+    )
+
+    before = _snapshot(source)
+
+    alias = tmp_path / "registry-alias"
+
+    alias.symlink_to(
+        source,
+        target_is_directory=True,
+    )
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(alias),
+    )
+
+    assert alias.resolve() == source.resolve()
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="symbolic link|reparse point",
+    ):
+        migration.migrate_registry_offline()
+
+    assert _snapshot(source) == before
+    assert alias.is_symlink()
+    assert not _routing_file(directory).exists()
+    assert _generations(directory) == set()
+
+
+def test_source_ancestor_symlink_is_rejected(
+    migration_domain,
+    monkeypatch,
+    tmp_path,
+):
+    source, directory, _ = migration_domain
+
+    _create_identity(
+        source,
+        tmp_path / "repository",
+    )
+
+    before = _snapshot(source)
+
+    alias = tmp_path / "parent-alias"
+
+    alias.symlink_to(
+        source.parent,
+        target_is_directory=True,
+    )
+
+    configured = alias / source.name
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(configured),
+    )
+
+    assert configured.resolve() == source.resolve()
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="symbolic link|reparse point",
+    ):
+        migration.migrate_registry_offline()
+
+    assert _snapshot(source) == before
+    assert not _routing_file(directory).exists()
+    assert _generations(directory) == set()
+
+
+def test_source_parent_traversal_is_rejected(
+    migration_domain,
+    monkeypatch,
+):
+    source, directory, _ = migration_domain
+
+    before = _snapshot(source)
+
+    configured = (
+        source
+        / ".."
+        / source.name
+    )
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(configured),
+    )
+
+    assert configured.resolve() == source.resolve()
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="parent traversal",
+    ):
+        migration.migrate_registry_offline()
+
+    assert _snapshot(source) == before
+    assert not _routing_file(directory).exists()
+    assert _generations(directory) == set()
diff --git a/tests/test_repository_storage_admission.py b/tests/test_repository_storage_admission.py
index cd1873f..7efd514 100644
--- a/tests/test_repository_storage_admission.py
+++ b/tests/test_repository_storage_admission.py
@@ -441,3 +441,86 @@ def test_exclusive_blocks_identity_creation(
 
     finally:
         owner._close_at_exit()
+
+
+def test_migration_path_preserves_parent_components(
+    monkeypatch,
+    tmp_path,
+):
+    configured = (
+        tmp_path
+        / "directory"
+        / ".."
+        / "registry"
+    )
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(configured),
+    )
+
+    migration_path = (
+        repository_storage
+        ._registry_root_before_resolution()
+    )
+
+    runtime_path = (
+        repository_storage
+        ._resolve_repository_registry_root()
+    )
+
+    assert migration_path.is_absolute()
+    assert ".." in migration_path.parts
+    assert runtime_path == configured.resolve()
+    assert ".." not in runtime_path.parts
+
+
+def test_migration_default_preserves_lexical_location(
+    monkeypatch,
+):
+    from pathlib import Path
+
+    monkeypatch.delenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        raising=False,
+    )
+
+    expected = (
+        Path(repository_storage.__file__)
+        .absolute()
+        .parents[2]
+        / ".contextor"
+        / "repositories"
+    )
+
+    assert (
+        repository_storage
+        ._registry_root_before_resolution()
+        == expected
+    )
+
+
+def test_migration_relative_override_becomes_absolute(
+    monkeypatch,
+    tmp_path,
+):
+    monkeypatch.chdir(tmp_path)
+
+    configured = "relative-registry"
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        configured,
+    )
+
+    assert (
+        repository_storage
+        ._registry_root_before_resolution()
+        == tmp_path / configured
+    )
+
+    assert (
+        repository_storage
+        ._resolve_repository_registry_root()
+        == (tmp_path / configured).resolve()
+    )
```

## VERDICT

**BLOCKED** — implementacja i 218 testów przechodzą, lecz obowiązkowa kontrola MCP zmienionego `migrate_registry_offline` nie jest świeża. Nie zgłaszam PASS.
