# P17-F3-I6-I8-I3-I1 — durable registry routing

## FILES_CHANGED

- `contextor/core/registry_migration_routing.py` — prywatny odczyt i jednorazowa publikacja rekordu routingu.
- `tests/test_registry_migration_routing.py` — 24 izolowane testy Windows.

## TESTS

- Nowy moduł: **24 passed**.
- Migracja i inventory: **66 passed**.
- Wskazany zestaw regresyjny: **197 passed** (Windows, CPython z lokalnego `.venv`).

## EVIDENCE

- **CONTRACT_PROVED:** Rekord zawiera dokładnie `schema_version` i względną nazwę generacji utworzoną z UUID. Po publikacji `_read_published_registry_root` odczytuje ten sam cel; brak rekordu zwraca `None`, a błędny JSON, schemat, nazwa generacji, brak celu, niepoprawne ACL, plik niejednoznaczny lub hardlink zgłaszają `RegistryMigrationError`. Testy obejmują te odmowy.
- **CONTRACT_PROVED:** `_publish_registry_root` sprawdza brak istniejącego routingu i waliduje prywatne katalogi przed zapisem. Publikacja używa `os.rename`, który na Windows odmawia zastąpienia istniejącego celu. Test kolizji wprowadza konkurencyjny rekord tuż przed rzeczywistym `os.rename`; istniejący rekord pozostaje bez zmian. Nie jest to test równoczesnej migracji dwóch procesów.
- **CONTRACT_PROVED:** Błąd `fsync` albo `rename` nie publikuje routingu; plik tymczasowy jest usuwany, utworzona generacja pozostaje. Nieopublikowana generacja nie jest adoptowana przez odczyt. Testy wykonano na izolowanych katalogach z rzeczywistym Windows API.
- **DIRECT_EVIDENCE MCP:** `get_module_context` wykazał dwie zależności: `registry_migration_inventory` i `windows_private_directory`. Pięć funkcji `_new_registry_generation_name` (29–33), `_generation_name_is_valid` (36–52), `_validate_generation_root` (55–76), `_read_published_registry_root` (79–146), `_publish_registry_root` (149–244) zostało odczytanych z `workspace_sync=verified`, revision 1642, przy zerowej liczbie błędów składni. Początkowe wywołanie napotkało błąd transportu, a jedno przejściowo `workspace_sync=unverified`; późniejszy odczyt obu symboli był zweryfikowany.

## LIMITATIONS / UNKNOWN

- Moduł nie jest jeszcze zintegrowany z providerem registry root i nie nabywa admission. Caller musi osobno utrzymać EXCLUSIVE i zweryfikować skopiowany payload. Nie wykonywano produkcyjnego cutover, nie czytano aktywnego registry i nie tworzono katalogów w rzeczywistym profilu.
- `fsync` pliku i `rename` nie dowodzą trwałości całej migracji przy utracie zasilania. Nie wykonano testu równoległych migratorów ani adopcji modułu przez aktywny backend.
- Odczyt weryfikuje typ pliku, brak reparse point i liczbę linków oraz prywatność katalogu; nie ma osobnej kontroli DACL samego rekordu. Ocena bezpieczeństwa historycznie istniejącego pliku o niestandardowej DACL pozostaje poza dowodem tych testów.

## FULL_DIFFS

```diff
diff --git a/contextor/core/registry_migration_routing.py b/contextor/core/registry_migration_routing.py
new file mode 100644
index 0000000..b95dbe6
--- /dev/null
+++ b/contextor/core/registry_migration_routing.py
@@ -0,0 +1,245 @@
+
+"""Persistent routing for a completed Windows registry migration."""
+
+from __future__ import annotations
+
+import json
+import os
+import stat
+import tempfile
+import uuid
+from pathlib import Path
+
+from contextor.core.registry_migration_inventory import (
+    RegistryMigrationError,
+    _assert_plain_directory_path,
+    _read_stable_file,
+)
+from contextor.core.windows_private_directory import (
+    PrivateDirectoryError,
+    validate_private_directory,
+)
+
+
+ROUTING_FILE_NAME = "registry-routing.json"
+ROUTING_SCHEMA_VERSION = 1
+REGISTRY_GENERATION_PREFIX = "registry-data-"
+
+
+def _new_registry_generation_name() -> str:
+    return (
+        REGISTRY_GENERATION_PREFIX
+        + uuid.uuid4().hex
+    )
+
+
+def _generation_name_is_valid(name: object) -> bool:
+    if not isinstance(name, str):
+        return False
+
+    if not name.startswith(
+        REGISTRY_GENERATION_PREFIX
+    ):
+        return False
+
+    identifier = name[
+        len(REGISTRY_GENERATION_PREFIX):
+    ]
+
+    try:
+        return uuid.UUID(hex=identifier).hex == identifier
+    except ValueError:
+        return False
+
+
+def _validate_generation_root(
+    directory: Path,
+    generation: str,
+) -> Path:
+    if not _generation_name_is_valid(generation):
+        raise RegistryMigrationError(
+            "Invalid registry generation name"
+        )
+
+    state = directory / generation
+
+    _assert_plain_directory_path(state)
+
+    validate_private_directory(state)
+
+    root = state / "repositories"
+
+    _assert_plain_directory_path(root)
+
+    validate_private_directory(root)
+
+    return root
+
+
+def _read_published_registry_root(
+    directory: Path,
+) -> Path | None:
+    """Read published routing without repairing invalid state."""
+    if os.name != "nt":
+        raise RegistryMigrationError(
+            "Registry migration routing requires Windows"
+        )
+
+    try:
+        directory = _assert_plain_directory_path(
+            directory
+        )
+
+        validate_private_directory(directory)
+
+        path = directory / ROUTING_FILE_NAME
+
+        try:
+            metadata = path.lstat()
+        except FileNotFoundError:
+            return None
+
+        if (
+            not stat.S_ISREG(metadata.st_mode)
+            or metadata.st_file_attributes
+            & stat.FILE_ATTRIBUTE_REPARSE_POINT
+            or metadata.st_nlink != 1
+        ):
+            raise RegistryMigrationError(
+                "Invalid registry routing file"
+            )
+
+        payload = json.loads(
+            _read_stable_file(path)
+        )
+
+        if (
+            not isinstance(payload, dict)
+            or set(payload) != {
+                "schema_version",
+                "generation",
+            }
+            or type(payload["schema_version"]) is not int
+            or payload["schema_version"]
+            != ROUTING_SCHEMA_VERSION
+        ):
+            raise RegistryMigrationError(
+                "Invalid registry routing record"
+            )
+
+        return _validate_generation_root(
+            directory,
+            payload["generation"],
+        )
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
+            "Cannot read registry routing"
+        ) from exc
+
+
+def _publish_registry_root(
+    directory: Path,
+    generation: str,
+) -> Path:
+    """Publish routing once, without replacing existing routing.
+
+    The caller must hold exclusive migration admission and
+    must have completed verified registry copying.
+
+    This operation does not authorize or verify the payload.
+    """
+    if os.name != "nt":
+        raise RegistryMigrationError(
+            "Registry migration routing requires Windows"
+        )
+
+    temporary: Path | None = None
+
+    try:
+        directory = _assert_plain_directory_path(
+            directory
+        )
+
+        validate_private_directory(directory)
+
+        if (
+            _read_published_registry_root(directory)
+            is not None
+        ):
+            raise RegistryMigrationError(
+                "Registry routing is already published"
+            )
+
+        destination = _validate_generation_root(
+            directory,
+            generation,
+        )
+
+        payload = json.dumps(
+            {
+                "schema_version": ROUTING_SCHEMA_VERSION,
+                "generation": generation,
+            },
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
+        # On Windows, os.rename refuses an existing target.
+        # Source and target belong to the same directory.
+        os.rename(
+            temporary,
+            directory / ROUTING_FILE_NAME,
+        )
+
+        temporary = None
+
+        return destination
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
+            "Cannot publish registry routing"
+        ) from exc
+
+    finally:
+        if temporary is not None:
+            try:
+                temporary.unlink(missing_ok=True)
+            except OSError:
+                pass
+
diff --git a/tests/test_registry_migration_routing.py b/tests/test_registry_migration_routing.py
new file mode 100644
index 0000000..0235bbb
--- /dev/null
+++ b/tests/test_registry_migration_routing.py
@@ -0,0 +1,484 @@
+
+import json
+import os
+
+import pytest
+
+from contextor.core import (
+    registry_migration_routing as routing,
+)
+from contextor.core import (
+    windows_private_directory as private,
+)
+from contextor.core.private_registry_provisioning import (
+    provision_private_registry_root,
+)
+from contextor.core.registry_migration_inventory import (
+    RegistryMigrationError,
+)
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Requires Windows registry routing",
+)
+
+
+@pytest.fixture
+def directory(tmp_path):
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
+    return private.create_private_directory(
+        parent,
+        "admission",
+    )
+
+
+def _generation(directory):
+    name = routing._new_registry_generation_name()
+
+    root = provision_private_registry_root(
+        directory / name
+    )
+
+    return name, root
+
+
+def _record(directory):
+    return directory / routing.ROUTING_FILE_NAME
+
+
+def _write_record(directory, payload):
+    _record(directory).write_text(
+        json.dumps(payload),
+        encoding="utf-8",
+    )
+
+
+def test_missing_record_returns_none(directory):
+    assert (
+        routing._read_published_registry_root(directory)
+        is None
+    )
+
+    assert list(directory.iterdir()) == []
+
+
+def test_generation_names_are_unique():
+    first = routing._new_registry_generation_name()
+    second = routing._new_registry_generation_name()
+
+    assert first != second
+
+    assert routing._generation_name_is_valid(first)
+    assert routing._generation_name_is_valid(second)
+
+
+def test_publish_and_read(directory):
+    generation, destination = _generation(
+        directory
+    )
+
+    assert (
+        routing._publish_registry_root(
+            directory,
+            generation,
+        )
+        == destination
+    )
+
+    assert (
+        routing._read_published_registry_root(directory)
+        == destination
+    )
+
+    assert json.loads(
+        _record(directory).read_bytes()
+    ) == {
+        "schema_version": routing.ROUTING_SCHEMA_VERSION,
+        "generation": generation,
+    }
+
+
+def test_published_record_is_not_overwritten(directory):
+    first, first_root = _generation(directory)
+    second, second_root = _generation(directory)
+
+    routing._publish_registry_root(
+        directory,
+        first,
+    )
+
+    before = _record(directory).read_bytes()
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="already published",
+    ):
+        routing._publish_registry_root(
+            directory,
+            second,
+        )
+
+    assert _record(directory).read_bytes() == before
+
+    assert (
+        routing._read_published_registry_root(directory)
+        == first_root
+    )
+
+    assert second_root.is_dir()
+
+
+def test_malformed_record_is_not_missing(directory):
+    path = _record(directory)
+    path.write_bytes(b"invalid JSON")
+
+    with pytest.raises(RegistryMigrationError):
+        routing._read_published_registry_root(directory)
+
+    assert path.read_bytes() == b"invalid JSON"
+
+
+@pytest.mark.parametrize(
+    "schema",
+    [
+        None,
+        True,
+        "1",
+        routing.ROUTING_SCHEMA_VERSION + 1,
+    ],
+)
+def test_invalid_schema_is_rejected(directory, schema):
+    generation, _ = _generation(directory)
+
+    _write_record(
+        directory,
+        {
+            "schema_version": schema,
+            "generation": generation,
+        },
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="Invalid registry routing record",
+    ):
+        routing._read_published_registry_root(directory)
+
+
+@pytest.mark.parametrize(
+    "generation",
+    [
+        "",
+        "..",
+        "../outside",
+        "registry-data-invalid",
+        None,
+    ],
+)
+def test_invalid_generation_is_rejected(
+    directory,
+    generation,
+):
+    _write_record(
+        directory,
+        {
+            "schema_version": routing.ROUTING_SCHEMA_VERSION,
+            "generation": generation,
+        },
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="Invalid registry generation name",
+    ):
+        routing._read_published_registry_root(directory)
+
+
+def test_absolute_generation_is_rejected(
+    directory,
+    tmp_path,
+):
+    _write_record(
+        directory,
+        {
+            "schema_version": routing.ROUTING_SCHEMA_VERSION,
+            "generation": str(tmp_path.resolve()),
+        },
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="Invalid registry generation name",
+    ):
+        routing._read_published_registry_root(directory)
+
+
+def test_missing_destination_is_rejected(directory):
+    _write_record(
+        directory,
+        {
+            "schema_version": routing.ROUTING_SCHEMA_VERSION,
+            "generation": routing._new_registry_generation_name(),
+        },
+    )
+
+    with pytest.raises(RegistryMigrationError):
+        routing._read_published_registry_root(directory)
+
+    assert _record(directory).is_file()
+
+
+def test_extra_record_field_is_rejected(directory):
+    generation, _ = _generation(directory)
+
+    _write_record(
+        directory,
+        {
+            "schema_version": routing.ROUTING_SCHEMA_VERSION,
+            "generation": generation,
+            "unexpected": True,
+        },
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="Invalid registry routing record",
+    ):
+        routing._read_published_registry_root(directory)
+
+
+def test_directory_at_record_path_is_rejected(directory):
+    path = _record(directory)
+    path.mkdir()
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="Invalid registry routing file",
+    ):
+        routing._read_published_registry_root(directory)
+
+    assert path.is_dir()
+
+
+def test_hardlinked_record_is_rejected(directory):
+    generation, _ = _generation(directory)
+
+    routing._publish_registry_root(
+        directory,
+        generation,
+    )
+
+    alias = directory / "routing-alias"
+
+    os.link(
+        _record(directory),
+        alias,
+    )
+
+    with pytest.raises(
+        RegistryMigrationError,
+        match="Invalid registry routing file",
+    ):
+        routing._read_published_registry_root(directory)
+
+
+def test_untrusted_destination_is_rejected(directory):
+    import win32security
+
+    generation, destination = _generation(
+        directory
+    )
+
+    sid = private._current_token_user_sid()
+
+    descriptor = (
+        win32security
+        .ConvertStringSecurityDescriptorToSecurityDescriptor(
+            (
+                private._private_directory_sddl(sid)
+                + "(A;;FR;;;WD)"
+            ),
+            win32security.SDDL_REVISION_1,
+        )
+    )
+
+    win32security.SetNamedSecurityInfo(
+        str(destination),
+        win32security.SE_FILE_OBJECT,
+        win32security.DACL_SECURITY_INFORMATION
+        | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
+        None,
+        None,
+        descriptor.GetSecurityDescriptorDacl(),
+        None,
+    )
+
+    with pytest.raises(RegistryMigrationError):
+        routing._publish_registry_root(
+            directory,
+            generation,
+        )
+
+    assert not _record(directory).exists()
+
+
+def test_fsync_failure_prevents_publication(
+    directory,
+    monkeypatch,
+):
+    generation, destination = _generation(
+        directory
+    )
+
+    error = OSError("Simulated fsync failure")
+
+    def fail(descriptor):
+        raise error
+
+    monkeypatch.setattr(
+        routing.os,
+        "fsync",
+        fail,
+    )
+
+    with pytest.raises(
+        RegistryMigrationError
+    ) as exc_info:
+        routing._publish_registry_root(
+            directory,
+            generation,
+        )
+
+    assert exc_info.value.__cause__ is error
+
+    assert not _record(directory).exists()
+
+    assert destination.is_dir()
+
+    assert list(directory.iterdir()) == [
+        destination.parent
+    ]
+
+
+def test_rename_failure_prevents_publication(
+    directory,
+    monkeypatch,
+):
+    generation, destination = _generation(
+        directory
+    )
+
+    error = OSError("Simulated rename failure")
+
+    def fail(source, target):
+        raise error
+
+    monkeypatch.setattr(
+        routing.os,
+        "rename",
+        fail,
+    )
+
+    with pytest.raises(
+        RegistryMigrationError
+    ) as exc_info:
+        routing._publish_registry_root(
+            directory,
+            generation,
+        )
+
+    assert exc_info.value.__cause__ is error
+
+    assert not _record(directory).exists()
+
+    assert destination.is_dir()
+
+    assert list(directory.iterdir()) == [
+        destination.parent
+    ]
+
+
+def test_publication_does_not_replace_racing_record(
+    directory,
+    monkeypatch,
+):
+    generation, _ = _generation(directory)
+
+    other, other_root = _generation(directory)
+
+    original = routing.os.rename
+
+    competing_record = json.dumps(
+        {
+            "schema_version": routing.ROUTING_SCHEMA_VERSION,
+            "generation": other,
+        }
+    ).encode("utf-8")
+
+    def competing_rename(source, target):
+        with target.open("xb") as stream:
+            stream.write(competing_record)
+
+        original(source, target)
+
+    monkeypatch.setattr(
+        routing.os,
+        "rename",
+        competing_rename,
+    )
+
+    with pytest.raises(RegistryMigrationError):
+        routing._publish_registry_root(
+            directory,
+            generation,
+        )
+
+    assert (
+        _record(directory).read_bytes()
+        == competing_record
+    )
+
+    assert (
+        routing._read_published_registry_root(directory)
+        == other_root
+    )
+
+
+def test_unpublished_generation_is_not_adopted(directory):
+    _, destination = _generation(directory)
+
+    assert destination.is_dir()
+
+    assert (
+        routing._read_published_registry_root(directory)
+        is None
+    )
+
```

## VERDICT

**PASS** — zakres prywatnego rekordu routingu wykonany, a wszystkie wskazane testy i celowana kontrola MCP przeszły.
