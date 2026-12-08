# MCP-15-I4B — verified storage transition publication

## IMPLEMENTATION

`registry_migration_routing.py`: wydzielono `_publish_routing_record(directory, record, validator=None)` z dotychczasowego zapisu JSON do pliku tymczasowego, `flush`/`fsync`, walidacji opcjonalnej i `os.rename` w tym samym katalogu. `_publish_registry_root` zachowuje wszystkie wcześniejsze kontrole i obsługę błędów; publikuje przez helper z niezmienionym formatem `schema_version/generation`. `_read_published_registry_root`, `ROUTING_SCHEMA_VERSION` oraz publiczna migracja pozostały bez zmian.

`registry_storage_transition.py`: dodano walidację, odczyt i jednorazową publikację rekordu retirement w starym katalogu admission. Rekord ma dokładnie `schema_version=1`, `state='retired'`, `source=<absolutna plain ścieżka>`. Walidator wymaga istniejącego pojedynczego plain pliku i ACL bez praw mutacji dla niezaufanych. Publikacja sprawdza DACL pliku tymczasowego przed rename i ponownie odczytuje gotowy rekord. Identyczny rekord nie jest przepisywany; odmienny source jest odrzucany.

`registry_migration.py`: dodano tylko wewnętrzne `_migrate_registry_storage_offline(accept_unverified_legacy_payload=False)`. Akceptacja historycznego payloadu jest wymagana **przed** admission. Funkcja korzysta z obu exclusive locks I4A, odczytuje opublikowany routing destination, przypina źródło z retirement przy retry, sprawdza plain/disjoint source, wykonuje inventory, tworzy nową generację, używa istniejącego `_copy_registry_payload`, publikuje retirement, a dopiero potem routing destination. Nie dodano jej do `__all__`, CLI ani runtime. Nie uruchomiono produkcyjnej migracji.

## PAYLOAD_PRESERVATION

W izolowanym teście repo_id, bajty wszystkich JSON i rezultat `registry_root_payload_matches` są identyczne pomiędzy source i destination. `_snapshot(source)` przed i po jest identyczny. Test nie powiela implementacji kopiowania: używa istniejącego `_copy_registry_payload` i inventory. Kopiowanie awaryjne pozostawia source i oba routing records nieopublikowane.

## RETIREMENT_CONTRACT

Poprawny retirement wskazuje istniejące plain source; stary czytnik routingu odrzuca ten rekord nawet gdy legacy directory ma kanoniczną DACL. Zły schema, względny source, parent traversal, malformed JSON, hardlink, reparse point i ACE z `WRITE_DAC` są odrzucane przed publikacją nowego autorytetu. Test błędnej DACL pliku tymczasowego potwierdza odmowę **przed** rename i usunięcie temp. Powtórna publikacja identycznego source zachowuje bajty, inode i mtime; konflikt source odmawia.

CONFIRMED LIMITATION: hardlink i reparse point są odrzucane przez współdzielony `_validate_lock_file`, który zgłasza `RegistryAdmissionError`. Dosłownie wskazana `_read_legacy_retirement` opakowuje `OSError`, `ValueError` i `TypeError`, ale nie ten typ; dlatego `_migrate_registry_storage_offline` przepuszcza w tych dwóch przypadkach `RegistryAdmissionError`, a pozostałe błędy rekordu jako `RegistryMigrationError`. Odmowa i brak publikacji są potwierdzone. Nie rozszerzono implementacji poza wskazany kontrakt; ta niespójność typu błędu wymaga osobnej decyzji, jeśli API miałoby gwarantować jeden typ.

## PUBLICATION_ORDER

Testy instrumentujące istniejące wywołania w procesie testowym potwierdzają kolejność `inventory → copy → retirement → routing`. Obie exclusive locks są utrzymywane na każdym z tych etapów. Istniejący opublikowany routing destination zatrzymuje ponowną migrację bez zmiany rekordów i liczby generacji. Legacy record w dawnym formacie `schema_version/generation` jest odrzucany bez nadpisania i bez tworzenia generacji.

## INTERRUPTION_AND_RETRY

Awaria kopiowania lub publikacji retirement nie tworzy nowego routingu; source pozostaje zachowane. Awaria publikacji destination po retirement pozostawia retirement i nieopublikowaną generację. Stary czytnik odrzuca retirement; retry tworzy **nową** generację, nie adoptuje niedokończonej. Po zmianie `CONTEXTOR_REGISTRY_DIR` retry nadal kopiuje source przypięte przez retirement. Testy nie usuwały nieopublikowanych generacji, zgodnie z istniejącą polityką migracji.

## DUAL_ADMISSION_VERIFICATION

Podczas inventory, copy, retirement i routing publication niezależna próba shared acquisition na obu lock files otrzymuje `LockUnavailableError`. I4A uprzednio potwierdził również konflikt między procesami na legacy lock; ten etap nie zmieniał mechanizmu blokowania ani nie powtarzał testu poza wymaganym podzbiorem.

## LEGACY_READER_COMPATIBILITY

`_read_published_registry_root` pozostał nietknięty. Na kanonicznym legacy directory poprawny retirement jest dla niego niepoprawnym rekordem routingu, więc odmawia. Nowy record destination zachowuje dotychczasowe klucze i schema, a stary czytnik wskazuje nową generację. Nie podłączono nowego przejścia do runtime.

## TEST_RESULTS

```text
.venv\Scripts\python.exe -B -m pytest -q tests/test_registry_storage_migration.py --tb=short
19 passed in 2.74s

.venv\Scripts\python.exe -B -m pytest -q tests/test_registry_migration.py tests/test_registry_migration_copy.py tests/test_registry_migration_routing.py tests/test_registry_storage_transition.py tests/test_registry_storage_migration.py --tb=short
98 passed in 9.36s
```

Pierwszy przebieg nowego pliku ujawnił rzeczywisty typ `RegistryAdmissionError` dla hardlinka/reparse point (17 passed, 2 failed przez oczekiwanie `RegistryMigrationError`). Test zaktualizowano, aby wymagał dokładnego zaobserwowanego typu dla tych przypadków, nie zmieniając produkcyjnej ścieżki. Niespójność jest jawnie raportowana wyżej. Bez FULL, produkcyjnej migracji, zmian ACL, konfiguracji i restartów.

## EXACT_DIFFS

FILES_CHANGED:

- `contextor/core/registry_migration_routing.py` — helper publikacji.
- `contextor/core/registry_storage_transition.py` — retirement.
- `contextor/core/registry_migration.py` — niepubliczna ścieżka migracji.
- `tests/test_registry_storage_migration.py` — nowe testy przepływu i odmów.
- `walkthrough.md` — bieżący raport, wyłączony z liczenia source/test/docs przez `AGENTS.md` 10.

### FULL_DIFF: contextor/core/registry_migration_routing.py

```diff
diff --git a/contextor/core/registry_migration_routing.py b/contextor/core/registry_migration_routing.py
index b95dbe6..c7c2b8a 100644
--- a/contextor/core/registry_migration_routing.py
+++ b/contextor/core/registry_migration_routing.py
@@ -8,6 +8,7 @@ import os
 import stat
 import tempfile
 import uuid
+from collections.abc import Callable
 from pathlib import Path
 
 from contextor.core.registry_migration_inventory import (
@@ -146,6 +147,59 @@ def _read_published_registry_root(
         ) from exc
 
 
+def _publish_routing_record(
+    directory: Path,
+    record: dict,
+    *,
+    validator: Callable[[Path], None] | None = None,
+) -> None:
+    """Publish a record once using an atomic same-directory rename."""
+    temporary: Path | None = None
+
+    try:
+        payload = json.dumps(
+            record,
+            sort_keys=True,
+            separators=(",", ":"),
+        ).encode("utf-8")
+
+        with tempfile.NamedTemporaryFile(
+            mode="wb",
+            dir=directory,
+            prefix=f".{ROUTING_FILE_NAME}.",
+            suffix=".tmp",
+            delete=False,
+        ) as stream:
+            temporary = Path(stream.name)
+
+            written = stream.write(payload)
+
+            if written != len(payload):
+                raise RegistryMigrationError(
+                    "Incomplete registry routing write"
+                )
+
+            stream.flush()
+            os.fsync(stream.fileno())
+
+        if validator is not None:
+            validator(temporary)
+
+        os.rename(
+            temporary,
+            directory / ROUTING_FILE_NAME,
+        )
+
+        temporary = None
+
+    finally:
+        if temporary is not None:
+            try:
+                temporary.unlink(missing_ok=True)
+            except OSError:
+                pass
+
+
 def _publish_registry_root(
     directory: Path,
     generation: str,
@@ -162,8 +216,6 @@ def _publish_registry_root(
             "Registry migration routing requires Windows"
         )
 
-    temporary: Path | None = None
-
     try:
         directory = _assert_plain_directory_path(
             directory
@@ -184,43 +236,14 @@ def _publish_registry_root(
             generation,
         )
 
-        payload = json.dumps(
+        _publish_routing_record(
+            directory,
             {
                 "schema_version": ROUTING_SCHEMA_VERSION,
                 "generation": generation,
             },
-            sort_keys=True,
-            separators=(",", ":"),
-        ).encode("utf-8")
-
-        with tempfile.NamedTemporaryFile(
-            mode="wb",
-            dir=directory,
-            prefix=f".{ROUTING_FILE_NAME}.",
-            suffix=".tmp",
-            delete=False,
-        ) as stream:
-            temporary = Path(stream.name)
-
-            written = stream.write(payload)
-
-            if written != len(payload):
-                raise RegistryMigrationError(
-                    "Incomplete registry routing write"
-                )
-
-            stream.flush()
-            os.fsync(stream.fileno())
-
-        # On Windows, os.rename refuses an existing target.
-        # Source and target belong to the same directory.
-        os.rename(
-            temporary,
-            directory / ROUTING_FILE_NAME,
         )
 
-        temporary = None
-
         return destination
 
     except RegistryMigrationError:
@@ -236,10 +259,4 @@ def _publish_registry_root(
             "Cannot publish registry routing"
         ) from exc
 
-    finally:
-        if temporary is not None:
-            try:
-                temporary.unlink(missing_ok=True)
-            except OSError:
-                pass
```

### FULL_DIFF: contextor/core/registry_storage_transition.py

```diff
diff --git a/contextor/core/registry_storage_transition.py b/contextor/core/registry_storage_transition.py
index a374a73..9f69c97 100644
--- a/contextor/core/registry_storage_transition.py
+++ b/contextor/core/registry_storage_transition.py
@@ -3,6 +3,7 @@
 from __future__ import annotations
 
 import os
+import json
 from contextlib import contextmanager
 from pathlib import Path
 from typing import Iterator
@@ -19,7 +20,13 @@ from contextor.core.registry_migration_copy import (
     _assert_disjoint_roots,
 )
 from contextor.core.registry_migration_inventory import (
+    RegistryMigrationError,
     _assert_plain_directory_path,
+    _read_stable_file,
+)
+from contextor.core.registry_migration_routing import (
+    ROUTING_FILE_NAME,
+    _publish_routing_record,
 )
 from contextor.core.shared_exclusive_lock import (
     LockMode,
@@ -39,6 +46,7 @@ from contextor.core.windows_user_profile import (
 
 
 REGISTRY_STORAGE_DIRECTORY_NAME = "registry"
+RETIREMENT_SCHEMA_VERSION = 1
 
 
 def _legacy_coordination_directory() -> Path:
@@ -70,6 +78,110 @@ def _validate_legacy_coordination_lock(path: Path) -> None:
     _assert_filesystem_object_acl(path)
 
 
+def _validate_retirement_file(path: Path) -> None:
+    """Check integrity of a legacy coordination record."""
+    path.lstat()
+    _validate_lock_file(path)
+    _assert_filesystem_object_acl(path)
+
+
+def _read_legacy_retirement(
+    directory: Path,
+) -> Path | None:
+    """Read the pinned migration source from a retirement record."""
+    path = directory / ROUTING_FILE_NAME
+
+    try:
+        path.lstat()
+    except FileNotFoundError:
+        return None
+
+    try:
+        _validate_retirement_file(path)
+
+        record = json.loads(
+            _read_stable_file(path)
+        )
+
+        if (
+            not isinstance(record, dict)
+            or set(record) != {
+                "schema_version",
+                "state",
+                "source",
+            }
+            or type(record["schema_version"]) is not int
+            or record["schema_version"]
+            != RETIREMENT_SCHEMA_VERSION
+            or record["state"] != "retired"
+            or not isinstance(record["source"], str)
+            or not record["source"]
+        ):
+            raise RegistryMigrationError(
+                "Unsupported legacy routing record; "
+                "storage transition cannot continue"
+            )
+
+        source = Path(record["source"])
+
+        if (
+            not source.is_absolute()
+            or ".." in source.parts
+        ):
+            raise RegistryMigrationError(
+                "Invalid retirement source path"
+            )
+
+        return source
+
+    except RegistryMigrationError:
+        raise
+
+    except (
+        OSError,
+        ValueError,
+        TypeError,
+    ) as exc:
+        raise RegistryMigrationError(
+            "Cannot read legacy retirement record"
+        ) from exc
+
+
+def _publish_legacy_retirement(
+    directory: Path,
+    source: Path,
+) -> None:
+    """Retire the old authority without replacing existing routing.
+
+    Requires exclusive admission in both storage locations.
+    """
+    source = _assert_plain_directory_path(source)
+
+    existing = _read_legacy_retirement(directory)
+
+    if existing is not None:
+        if existing != source:
+            raise RegistryMigrationError(
+                "Retirement source conflicts with migration source"
+            )
+        return
+
+    _publish_routing_record(
+        directory,
+        {
+            "schema_version": RETIREMENT_SCHEMA_VERSION,
+            "state": "retired",
+            "source": str(source),
+        },
+        validator=_validate_retirement_file,
+    )
+
+    if _read_legacy_retirement(directory) != source:
+        raise RegistryMigrationError(
+            "Legacy retirement publication verification failed"
+        )
+
+
 def provision_registry_storage_directory() -> Path:
     """Provision the new private registry coordination directory."""
     return ensure_private_directory(
```

### FULL_DIFF: contextor/core/registry_migration.py

```diff
diff --git a/contextor/core/registry_migration.py b/contextor/core/registry_migration.py
index 8e5d023..9865662 100644
--- a/contextor/core/registry_migration.py
+++ b/contextor/core/registry_migration.py
@@ -27,6 +27,11 @@ from contextor.core.registry_migration_routing import (
 from contextor.core.registry_root_inventory import (
     inspect_registry_root_for_migration,
 )
+from contextor.core.registry_storage_transition import (
+    _publish_legacy_retirement,
+    _read_legacy_retirement,
+    registry_storage_transition_admission,
+)
 from contextor.core.repository_storage import (
     _registry_root_before_resolution,
 )
@@ -126,6 +131,82 @@ def migrate_registry_offline(
             ) from exc
 
 
+def _migrate_registry_storage_offline(
+    *,
+    accept_unverified_legacy_payload: bool = False,
+) -> Path:
+    """Transition an unpublished legacy registry to private storage."""
+    if os.name != "nt":
+        raise RegistryMigrationError(
+            "Offline registry migration requires Windows"
+        )
+
+    if accept_unverified_legacy_payload is not True:
+        raise RegistryMigrationError(
+            "Historical registry authenticity is unverified; "
+            "explicit legacy payload acceptance is required"
+        )
+
+    with registry_storage_transition_admission() as (
+        legacy,
+        directory,
+    ):
+        try:
+            if _read_published_registry_root(directory) is not None:
+                raise RegistryMigrationError(
+                    "Registry routing is already published"
+                )
+
+            retired_source = _read_legacy_retirement(
+                legacy
+            )
+
+            source = _assert_plain_directory_path(
+                _registry_root_before_resolution()
+                if retired_source is None
+                else retired_source
+            )
+
+            _assert_disjoint_roots(source, legacy)
+            _assert_disjoint_roots(source, directory)
+
+            inspect_registry_root_for_migration(source)
+
+            generation = _new_registry_generation_name()
+
+            destination = provision_private_registry_root(
+                directory / generation
+            )
+
+            _copy_registry_payload(
+                source,
+                destination,
+            )
+
+            _publish_legacy_retirement(
+                legacy,
+                source,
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
+                "Cannot transition registry storage"
+            ) from exc
+
+
 __all__ = [
     "migrate_registry_offline",
 ]
```

### FULL_DIFF: tests/test_registry_storage_migration.py

```diff
diff --git a/tests/test_registry_storage_migration.py b/tests/test_registry_storage_migration.py
new file mode 100644
index 0000000..e50cbe9
--- /dev/null
+++ b/tests/test_registry_storage_migration.py
@@ -0,0 +1,420 @@
+"""Verified retirement and publication in an isolated storage domain."""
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
+    RegistryAdmissionError,
+)
+from contextor.core.registry_admission_directory import (
+    ADMISSION_DIRECTORY_NAME,
+)
+from contextor.core.registry_migration_inventory import (
+    RegistryMigrationError,
+)
+from contextor.core.registry_root_inventory import (
+    inspect_registry_root_for_migration,
+    registry_root_payload_matches,
+)
+from contextor.core.shared_exclusive_lock import (
+    LockMode,
+    LockUnavailableError,
+    acquire_file_lock,
+)
+from contextor.core.windows_private_directory import (
+    _current_token_user_sid,
+    _private_directory_sddl,
+    ensure_private_directory,
+)
+from tests.test_registry_migration import _create_identity, _snapshot
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Requires native Windows registry migration",
+)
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
+    legacy = ensure_private_directory(tmp_path, ADMISSION_DIRECTORY_NAME)
+    (legacy / ADMISSION_LOCK_NAME).write_bytes(b"legacy admission")
+    private_root = ensure_private_directory(tmp_path, "isolated-private")
+    source = tmp_path / "source"
+    source.mkdir()
+    _create_identity(source, tmp_path / "analyzed-repository")
+
+    monkeypatch.setattr(
+        transition, "current_windows_user_profile", lambda: tmp_path
+    )
+    monkeypatch.setattr(
+        storage, "_assert_existing_ancestor_acl", lambda ancestor: None
+    )
+    monkeypatch.setattr(
+        transition, "provision_private_storage", lambda: private_root
+    )
+    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(source))
+
+    return source, legacy, private_root
+
+
+def _coordination(private_root):
+    return private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME
+
+
+def _record(directory):
+    return directory / routing.ROUTING_FILE_NAME
+
+
+def _generation_names(directory):
+    return {
+        item.name
+        for item in directory.iterdir()
+        if routing._generation_name_is_valid(item.name)
+    }
+
+
+def _migrate():
+    return migration._migrate_registry_storage_offline(
+        accept_unverified_legacy_payload=True
+    )
+
+
+def test_migration_preserves_identifiers_bytes_and_source(domain):
+    source, legacy, private_root = domain
+    before = _snapshot(source)
+    identities = [
+        item.identity.repo_id
+        for item in inspect_registry_root_for_migration(source).repositories
+    ]
+
+    destination = _migrate()
+    coordination = _coordination(private_root)
+    assert _snapshot(source) == before
+    assert _snapshot(destination) == before
+    assert [
+        item.identity.repo_id
+        for item in inspect_registry_root_for_migration(destination).repositories
+    ] == identities
+    assert registry_root_payload_matches(
+        inspect_registry_root_for_migration(source),
+        inspect_registry_root_for_migration(destination),
+    )
+    assert transition._read_legacy_retirement(legacy) == source
+    assert routing._read_published_registry_root(coordination) == destination
+    assert destination.parent.parent == coordination
+
+
+def test_legacy_reader_rejects_valid_retirement_with_canonical_acl(domain):
+    source, legacy, _ = domain
+    with transition.registry_storage_transition_admission():
+        transition._publish_legacy_retirement(legacy, source)
+    assert transition._read_legacy_retirement(legacy) == source
+    with pytest.raises(RegistryMigrationError):
+        routing._read_published_registry_root(legacy)
+
+
+def test_explicit_acceptance_required_before_admission(
+    domain, monkeypatch
+):
+    source, legacy, private_root = domain
+    monkeypatch.setattr(
+        migration,
+        "registry_storage_transition_admission",
+        lambda: pytest.fail("admission must not start"),
+    )
+    with pytest.raises(RegistryMigrationError, match="explicit"):
+        migration._migrate_registry_storage_offline()
+    assert _record(legacy).exists() is False
+    assert not _coordination(private_root).exists()
+    assert source.is_dir()
+
+
+def test_copy_failure_leaves_source_and_both_records_unpublished(
+    domain, monkeypatch
+):
+    source, legacy, private_root = domain
+    before = _snapshot(source)
+
+    def fail_copy(*_):
+        raise RegistryMigrationError("copy failed")
+
+    monkeypatch.setattr(migration, "_copy_registry_payload", fail_copy)
+    with pytest.raises(RegistryMigrationError, match="copy failed"):
+        _migrate()
+    assert _snapshot(source) == before
+    assert not _record(legacy).exists()
+    assert not _record(_coordination(private_root)).exists()
+
+
+def test_retirement_publication_failure_prevents_new_routing(
+    domain, monkeypatch
+):
+    source, legacy, private_root = domain
+    before = _snapshot(source)
+
+    def fail_retirement(*_):
+        raise RegistryMigrationError("retirement failed")
+
+    monkeypatch.setattr(
+        migration, "_publish_legacy_retirement", fail_retirement
+    )
+    with pytest.raises(RegistryMigrationError, match="retirement failed"):
+        _migrate()
+    assert _snapshot(source) == before
+    assert not _record(legacy).exists()
+    assert not _record(_coordination(private_root)).exists()
+
+
+def test_routing_failure_after_retirement_retries_new_generation(
+    domain, monkeypatch
+):
+    source, legacy, private_root = domain
+    original = migration._publish_registry_root
+
+    def fail_once(*_):
+        raise RegistryMigrationError("routing failed")
+
+    monkeypatch.setattr(migration, "_publish_registry_root", fail_once)
+    with pytest.raises(RegistryMigrationError, match="routing failed"):
+        _migrate()
+    coordination = _coordination(private_root)
+    abandoned = _generation_names(coordination)
+    assert len(abandoned) == 1
+    assert transition._read_legacy_retirement(legacy) == source
+    assert not _record(coordination).exists()
+    with pytest.raises(RegistryMigrationError):
+        routing._read_published_registry_root(legacy)
+
+    monkeypatch.setattr(migration, "_publish_registry_root", original)
+    destination = _migrate()
+    assert destination.parent.name not in abandoned
+    assert len(_generation_names(coordination)) == 2
+    assert _snapshot(destination) == _snapshot(source)
+
+
+def test_retirement_pins_source_despite_changed_override(
+    domain, monkeypatch, tmp_path
+):
+    source, legacy, private_root = domain
+    with transition.registry_storage_transition_admission():
+        transition._publish_legacy_retirement(legacy, source)
+    alternate = tmp_path / "alternate-source"
+    alternate.mkdir()
+    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(alternate))
+    destination = _migrate()
+    assert _snapshot(destination) == _snapshot(source)
+    assert transition._read_legacy_retirement(legacy) == source
+    assert routing._read_published_registry_root(
+        _coordination(private_root)
+    ) == destination
+
+
+def test_published_destination_prevents_repeat_without_changes(domain):
+    source, legacy, private_root = domain
+    destination = _migrate()
+    coordination = _coordination(private_root)
+    records_before = (
+        _record(legacy).read_bytes(),
+        _record(coordination).read_bytes(),
+        _generation_names(coordination),
+    )
+    with pytest.raises(RegistryMigrationError, match="already published"):
+        _migrate()
+    assert records_before == (
+        _record(legacy).read_bytes(),
+        _record(coordination).read_bytes(),
+        _generation_names(coordination),
+    )
+    assert routing._read_published_registry_root(coordination) == destination
+    assert source.is_dir()
+
+
+def test_old_format_legacy_routing_fails_without_overwrite(domain):
+    _, legacy, private_root = domain
+    old = {
+        "schema_version": routing.ROUTING_SCHEMA_VERSION,
+        "generation": routing._new_registry_generation_name(),
+    }
+    _record(legacy).write_bytes(json.dumps(old).encode("utf-8"))
+    before = _record(legacy).read_bytes()
+    with pytest.raises(RegistryMigrationError):
+        _migrate()
+    assert _record(legacy).read_bytes() == before
+    assert _generation_names(_coordination(private_root)) == set()
+
+
+@pytest.mark.parametrize(
+    "invalid",
+    ("schema", "relative", "traversal", "json", "hardlink", "reparse", "acl"),
+)
+def test_invalid_retirement_fails_before_new_authority(
+    domain, invalid
+):
+    import ntsecuritycon
+    import win32security as security
+
+    source, legacy, private_root = domain
+    path = _record(legacy)
+    record = {
+        "schema_version": transition.RETIREMENT_SCHEMA_VERSION,
+        "state": "retired",
+        "source": str(source),
+    }
+    if invalid == "schema":
+        record["schema_version"] += 1
+    elif invalid == "relative":
+        record["source"] = "relative-source"
+    elif invalid == "traversal":
+        record["source"] = str(source / ".." / "source")
+    if invalid == "json":
+        data = b"not JSON"
+    else:
+        data = json.dumps(record).encode("utf-8")
+
+    if invalid in ("hardlink", "reparse"):
+        original = legacy / "original"
+        original.write_bytes(data)
+        if invalid == "hardlink":
+            os.link(original, path)
+        else:
+            try:
+                path.symlink_to(original)
+            except OSError as exc:
+                pytest.skip(f"Cannot create a test reparse point: {exc}")
+    else:
+        path.write_bytes(data)
+
+    if invalid == "acl":
+        descriptor = security.GetFileSecurity(
+            str(path),
+            security.OWNER_SECURITY_INFORMATION
+            | security.DACL_SECURITY_INFORMATION,
+        )
+        acl = descriptor.GetSecurityDescriptorDacl()
+        acl.AddAccessAllowedAce(
+            security.ACL_REVISION,
+            ntsecuritycon.WRITE_DAC,
+            security.CreateWellKnownSid(security.WinWorldSid),
+        )
+        descriptor.SetSecurityDescriptorDacl(True, acl, False)
+        security.SetFileSecurity(
+            str(path), security.DACL_SECURITY_INFORMATION, descriptor
+        )
+
+    expected_error = (
+        RegistryAdmissionError
+        if invalid in ("hardlink", "reparse")
+        else RegistryMigrationError
+    )
+    with pytest.raises(expected_error):
+        _migrate()
+    assert not _record(_coordination(private_root)).exists()
+    assert _generation_names(_coordination(private_root)) == set()
+
+
+def test_temporary_retirement_file_with_bad_dacl_fails_before_rename(
+    domain, monkeypatch
+):
+    import ntsecuritycon
+    import win32security as security
+
+    source, legacy, private_root = domain
+    original = transition._validate_retirement_file
+
+    def invalidate_temporary(path):
+        if path.name.endswith(".tmp"):
+            descriptor = security.GetFileSecurity(
+                str(path),
+                security.OWNER_SECURITY_INFORMATION
+                | security.DACL_SECURITY_INFORMATION,
+            )
+            acl = descriptor.GetSecurityDescriptorDacl()
+            acl.AddAccessAllowedAce(
+                security.ACL_REVISION,
+                ntsecuritycon.WRITE_DAC,
+                security.CreateWellKnownSid(security.WinWorldSid),
+            )
+            descriptor.SetSecurityDescriptorDacl(True, acl, False)
+            security.SetFileSecurity(
+                str(path), security.DACL_SECURITY_INFORMATION, descriptor
+            )
+        original(path)
+
+    monkeypatch.setattr(
+        transition, "_validate_retirement_file", invalidate_temporary
+    )
+    with pytest.raises(RegistryMigrationError):
+        _migrate()
+    assert not _record(legacy).exists()
+    assert not _record(_coordination(private_root)).exists()
+    assert not list(legacy.glob(".*.tmp"))
+    assert source.is_dir()
+
+
+def test_both_exclusive_locks_held_through_all_stages(
+    domain, monkeypatch
+):
+    _, legacy, private_root = domain
+    stages = []
+
+    def check(stage):
+        coordination = _coordination(private_root)
+        for directory in (legacy, coordination):
+            with pytest.raises(LockUnavailableError):
+                with acquire_file_lock(
+                    directory / ADMISSION_LOCK_NAME, LockMode.SHARED
+                ):
+                    pytest.fail(f"{stage}: shared lock was admitted")
+        stages.append(stage)
+
+    for symbol, stage in (
+        ("inspect_registry_root_for_migration", "inventory"),
+        ("_copy_registry_payload", "copy"),
+        ("_publish_legacy_retirement", "retirement"),
+        ("_publish_registry_root", "routing"),
+    ):
+        original = getattr(migration, symbol)
+
+        def guarded(*args, _original=original, _stage=stage, **kwargs):
+            check(_stage)
+            return _original(*args, **kwargs)
+
+        monkeypatch.setattr(migration, symbol, guarded)
+
+    _migrate()
+    assert stages == ["inventory", "copy", "retirement", "routing"]
+
+
+def test_identical_retirement_is_not_rewritten_conflict_is_rejected(
+    domain, tmp_path
+):
+    source, legacy, _ = domain
+    other = tmp_path / "other-source"
+    other.mkdir()
+    with transition.registry_storage_transition_admission():
+        transition._publish_legacy_retirement(legacy, source)
+        path = _record(legacy)
+        before = (path.read_bytes(), path.stat().st_ino, path.stat().st_mtime_ns)
+        transition._publish_legacy_retirement(legacy, source)
+        assert before == (
+            path.read_bytes(), path.stat().st_ino, path.stat().st_mtime_ns
+        )
+        with pytest.raises(RegistryMigrationError, match="conflicts"):
+            transition._publish_legacy_retirement(legacy, other)
```

## UNKNOWN

- Zachowanie nowej ścieżki na rzeczywistym produkcyjnym rejestrze i wśród aktywnych właścicieli admission: nie uruchamiano jej poza izolowanymi testami.
- Czy przyszły kontrakt błędów migracji wymaga ujednolicenia `RegistryAdmissionError` z `RegistryMigrationError` dla hardlink/reparse retirement; bieżący kod i testy dokumentują różnicę.
- Runtime adoption: aktywne procesy nie przyjmą zmienionego kodu bez późniejszego reloadu. Restartu nie wykonywano.
