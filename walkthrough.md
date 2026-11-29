# P17-F3-I6-I8-I3-I2 — offline migrator integration

## FILES_CHANGED

- `contextor/core/registry_migration.py` — publiczny migrator offline.
- `contextor/core/repository_storage.py` — wybór opublikowanego root po runtime admission.
- `tests/conftest.py` — izolacja zwykłych testów od produkcyjnego odczytu routingu.
- `tests/test_repository_storage_admission.py` — izolacja wcześniejszych testów providera.
- `tests/test_registry_migration.py` — 15 izolowanych testów migracji.

## TESTS

- Nowe testy migracji: **15 passed**.
- Poprzednie testy admission: **22 passed**.
- Wskazany zestaw regresyjny: **212 passed** (Windows, CPython z lokalnego `.venv`).
- `git diff --check`: exit 0; jedynie ostrzeżenia o przyszłej normalizacji LF/CRLF.

## EVIDENCE

- **CODE_PATH_PROVED:** `migrate_registry_offline()` nabywa EXCLUSIVE przed odczytem routingu, źródła i utworzeniem generacji; utrzymuje go przez weryfikację, kopiowanie i publikację. Używa prywatnego `_resolve_repository_registry_root()`, bez publicznego providera i bez SHARED wewnątrz EXCLUSIVE. Test przechwytuje copy i publish, potwierdzając odmowę runtime admission podczas obu operacji.
- **CONTRACT_PROVED:** Migracja zachowuje źródło i repo_id, kopiuje bajty JSON, publikuje routing do nowego katalogu. Po publikacji provider wybiera opublikowany root; zgodny override jest akceptowany, sprzeczny odrzucany. Testy sprawdzają identity i byte snapshot źródła/celu.
- **CONTRACT_PROVED:** Runtime SHARED blokuje migrację; EXCLUSIVE blokuje runtime przed odczytem routingu. Niepoprawny routing nie powoduje fallbacku do starego root. Nieopublikowana generacja nie jest adoptowana. Błąd copy lub publish pozostawia źródło i nie publikuje routingu; retry tworzy nową generację. Testy są izolowane w tymczasowej domenie z rzeczywistym Windows ACL, lock, provisioning, inventory, copy i routing.
- **DIRECT_EVIDENCE MCP:** `migrate_registry_offline` (`registry_migration.py:38-111`), `_published_registry_root` (`repository_storage.py:35-53`) i `repository_registry_root` (`:56-86`) odczytano przy `workspace_sync=verified`, canonical revision 1647, zero błędów składni. Graf migratora ma dziewięć zależności, w tym prywatny resolver `repository_storage`, provisioning, copy, routing i inventory. Graf providera pokazuje twardy import `registry_process_admission`; lokalne importy `registry_admission` i routingu potwierdza źródło, lecz ten widok grafu ich nie wykazuje.
- **CODE_PATH_PROVED:** Brak nowego cyklu importu na poziomie modułu: migrator importuje provider, natomiast provider importuje routing i admission dopiero wewnątrz funkcji. Wskazany zestaw importów/testów przechodzi. Nie jest to dowód na każdą możliwą ścieżkę dynamiczną.

## LIMITATIONS / UNKNOWN

- Brak testu dwóch niezależnych procesów oraz rzeczywistego zakończenia ownera. Nie wykonywano migracji produkcyjnej, nie czytano aktywnego registry i nie nabywano produkcyjnego EXCLUSIVE.
- Aktywny backend nie został zrestartowany; adopcja nowego kodu runtime pozostaje niezweryfikowana. Nowa integracja wymaga reloadu procesu, który już zaimportował stary provider.
- Spójność i historyczne pochodzenie źródłowego registry nie wynikają z testów syntetycznych; walidator inventory oraz EXCLUSIVE mają odrębne granice dowodu.

## FULL_DIFFS

```diff
diff --git a/contextor/core/repository_storage.py b/contextor/core/repository_storage.py
index 4d3c112..f6c6e0e 100644
--- a/contextor/core/repository_storage.py
+++ b/contextor/core/repository_storage.py
@@ -32,12 +32,58 @@ def _ensure_registry_runtime_admission() -> None:
         ensure_process_registry_admission()
 
 
+def _published_registry_root() -> Path | None:
+    """Resolve published Windows migration routing, if present."""
+
+    if os.name != "nt":
+        return None
+
+    from contextor.core import registry_admission
+    from contextor.core.registry_migration_routing import (
+        _read_published_registry_root,
+    )
+
+    directory = (
+        registry_admission
+        .provision_registry_admission_directory()
+    )
+
+    return _read_published_registry_root(
+        directory
+    )
+
+
 def repository_registry_root() -> Path:
-    """Return the central registry after runtime admission."""
+    """Return the authoritative registry after runtime admission."""
 
     _ensure_registry_runtime_admission()
 
-    return _resolve_repository_registry_root()
+    published = _published_registry_root()
+
+    if published is None:
+        return _resolve_repository_registry_root()
+
+    configured = os.environ.get(
+        "CONTEXTOR_REGISTRY_DIR", ""
+    ).strip()
+
+    if configured:
+        from contextor.core.registry_migration_inventory import (
+            RegistryMigrationError,
+        )
+
+        configured_root = (
+            Path(configured)
+            .expanduser()
+            .resolve()
+        )
+
+        if configured_root != published.resolve():
+            raise RegistryMigrationError(
+                "Registry override conflicts with published routing"
+            )
+
+    return published
 
 
 __all__ = ["repository_registry_root"]
diff --git a/tests/conftest.py b/tests/conftest.py
index 3ca058b..76fe2d1 100644
--- a/tests/conftest.py
+++ b/tests/conftest.py
@@ -65,6 +65,12 @@ def isolate_registry_process_admission(monkeypatch):
         lambda: None,
     )
 
+    monkeypatch.setattr(
+        repository_storage,
+        "_published_registry_root",
+        lambda: None,
+    )
+
 
 @pytest.fixture
 def sample_repo(tmp_path):
diff --git a/tests/test_repository_storage_admission.py b/tests/test_repository_storage_admission.py
index 0d0f99e..cd1873f 100644
--- a/tests/test_repository_storage_admission.py
+++ b/tests/test_repository_storage_admission.py
@@ -39,6 +39,12 @@ def isolate_registry_process_admission(
         owner,
     )
 
+    monkeypatch.setattr(
+        repository_storage,
+        "_published_registry_root",
+        lambda: None,
+    )
+
     try:
         yield
     finally:
diff --git a/contextor/core/registry_migration.py b/contextor/core/registry_migration.py
new file mode 100644
index 0000000..07ccb0f
--- /dev/null
+++ b/contextor/core/registry_migration.py
@@ -0,0 +1,117 @@
+
+"""Explicit offline migration of the central Windows registry."""
+
+from __future__ import annotations
+
+import os
+from pathlib import Path
+
+from contextor.core import registry_admission
+
+from contextor.core.private_registry_provisioning import (
+    provision_private_registry_root,
+)
+from contextor.core.registry_migration_copy import (
+    _assert_disjoint_roots,
+    _copy_registry_payload,
+)
+from contextor.core.registry_migration_inventory import (
+    RegistryMigrationError,
+    _assert_plain_directory_path,
+)
+from contextor.core.registry_migration_routing import (
+    _new_registry_generation_name,
+    _publish_registry_root,
+    _read_published_registry_root,
+)
+from contextor.core.registry_root_inventory import (
+    inspect_registry_root_for_migration,
+)
+from contextor.core.repository_storage import (
+    _resolve_repository_registry_root,
+)
+from contextor.core.windows_private_directory import (
+    PrivateDirectoryError,
+)
+
+
+def migrate_registry_offline() -> Path:
+    """Migrate the configured registry and publish its new location.
+
+    Requires all participating runtime processes to release their
+    shared admission before migration can begin.
+
+    Existing source data is preserved. Failed unpublished
+    generations are never automatically adopted or deleted.
+    """
+    if os.name != "nt":
+        raise RegistryMigrationError(
+            "Offline registry migration requires Windows"
+        )
+
+    with registry_admission.registry_migration_admission():
+        try:
+            directory = (
+                registry_admission
+                .provision_registry_admission_directory()
+            )
+
+            if (
+                _read_published_registry_root(directory)
+                is not None
+            ):
+                raise RegistryMigrationError(
+                    "Registry routing is already published"
+                )
+
+            source = _assert_plain_directory_path(
+                _resolve_repository_registry_root()
+            )
+
+            _assert_disjoint_roots(
+                source,
+                directory,
+            )
+
+            inspect_registry_root_for_migration(
+                source
+            )
+
+            generation = (
+                _new_registry_generation_name()
+            )
+
+            destination = (
+                provision_private_registry_root(
+                    directory / generation
+                )
+            )
+
+            _copy_registry_payload(
+                source,
+                destination,
+            )
+
+            return _publish_registry_root(
+                directory,
+                generation,
+            )
+
+        except RegistryMigrationError:
+            raise
+
+        except (
+            OSError,
+            ValueError,
+            TypeError,
+            PrivateDirectoryError,
+        ) as exc:
+            raise RegistryMigrationError(
+                "Cannot migrate central registry"
+            ) from exc
+
+
+__all__ = [
+    "migrate_registry_offline",
+]
+
diff --git a/tests/test_registry_migration.py b/tests/test_registry_migration.py
new file mode 100644
index 0000000..406d6fc
--- /dev/null
+++ b/tests/test_registry_migration.py
@@ -0,0 +1,640 @@
+
+import json
+import os
+import uuid
+
+import pytest
+
+from contextor.core import registry_admission
+from contextor.core import registry_migration as migration
+from contextor.core import registry_migration_routing as routing
+from contextor.core import registry_process_admission
+from contextor.core import repository_storage
+from contextor.core import repository_identity
+from contextor.core import windows_private_directory as private
+
+from contextor.core.registry_admission import (
+    RegistryAdmissionUnavailableError,
+)
+from contextor.core.registry_migration_inventory import (
+    REGISTRY_JSON_FILES,
+    RegistryMigrationError,
+)
+from contextor.core.registry_root_inventory import (
+    inspect_registry_root_for_migration,
+    registry_root_payload_matches,
+)
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Requires native Windows registry migration",
+)
+
+
+@pytest.fixture
+def migration_domain(tmp_path, monkeypatch):
+    import win32security
+
+    parent = tmp_path / "trusted-parent"
+    parent.mkdir()
+
+    sid = private._current_token_user_sid()
+
+    descriptor = (
+        win32security
+        .ConvertStringSecurityDescriptorToSecurityDescriptor(
+            private._private_directory_sddl(sid),
+            win32security.SDDL_REVISION_1,
+        )
+    )
+
+    win32security.SetNamedSecurityInfo(
+        str(parent),
+        win32security.SE_FILE_OBJECT,
+        win32security.DACL_SECURITY_INFORMATION
+        | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
+        None,
+        None,
+        descriptor.GetSecurityDescriptorDacl(),
+        None,
+    )
+
+    private._assert_trusted_parent_acl(parent)
+
+    directory = private.create_private_directory(
+        parent,
+        "admission",
+    )
+
+    source = parent / "source"
+    source.mkdir()
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(source),
+    )
+
+    monkeypatch.setattr(
+        registry_admission,
+        "provision_registry_admission_directory",
+        lambda: directory,
+    )
+
+    owner = (
+        registry_process_admission
+        ._ProcessRegistryAdmission()
+    )
+
+    monkeypatch.setattr(
+        registry_process_admission,
+        "_process_admission",
+        owner,
+    )
+
+    try:
+        yield source, directory, owner
+    finally:
+        owner._close_at_exit()
+
+
+@pytest.fixture(autouse=True)
+def isolate_registry_process_admission(
+    migration_domain,
+):
+    """Replace ordinary pytest isolation with real isolated routing."""
+
+    yield
+
+
+def _create_identity(source, repo_root):
+    repo_root.mkdir(
+        parents=True,
+        exist_ok=True,
+    )
+
+    repo_id = f"ctx_{uuid.uuid4().hex[:8]}"
+
+    directory = (
+        source
+        / f"{repo_root.name}__{repo_id}"
+    )
+
+    directory.mkdir()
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
+        (directory / name).write_bytes(
+            json.dumps(
+                payload,
+                indent=2,
+            ).encode("utf-8")
+        )
+
+    return directory, repo_id
+
+
+def _snapshot(directory):
+    return {
+        item.relative_to(directory): item.read_bytes()
+        for item in directory.rglob("*")
+        if item.is_file()
+    }
+
+
+def _routing_file(directory):
+    return directory / routing.ROUTING_FILE_NAME
+
+
+def _generations(directory):
+    return {
+        item.name
+        for item in directory.iterdir()
+        if routing._generation_name_is_valid(
+            item.name
+        )
+    }
+
+
+def test_legacy_routing_before_migration(
+    migration_domain,
+):
+    source, directory, _ = migration_domain
+
+    assert (
+        repository_storage.repository_registry_root()
+        == source
+    )
+
+    assert not _routing_file(directory).exists()
+
+
+def test_migration_preserves_payload_and_identity(
+    migration_domain,
+    tmp_path,
+    monkeypatch,
+):
+    source, directory, _ = migration_domain
+
+    repo = tmp_path / "repository"
+
+    original, repo_id = _create_identity(
+        source,
+        repo,
+    )
+
+    before = _snapshot(source)
+
+    destination = (
+        migration.migrate_registry_offline()
+    )
+
+    assert _snapshot(source) == before
+    assert _snapshot(destination) == before
+
+    assert (
+        routing._read_published_registry_root(directory)
+        == destination
+    )
+
+    assert registry_root_payload_matches(
+        inspect_registry_root_for_migration(source),
+        inspect_registry_root_for_migration(destination),
+    )
+
+    monkeypatch.delenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        raising=False,
+    )
+
+    assert (
+        repository_storage.repository_registry_root()
+        == destination
+    )
+
+    identity, registry_directory = (
+        repository_identity.ensure_repository_identity(
+            repo
+        )
+    )
+
+    assert identity.repo_id == repo_id
+    assert registry_directory.parent == destination
+    assert registry_directory.name == original.name
+    assert _snapshot(source) == before
+
+
+def test_matching_override_is_accepted(
+    migration_domain,
+    monkeypatch,
+):
+    destination = (
+        migration.migrate_registry_offline()
+    )
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(destination),
+    )
+
+    assert (
+        repository_storage.repository_registry_root()
+        == destination
+    )
+
+
+def test_stale_override_is_rejected(
+    migration_domain,
+):
+    source, directory, _ = migration_domain
+
+    destination = (
+        migration.migrate_registry_offline()
+    )
+
+    assert destination != source
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="override conflicts",
+    ):
+        repository_storage.repository_registry_root()
+
+    assert source.is_dir()
+
+    assert (
+        routing._read_published_registry_root(directory)
+        == destination
+    )
+
+
+def test_corrupt_routing_never_falls_back(
+    migration_domain,
+):
+    source, directory, _ = migration_domain
+
+    record = _routing_file(directory)
+    record.write_bytes(b"invalid routing")
+
+    with pytest.raises(RegistryMigrationError):
+        repository_storage.repository_registry_root()
+
+    assert source.is_dir()
+    assert record.read_bytes() == b"invalid routing"
+
+
+def test_runtime_blocks_migration(
+    migration_domain,
+):
+    source, directory, _ = migration_domain
+
+    assert (
+        repository_storage.repository_registry_root()
+        == source
+    )
+
+    with pytest.raises(
+        RegistryAdmissionUnavailableError
+    ):
+        migration.migrate_registry_offline()
+
+    assert not _routing_file(directory).exists()
+    assert _generations(directory) == set()
+
+
+def test_exclusive_blocks_runtime_before_routing(
+    migration_domain,
+    monkeypatch,
+):
+    def unexpected_routing():
+        pytest.fail(
+            "Routing reached after admission failure"
+        )
+
+    monkeypatch.setattr(
+        repository_storage,
+        "_published_registry_root",
+        unexpected_routing,
+    )
+
+    with registry_admission.registry_migration_admission():
+        with pytest.raises(
+            RegistryAdmissionUnavailableError
+        ):
+            repository_storage.repository_registry_root()
+
+
+def test_existing_routing_blocks_second_migration(
+    migration_domain,
+):
+    source, directory, _ = migration_domain
+
+    destination = (
+        migration.migrate_registry_offline()
+    )
+
+    before = _routing_file(directory).read_bytes()
+    generations = _generations(directory)
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="already published",
+    ):
+        migration.migrate_registry_offline()
+
+    assert (
+        _routing_file(directory).read_bytes()
+        == before
+    )
+
+    assert _generations(directory) == generations
+
+    assert (
+        routing._read_published_registry_root(directory)
+        == destination
+    )
+
+
+def test_invalid_source_prevents_generation_creation(
+    migration_domain,
+):
+    source, directory, _ = migration_domain
+
+    marker = source / "unexpected"
+    marker.write_bytes(b"preserved")
+
+    with pytest.raises(RegistryMigrationError):
+        migration.migrate_registry_offline()
+
+    assert marker.read_bytes() == b"preserved"
+    assert not _routing_file(directory).exists()
+    assert _generations(directory) == set()
+
+
+def test_missing_source_prevents_generation_creation(
+    migration_domain,
+    monkeypatch,
+    tmp_path,
+):
+    _, directory, _ = migration_domain
+
+    missing = tmp_path / "missing-registry"
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(missing),
+    )
+
+    with pytest.raises(RegistryMigrationError):
+        migration.migrate_registry_offline()
+
+    assert not missing.exists()
+    assert not _routing_file(directory).exists()
+    assert _generations(directory) == set()
+
+
+def test_copy_failure_preserves_routing_and_source(
+    migration_domain,
+    tmp_path,
+    monkeypatch,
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
+    error = RegistryMigrationError(
+        "Simulated copy failure"
+    )
+
+    def fail(source_root, destination_root):
+        (destination_root / "partial").write_bytes(
+            b"incomplete"
+        )
+
+        raise error
+
+    monkeypatch.setattr(
+        migration,
+        "_copy_registry_payload",
+        fail,
+    )
+
+    with pytest.raises(
+        RegistryMigrationError
+    ) as exc_info:
+        migration.migrate_registry_offline()
+
+    assert exc_info.value is error
+    assert _snapshot(source) == before
+    assert not _routing_file(directory).exists()
+    assert len(_generations(directory)) == 1
+
+    assert (
+        repository_storage.repository_registry_root()
+        == source
+    )
+
+
+def test_publication_failure_allows_fresh_retry(
+    migration_domain,
+    tmp_path,
+    monkeypatch,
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
+    original = migration._publish_registry_root
+
+    error = RegistryMigrationError(
+        "Simulated publication failure"
+    )
+
+    def fail(admission_directory, generation):
+        raise error
+
+    with monkeypatch.context() as patch:
+        patch.setattr(
+            migration,
+            "_publish_registry_root",
+            fail,
+        )
+
+        with pytest.raises(
+            RegistryMigrationError
+        ) as exc_info:
+            migration.migrate_registry_offline()
+
+        assert exc_info.value is error
+
+    assert (
+        migration._publish_registry_root
+        is original
+    )
+
+    assert _snapshot(source) == before
+    assert not _routing_file(directory).exists()
+
+    previous = _generations(directory)
+
+    assert len(previous) == 1
+
+    destination = (
+        migration.migrate_registry_offline()
+    )
+
+    current = _generations(directory)
+
+    assert previous < current
+    assert len(current) == 2
+
+    assert (
+        destination.parent.name
+        not in previous
+    )
+
+    assert _snapshot(source) == before
+    assert _snapshot(destination) == before
+
+
+def test_exclusive_is_held_during_copy_and_publication(
+    migration_domain,
+    monkeypatch,
+):
+    original_copy = (
+        migration._copy_registry_payload
+    )
+
+    original_publish = (
+        migration._publish_registry_root
+    )
+
+    events = []
+
+    def assert_runtime_blocked():
+        with pytest.raises(
+            RegistryAdmissionUnavailableError
+        ):
+            with registry_admission.registry_runtime_admission():
+                pytest.fail(
+                    "Runtime admitted during migration"
+                )
+
+    def checked_copy(source, destination):
+        assert_runtime_blocked()
+        events.append("copy")
+
+        return original_copy(
+            source,
+            destination,
+        )
+
+    def checked_publish(directory, generation):
+        assert_runtime_blocked()
+        events.append("publish")
+
+        return original_publish(
+            directory,
+            generation,
+        )
+
+    monkeypatch.setattr(
+        migration,
+        "_copy_registry_payload",
+        checked_copy,
+    )
+
+    monkeypatch.setattr(
+        migration,
+        "_publish_registry_root",
+        checked_publish,
+    )
+
+    migration.migrate_registry_offline()
+
+    assert events == [
+        "copy",
+        "publish",
+    ]
+
+    with registry_admission.registry_runtime_admission():
+        pass
+
+
+def test_unpublished_generation_is_not_runtime_root(
+    migration_domain,
+):
+    source, directory, _ = migration_domain
+
+    generation = routing._new_registry_generation_name()
+
+    from contextor.core.private_registry_provisioning import (
+        provision_private_registry_root,
+    )
+
+    destination = provision_private_registry_root(
+        directory / generation
+    )
+
+    assert destination.is_dir()
+
+    assert (
+        repository_storage.repository_registry_root()
+        == source
+    )
+
+    assert not _routing_file(directory).exists()
+
+
+def test_source_inside_admission_is_rejected(
+    migration_domain,
+    monkeypatch,
+):
+    _, directory, _ = migration_domain
+
+    nested = private.create_private_directory(
+        directory,
+        "nested-source",
+    )
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(nested),
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="roots overlap",
+    ):
+        migration.migrate_registry_offline()
+
+    assert nested.is_dir()
+    assert not _routing_file(directory).exists()
+    assert _generations(directory) == set()
+
```

## VERDICT

**PASS** — dosłowny zakres integracji migratora i providera wykonany; wszystkie wskazane testy oraz celowana kontrola źródeł przeszły.
