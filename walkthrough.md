# MCP-15-I4C1 — EMPTY STORAGE INITIALIZATION

## IMPLEMENTATION

DIRECT_EVIDENCE: `registry_storage_transition.py` introduces a typed retirement record whose `source=None` represents empty initialization. The retirement reader validates the record and wraps admission validation failures as `RegistryMigrationError`. The empty-admission path creates absent legacy coordination directory and lock, then acquires legacy and destination exclusive locks. `registry_migration.py` adds the private `_initialize_empty_registry_storage` entry point; no runtime consumer or public export was added.

## EMPTY_STORAGE_CONTRACT

CONTRACT_PROVED by focused tests: explicit `confirm_no_legacy_payload=True` is required before storage effects; configured override and either existing legacy location block initialization; fresh initialization publishes an empty generation and a `source=null` retirement record. The no-legacy check runs before admission and again under both exclusive locks. The second check rejects a source appearing between those points.

## LEGACY_AUTHORITY_EXCLUSION

CODE_PATH_PROVED: `_read_published_registry_root(legacy)` rejects the retirement record. `_migrate_registry_storage_offline` refuses retirement with `source=None` before selecting a payload source. Existing pinned-source retirement and old-format routing records block empty initialization without rewriting their bytes.

## RETIREMENT_ERROR_CONTRACT

CONTRACT_PROVED: invalid retirement files, including hardlink and reparse cases, surface as `RegistryMigrationError`; for those two cases the underlying `RegistryAdmissionError` remains the cause. The retirement publisher accepts `Path | None` and verifies the committed record.

## INTERRUPTION_AND_RETRY

CONTRACT_PROVED: failure before retirement leaves neither authority published. Failure after retirement but before destination routing leaves an unpublished generation; retry creates another generation and publishes that one. A published route blocks repeat initialization. Active shared admission on either lock blocks exclusive initialization. Tests check both locks remain held through inventory and both publication stages.

## TEST_RESULTS

DIRECT_EVIDENCE: `.venv\\Scripts\\python.exe -m pytest -q tests/test_registry_storage_transition.py tests/test_registry_storage_migration.py tests/test_registry_storage_initialization.py tests/test_registry_migration.py tests/test_registry_migration_routing.py` → **96 passed in 11.18s**. `git diff --check` reported no whitespace errors.

## UNKNOWN

No production storage was created or migrated. No LIVE runtime adoption was tested. The tests use isolated Windows directories and mocked system locations; they do not prove safety against a malicious concurrent replacement of filesystem ancestors, which the existing ancestor-chain checker explicitly does not guarantee.

## FILES_CHANGED

- `contextor/core/registry_storage_transition.py`
- `contextor/core/registry_migration.py`
- `tests/test_registry_storage_migration.py`
- `tests/test_registry_storage_initialization.py`

## EXACT_DIFFS

Full actual diffs follow. `walkthrough.md` is the report and is excluded from FILES_CHANGED.

diff --git a/contextor/core/registry_migration.py b/contextor/core/registry_migration.py
index 9865662..2168ff0 100644
--- a/contextor/core/registry_migration.py
+++ b/contextor/core/registry_migration.py
@@ -33,6 +33,9 @@ from contextor.core.registry_storage_transition import (
     registry_storage_transition_admission,
 )
 from contextor.core.repository_storage import (
+    _configured_registry_root,
+    _default_windows_registry_path,
+    _legacy_installation_registry_path,
     _registry_root_before_resolution,
 )
 from contextor.core.windows_private_directory import (
@@ -157,14 +160,23 @@ def _migrate_registry_storage_offline(
                     "Registry routing is already published"
                 )
 
-            retired_source = _read_legacy_retirement(
+            retirement = _read_legacy_retirement(
                 legacy
             )
 
+            if (
+                retirement is not None
+                and retirement.source is None
+            ):
+                raise RegistryMigrationError(
+                    "Empty storage initialization is pending; "
+                    "legacy payload migration is not authorized"
+                )
+
             source = _assert_plain_directory_path(
                 _registry_root_before_resolution()
-                if retired_source is None
-                else retired_source
+                if retirement is None
+                else retirement.source
             )
 
             _assert_disjoint_roots(source, legacy)
@@ -207,6 +219,106 @@ def _migrate_registry_storage_offline(
             ) from exc
 
 
+def _assert_no_legacy_registry_payload() -> None:
+    """Reject ambiguous or existing legacy storage."""
+    if _configured_registry_root() is not None:
+        raise RegistryMigrationError(
+            "Registry override prevents empty storage initialization"
+        )
+
+    for candidate in (
+        _default_windows_registry_path(),
+        _legacy_installation_registry_path(),
+    ):
+        try:
+            candidate.lstat()
+        except FileNotFoundError:
+            continue
+
+        raise RegistryMigrationError(
+            f"Legacy registry exists: {candidate}; "
+            "explicit migration is required"
+        )
+
+
+def _initialize_empty_registry_storage(
+    *,
+    confirm_no_legacy_payload: bool = False,
+) -> Path:
+    """Publish a new empty registry under exclusive admission."""
+    if os.name != "nt":
+        raise RegistryMigrationError(
+            "Private registry initialization requires Windows"
+        )
+
+    if confirm_no_legacy_payload is not True:
+        raise RegistryMigrationError(
+            "Explicit empty registry initialization is required"
+        )
+
+    try:
+        _assert_no_legacy_registry_payload()
+
+        with registry_storage_transition_admission(
+            initialize_empty=True,
+        ) as (legacy, directory):
+
+            if _read_published_registry_root(directory) is not None:
+                raise RegistryMigrationError(
+                    "Registry routing is already published"
+                )
+
+            retirement = _read_legacy_retirement(legacy)
+
+            if (
+                retirement is not None
+                and retirement.source is not None
+            ):
+                raise RegistryMigrationError(
+                    "Legacy payload migration is pending"
+                )
+
+            _assert_no_legacy_registry_payload()
+
+            generation = _new_registry_generation_name()
+
+            destination = provision_private_registry_root(
+                directory / generation
+            )
+
+            inventory = inspect_registry_root_for_migration(
+                destination
+            )
+
+            if inventory.repositories:
+                raise RegistryMigrationError(
+                    "New registry generation is not empty"
+                )
+
+            _publish_legacy_retirement(
+                legacy,
+                None,
+            )
+
+            return _publish_registry_root(
+                directory,
+                generation,
+            )
+
+    except RegistryMigrationError:
+        raise
+
+    except (
+        OSError,
+        ValueError,
+        TypeError,
+        PrivateDirectoryError,
+    ) as exc:
+        raise RegistryMigrationError(
+            "Cannot initialize empty registry storage"
+        ) from exc
+
+
 __all__ = [
     "migrate_registry_offline",
 ]
diff --git a/contextor/core/registry_storage_transition.py b/contextor/core/registry_storage_transition.py
index 9f69c97..0c35deb 100644
--- a/contextor/core/registry_storage_transition.py
+++ b/contextor/core/registry_storage_transition.py
@@ -5,10 +5,12 @@ from __future__ import annotations
 import os
 import json
 from contextlib import contextmanager
+from dataclasses import dataclass
 from pathlib import Path
 from typing import Iterator
 
 from contextor.core.registry_admission import (
+    ADMISSION_LOCK_NAME,
     RegistryAdmissionError,
     _registry_admission_at,
     _validate_lock_file,
@@ -49,21 +51,57 @@ REGISTRY_STORAGE_DIRECTORY_NAME = "registry"
 RETIREMENT_SCHEMA_VERSION = 1
 
 
-def _legacy_coordination_directory() -> Path:
-    """Locate existing legacy coordination without adopting storage."""
+@dataclass(frozen=True)
+class _LegacyRetirement:
+    source: Path | None
+
+
+def _legacy_coordination_directory(
+    *,
+    allow_creation: bool = False,
+) -> Path:
+    """Locate legacy coordination without adopting its payload."""
     profile = _assert_storage_ancestor_chain(
         current_windows_user_profile()
     )
 
-    directory = _assert_plain_directory_path(
-        profile / ADMISSION_DIRECTORY_NAME
-    )
+    directory = profile / ADMISSION_DIRECTORY_NAME
+
+    if allow_creation:
+        try:
+            directory.lstat()
+        except FileNotFoundError:
+            directory = ensure_private_directory(
+                profile,
+                ADMISSION_DIRECTORY_NAME,
+                allow_system_owner=True,
+            )
+
+    directory = _assert_plain_directory_path(directory)
 
     _assert_trusted_parent_acl(directory)
 
     return directory
 
 
+def _ensure_legacy_coordination_lock(
+    directory: Path,
+) -> None:
+    """Create an absent coordination lock without replacing it."""
+    path = directory / ADMISSION_LOCK_NAME
+
+    try:
+        path.lstat()
+    except FileNotFoundError:
+        try:
+            with path.open("xb"):
+                pass
+        except FileExistsError:
+            pass
+
+    _validate_legacy_coordination_lock(path)
+
+
 def _validate_legacy_coordination_lock(path: Path) -> None:
     """Require an existing plain lock protected against mutation."""
     try:
@@ -80,14 +118,19 @@ def _validate_legacy_coordination_lock(path: Path) -> None:
 
 def _validate_retirement_file(path: Path) -> None:
     """Check integrity of a legacy coordination record."""
-    path.lstat()
-    _validate_lock_file(path)
-    _assert_filesystem_object_acl(path)
+    try:
+        path.lstat()
+        _validate_lock_file(path)
+        _assert_filesystem_object_acl(path)
+    except RegistryAdmissionError as exc:
+        raise RegistryMigrationError(
+            "Invalid legacy retirement file"
+        ) from exc
 
 
 def _read_legacy_retirement(
     directory: Path,
-) -> Path | None:
+) -> _LegacyRetirement | None:
     """Read the pinned migration source from a retirement record."""
     path = directory / ROUTING_FILE_NAME
 
@@ -114,14 +157,22 @@ def _read_legacy_retirement(
             or record["schema_version"]
             != RETIREMENT_SCHEMA_VERSION
             or record["state"] != "retired"
-            or not isinstance(record["source"], str)
-            or not record["source"]
+            or (
+                record["source"] is not None
+                and (
+                    not isinstance(record["source"], str)
+                    or not record["source"]
+                )
+            )
         ):
             raise RegistryMigrationError(
                 "Unsupported legacy routing record; "
                 "storage transition cannot continue"
             )
 
+        if record["source"] is None:
+            return _LegacyRetirement(source=None)
+
         source = Path(record["source"])
 
         if (
@@ -132,7 +183,7 @@ def _read_legacy_retirement(
                 "Invalid retirement source path"
             )
 
-        return source
+        return _LegacyRetirement(source=source)
 
     except RegistryMigrationError:
         raise
@@ -149,18 +200,18 @@ def _read_legacy_retirement(
 
 def _publish_legacy_retirement(
     directory: Path,
-    source: Path,
+    source: Path | None,
 ) -> None:
-    """Retire the old authority without replacing existing routing.
+    """Retire the old authority under both exclusive locks."""
+    if source is not None:
+        source = _assert_plain_directory_path(source)
 
-    Requires exclusive admission in both storage locations.
-    """
-    source = _assert_plain_directory_path(source)
+    expected = _LegacyRetirement(source=source)
 
     existing = _read_legacy_retirement(directory)
 
     if existing is not None:
-        if existing != source:
+        if existing != expected:
             raise RegistryMigrationError(
                 "Retirement source conflicts with migration source"
             )
@@ -171,12 +222,16 @@ def _publish_legacy_retirement(
         {
             "schema_version": RETIREMENT_SCHEMA_VERSION,
             "state": "retired",
-            "source": str(source),
+            "source": (
+                str(source)
+                if source is not None
+                else None
+            ),
         },
         validator=_validate_retirement_file,
     )
 
-    if _read_legacy_retirement(directory) != source:
+    if _read_legacy_retirement(directory) != expected:
         raise RegistryMigrationError(
             "Legacy retirement publication verification failed"
         )
@@ -192,6 +247,8 @@ def provision_registry_storage_directory() -> Path:
 
 @contextmanager
 def registry_storage_transition_admission(
+    *,
+    initialize_empty: bool = False,
 ) -> Iterator[tuple[Path, Path]]:
     """Hold both exclusive locks during a storage transition.
 
@@ -203,7 +260,12 @@ def registry_storage_transition_admission(
             "Registry storage transition requires Windows"
         )
 
-    legacy = _legacy_coordination_directory()
+    legacy = _legacy_coordination_directory(
+        allow_creation=initialize_empty,
+    )
+
+    if initialize_empty:
+        _ensure_legacy_coordination_lock(legacy)
 
     with _registry_admission_at(
         legacy,
diff --git a/tests/test_registry_storage_migration.py b/tests/test_registry_storage_migration.py
index e50cbe9..8ceab3c 100644
--- a/tests/test_registry_storage_migration.py
+++ b/tests/test_registry_storage_migration.py
@@ -116,7 +116,7 @@ def test_migration_preserves_identifiers_bytes_and_source(domain):
         inspect_registry_root_for_migration(source),
         inspect_registry_root_for_migration(destination),
     )
-    assert transition._read_legacy_retirement(legacy) == source
+    assert transition._read_legacy_retirement(legacy).source == source
     assert routing._read_published_registry_root(coordination) == destination
     assert destination.parent.parent == coordination
 
@@ -125,7 +125,7 @@ def test_legacy_reader_rejects_valid_retirement_with_canonical_acl(domain):
     source, legacy, _ = domain
     with transition.registry_storage_transition_admission():
         transition._publish_legacy_retirement(legacy, source)
-    assert transition._read_legacy_retirement(legacy) == source
+    assert transition._read_legacy_retirement(legacy).source == source
     with pytest.raises(RegistryMigrationError):
         routing._read_published_registry_root(legacy)
 
@@ -197,7 +197,7 @@ def test_routing_failure_after_retirement_retries_new_generation(
     coordination = _coordination(private_root)
     abandoned = _generation_names(coordination)
     assert len(abandoned) == 1
-    assert transition._read_legacy_retirement(legacy) == source
+    assert transition._read_legacy_retirement(legacy).source == source
     assert not _record(coordination).exists()
     with pytest.raises(RegistryMigrationError):
         routing._read_published_registry_root(legacy)
@@ -220,7 +220,7 @@ def test_retirement_pins_source_despite_changed_override(
     monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(alternate))
     destination = _migrate()
     assert _snapshot(destination) == _snapshot(source)
-    assert transition._read_legacy_retirement(legacy) == source
+    assert transition._read_legacy_retirement(legacy).source == source
     assert routing._read_published_registry_root(
         _coordination(private_root)
     ) == destination
@@ -318,13 +318,10 @@ def test_invalid_retirement_fails_before_new_authority(
             str(path), security.DACL_SECURITY_INFORMATION, descriptor
         )
 
-    expected_error = (
-        RegistryAdmissionError
-        if invalid in ("hardlink", "reparse")
-        else RegistryMigrationError
-    )
-    with pytest.raises(expected_error):
+    with pytest.raises(RegistryMigrationError) as error:
         _migrate()
+    if invalid in ("hardlink", "reparse"):
+        assert isinstance(error.value.__cause__, RegistryAdmissionError)
     assert not _record(_coordination(private_root)).exists()
     assert _generation_names(_coordination(private_root)) == set()
 
diff --git a/tests/test_registry_storage_initialization.py b/tests/test_registry_storage_initialization.py
new file mode 100644
index 0000000..17f78ab
--- /dev/null
+++ b/tests/test_registry_storage_initialization.py
@@ -0,0 +1,241 @@
+"""Empty private registry initialization in an isolated Windows domain."""
+
+import json
+import os
+
+import pytest
+
+from contextor.core import registry_migration as migration
+from contextor.core import registry_migration_routing as routing
+from contextor.core import registry_storage_transition as transition
+from contextor.core import windows_private_storage as storage
+from contextor.core.registry_admission import (
+    ADMISSION_LOCK_NAME,
+    RegistryAdmissionUnavailableError,
+)
+from contextor.core.registry_admission_directory import ADMISSION_DIRECTORY_NAME
+from contextor.core.registry_migration_inventory import RegistryMigrationError
+from contextor.core.registry_root_inventory import inspect_registry_root_for_migration
+from contextor.core.shared_exclusive_lock import (
+    LockMode,
+    LockUnavailableError,
+    acquire_file_lock,
+)
+from contextor.core.windows_private_directory import (
+    _current_token_user_sid,
+    _private_directory_sddl,
+    validate_private_directory,
+)
+
+
+pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows storage")
+
+
+@pytest.fixture
+def domain(tmp_path, monkeypatch):
+    import win32security as security
+
+    descriptor = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+        _private_directory_sddl(_current_token_user_sid()),
+        security.SDDL_REVISION_1,
+    )
+    security.SetFileSecurity(
+        str(tmp_path), security.DACL_SECURITY_INFORMATION, descriptor
+    )
+    monkeypatch.setattr(transition, "current_windows_user_profile", lambda: tmp_path)
+    monkeypatch.setattr(storage, "windows_application_data_directory", lambda: tmp_path)
+    monkeypatch.setattr(storage, "_assert_existing_ancestor_acl", lambda _: None)
+    monkeypatch.setattr(migration, "_default_windows_registry_path", lambda: tmp_path / "default-registry")
+    monkeypatch.setattr(migration, "_legacy_installation_registry_path", lambda: tmp_path / "installation-registry")
+    monkeypatch.delenv("CONTEXTOR_REGISTRY_DIR", raising=False)
+    return tmp_path
+
+
+def _initialize():
+    return migration._initialize_empty_registry_storage(
+        confirm_no_legacy_payload=True
+    )
+
+
+def _legacy(profile):
+    return profile / ADMISSION_DIRECTORY_NAME
+
+
+def _coordination(profile):
+    return storage.private_storage_path() / transition.REGISTRY_STORAGE_DIRECTORY_NAME
+
+
+def test_explicit_confirmation_precedes_all_effects(domain):
+    with pytest.raises(RegistryMigrationError, match="Explicit"):
+        migration._initialize_empty_registry_storage()
+    assert not _legacy(domain).exists()
+    assert not (domain / storage.APPLICATION_DIRECTORY_NAME).exists()
+
+
+def test_fresh_empty_registry_creates_coordination_and_null_retirement(domain):
+    destination = _initialize()
+    legacy = _legacy(domain)
+    coordination = _coordination(domain)
+    assert validate_private_directory(legacy) == legacy
+    assert (legacy / ADMISSION_LOCK_NAME).is_file()
+    assert validate_private_directory(storage.private_storage_path()) == storage.private_storage_path()
+    assert inspect_registry_root_for_migration(destination).repositories == ()
+    assert transition._read_legacy_retirement(legacy).source is None
+    assert json.loads((legacy / routing.ROUTING_FILE_NAME).read_text(encoding="utf-8"))["source"] is None
+    assert routing._read_published_registry_root(coordination) == destination
+    with pytest.raises(RegistryMigrationError):
+        routing._read_published_registry_root(legacy)
+    with pytest.raises(RegistryMigrationError, match="already published"):
+        _initialize()
+
+
+@pytest.mark.parametrize("candidate", ("default-registry", "installation-registry"))
+def test_existing_legacy_location_blocks_without_side_effects(domain, candidate):
+    (domain / candidate).mkdir()
+    with pytest.raises(RegistryMigrationError, match="Legacy registry exists"):
+        _initialize()
+    assert not _legacy(domain).exists()
+    assert not _coordination(domain).exists()
+
+
+def test_configured_override_blocks_without_side_effects(domain, monkeypatch):
+    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(domain / "override"))
+    with pytest.raises(RegistryMigrationError, match="override"):
+        _initialize()
+    assert not _legacy(domain).exists()
+
+
+def test_existing_pinned_retirement_blocks_without_rewriting(domain):
+    source = domain / "legacy-source"
+    source.mkdir()
+    with transition.registry_storage_transition_admission(initialize_empty=True) as (legacy, _):
+        transition._publish_legacy_retirement(legacy, source)
+    record = legacy / routing.ROUTING_FILE_NAME
+    before = record.read_bytes()
+    with pytest.raises(RegistryMigrationError, match="pending"):
+        _initialize()
+    assert record.read_bytes() == before
+
+
+def test_old_routing_format_blocks_without_rewriting(domain):
+    with transition.registry_storage_transition_admission(initialize_empty=True) as (legacy, _):
+        record = legacy / routing.ROUTING_FILE_NAME
+        record.write_text(json.dumps({
+            "schema_version": routing.ROUTING_SCHEMA_VERSION,
+            "generation": routing._new_registry_generation_name(),
+        }), encoding="utf-8")
+    before = record.read_bytes()
+    with pytest.raises(RegistryMigrationError):
+        _initialize()
+    assert record.read_bytes() == before
+
+
+def test_payload_migration_rejects_null_retirement(domain):
+    _initialize()
+    with pytest.raises(RegistryMigrationError, match="already published"):
+        migration._migrate_registry_storage_offline(
+            accept_unverified_legacy_payload=True
+        )
+    # A retirement-only state can occur after interrupted publication.
+    (_coordination(domain) / routing.ROUTING_FILE_NAME).unlink()
+    with pytest.raises(RegistryMigrationError, match="Empty storage initialization"):
+        migration._migrate_registry_storage_offline(
+            accept_unverified_legacy_payload=True
+        )
+
+
+def test_legacy_shared_lock_blocks_initialization(domain):
+    with transition.registry_storage_transition_admission(initialize_empty=True) as (legacy, _):
+        pass
+    with acquire_file_lock(legacy / ADMISSION_LOCK_NAME, LockMode.SHARED):
+        with pytest.raises(RegistryAdmissionUnavailableError):
+            _initialize()
+    assert transition._read_legacy_retirement(legacy) is None
+
+
+def test_destination_shared_lock_blocks_initialization(domain):
+    with transition.registry_storage_transition_admission(initialize_empty=True) as (_, directory):
+        pass
+    with acquire_file_lock(directory / ADMISSION_LOCK_NAME, LockMode.SHARED):
+        with pytest.raises(RegistryAdmissionUnavailableError):
+            _initialize()
+    assert routing._read_published_registry_root(directory) is None
+
+
+def test_legacy_source_appearing_after_first_check_blocks(domain, monkeypatch):
+    original = migration._assert_no_legacy_registry_payload
+    checks = 0
+
+    def check():
+        nonlocal checks
+        checks += 1
+        if checks == 2:
+            (domain / "default-registry").mkdir()
+        return original()
+
+    monkeypatch.setattr(migration, "_assert_no_legacy_registry_payload", check)
+    with pytest.raises(RegistryMigrationError, match="Legacy registry exists"):
+        _initialize()
+    assert checks == 2
+    assert transition._read_legacy_retirement(_legacy(domain)) is None
+    assert routing._read_published_registry_root(_coordination(domain)) is None
+
+
+def test_failure_after_retirement_retries_new_generation(domain, monkeypatch):
+    original = migration._publish_registry_root
+
+    def fail(*_):
+        raise RegistryMigrationError("publication interrupted")
+
+    monkeypatch.setattr(migration, "_publish_registry_root", fail)
+    with pytest.raises(RegistryMigrationError, match="publication interrupted"):
+        _initialize()
+    directory = _coordination(domain)
+    abandoned = {p.name for p in directory.iterdir() if routing._generation_name_is_valid(p.name)}
+    assert len(abandoned) == 1
+    assert transition._read_legacy_retirement(_legacy(domain)).source is None
+    monkeypatch.setattr(migration, "_publish_registry_root", original)
+    destination = _initialize()
+    assert destination.parent.name not in abandoned
+
+
+def test_failure_before_retirement_does_not_publish_authority(domain, monkeypatch):
+    def fail(*_):
+        raise RegistryMigrationError("inventory interrupted")
+
+    monkeypatch.setattr(migration, "inspect_registry_root_for_migration", fail)
+    with pytest.raises(RegistryMigrationError, match="inventory interrupted"):
+        _initialize()
+    assert transition._read_legacy_retirement(_legacy(domain)) is None
+    assert routing._read_published_registry_root(_coordination(domain)) is None
+
+
+def test_both_locks_held_during_inventory_and_publication(domain, monkeypatch):
+    stages = []
+
+    def check(stage):
+        for directory in (_legacy(domain), _coordination(domain)):
+            with pytest.raises(LockUnavailableError):
+                with acquire_file_lock(directory / ADMISSION_LOCK_NAME, LockMode.SHARED):
+                    pytest.fail("shared admission acquired during " + stage)
+        stages.append(stage)
+
+    for symbol in (
+        "inspect_registry_root_for_migration",
+        "_publish_legacy_retirement",
+        "_publish_registry_root",
+    ):
+        original = getattr(migration, symbol)
+
+        def guarded(*args, _original=original, _symbol=symbol, **kwargs):
+            check(_symbol)
+            return _original(*args, **kwargs)
+
+        monkeypatch.setattr(migration, symbol, guarded)
+
+    _initialize()
+    assert stages == [
+        "inspect_registry_root_for_migration",
+        "_publish_legacy_retirement",
+        "_publish_registry_root",
+    ]
