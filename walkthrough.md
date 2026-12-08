# MCP-15-I4A — storage migration lock coordination

## IMPLEMENTATION

`windows_private_directory.py`: nazwę wspólnego checkera zmieniono z `_assert_directory_acl` na `_assert_filesystem_object_acl`; dwa wrappery wskazują nową nazwę. Warunki ownera, DACL, ACE i maski pozostały bez zmian. Checker obejmuje też plain file lock, dlatego docstring mówi o obiekcie filesystem.

`registry_admission.py`: wydzielono `_registry_admission_at(directory, mode, validator=None)`. Zachowuje pre/post walidację, `acquire_file_lock`, mapowanie konfliktu na `RegistryAdmissionUnavailableError`, mapowanie `OSError` i zwolnienie blokady przez `ExitStack`. Dotychczasowy `_registry_admission` najpierw wyznacza stary katalog i deleguje; publiczne `registry_runtime_admission` i `registry_migration_admission` pozostają bez zmian.

Nowy `registry_storage_transition.py` lokalizuje i sprawdza istniejący legacy coordination directory oraz **istniejący** plain lock, tworzy/waliduje oddzielny prywatny katalog destination, odrzuca overlap, po czym trzyma exclusive lock w obu lokalizacjach do końca kontekstu. Nie kopiuje payloadu, nie publikuje routingu i nie jest podłączony do `migrate_registry_offline` ani runtime. Testy używają wyłącznie izolowanych katalogów.

## LEGACY_COORDINATION_BOUNDARY

Stary katalog nadal wymaga plain path i ścisłego `_assert_trusted_parent_acl`. Stary lock musi istnieć przed przejściem; `_validate_lock_file` odrzuca hardlink i reparse point, a `_assert_filesystem_object_acl` odrzuca ownera lub efektywny ACE dający niezaufanemu trustee prawo mutacji. Dodatkowy ACE read/execute na legacy directory i lock jest dopuszczalny w **koordynacji przejścia** i pozostaje niezmieniony. To nie uwierzytelnia danych starego rejestru. Dotychczasowy runtime nadal idzie przez `provision_registry_admission_directory` i `validate_private_directory`, więc odrzuca dodatkowy ACE nawet read-only. Test potwierdził opakowanie tej odmowy w `RegistryAdmissionError` z `PrivateDirectoryError` jako przyczyną.

## DUAL_LOCK_VERIFICATION

Zajęty shared legacy lock powoduje odmowę **przed** provisioningiem destination. Zajęty shared destination lock powoduje odmowę i zwolnienie legacy lock. W aktywnym transition niezależne shared acquisition obu ścieżek odmawia. Wyjątek w body zachowuje tożsamość wyjątku i po wyjściu oba locki są dostępne. Nakładające się katalogi są odrzucane i legacy lock jest zwalniany. Istniejąca zawartość legacy lock pozostaje po zwolnieniu blokady. Nie odczytywano bajtu blokowanego przez Windows w trakcie exclusive lock; pierwsza próba testowa wykazała `PermissionError` przy takim odczycie, więc test sprawdza zachowanie danych po wyjściu z kontekstu.

## CROSS_PROCESS_VERIFICATION

W teście opartym o `multiprocessing.get_context('spawn')` niezależny worker trzymał shared lock starej ścieżki i sygnalizował gotowość przez Pipe. Proces testowy otrzymał `RegistryAdmissionUnavailableError` przy próbie exclusive transition; destination nie powstał. Po sygnale zwolnienia worker zakończył się z exitcode 0. To jest rzeczywisty konflikt między procesami, nie tylko dwa deskryptory w jednym procesie.

## EXISTING_POLICY_PRESERVATION

Nie zmieniono `_validate_lock_file`, `acquire_file_lock`, `provision_registry_admission_directory`, publicznych funkcji admission ani polityki ACL. Testy starego admission, process admission i migracji przeszły. Nowa funkcja nie jest używana przez runtime ani offline migration. W testach modyfikowane DACL należą wyłącznie do izolowanych katalogów `tmp_path`; źródłowy rejestr i produkcyjny storage pozostały nietknięte.

## TEST_RESULTS

```text
.venv\Scripts\python.exe -B -m pytest -q tests/test_registry_storage_transition.py --tb=short
14 passed in 1.83s

.venv\Scripts\python.exe -B -m pytest -q tests/test_registry_admission.py tests/test_registry_process_admission.py tests/test_registry_migration.py tests/test_registry_storage_transition.py tests/test_windows_private_directory_owner_policy.py --tb=short
103 passed in 5.91s
```

Pierwszy przebieg nowego pliku miał dwa błędne oczekiwania testowe (odczyt blokowanego bajtu i nieuwzględnienie istniejącego opakowania wyjątku runtime); poprawiono wyłącznie asercje testu, bez zmiany polityki produkcyjnej. Bez FULL, produkcyjnego provisioningu, migracji i restartów.

## EXACT_DIFFS

FILES_CHANGED / pełny bieżący diff względem HEAD dla każdego zmienionego source/test; I3 nadal pozostaje niezatwierdzone w workspace, dlatego jego trzy pliki również są pokazane:

- `contextor/core/registry_admission.py` — I4A.
- `contextor/core/windows_private_directory.py` — I4A na tle niezatwierdzonego I3.
- `contextor/core/registry_storage_transition.py` — nowy I4A.
- `tests/test_registry_storage_transition.py` — nowy I4A.
- `contextor/core/windows_private_storage.py` — niezatwierdzone I3, zależność I4A.
- `tests/test_windows_private_directory_owner_policy.py` — niezatwierdzone I3.
- `tests/test_windows_private_storage.py` — niezatwierdzone I3.
- `walkthrough.md` — bieżący raport, wyłączony z liczenia source/test/docs przez `AGENTS.md` 10.

### FULL_DIFF: contextor/core/registry_admission.py

```diff
diff --git a/contextor/core/registry_admission.py b/contextor/core/registry_admission.py
index 2e66617..4b8f63a 100644
--- a/contextor/core/registry_admission.py
+++ b/contextor/core/registry_admission.py
@@ -6,7 +6,7 @@ from __future__ import annotations
 import stat
 from contextlib import contextmanager
 from pathlib import Path
-from typing import Iterator
+from typing import Callable, Iterator
 
 from contextor.core.registry_admission_directory import (
     provision_registry_admission_directory,
@@ -49,17 +49,22 @@ def _validate_lock_file(path: Path) -> None:
 
 
 @contextmanager
-def _registry_admission(
+def _registry_admission_at(
+    directory: Path,
     mode: LockMode,
+    *,
+    validator: Callable[[Path], None] | None = None,
 ) -> Iterator[None]:
-    try:
-        directory = (
-            provision_registry_admission_directory()
-        )
+    """Hold admission at a caller-validated location."""
+    validate = (
+        _validate_lock_file
+        if validator is None
+        else validator
+    )
 
+    try:
         path = directory / ADMISSION_LOCK_NAME
-
-        _validate_lock_file(path)
+        validate(path)
 
     except RegistryAdmissionError:
         raise
@@ -86,8 +91,26 @@ def _registry_admission(
                 "Cannot acquire registry admission"
             ) from exc
 
-        _validate_lock_file(path)
+        validate(path)
+
+        yield
+
+
+@contextmanager
+def _registry_admission(
+    mode: LockMode,
+) -> Iterator[None]:
+    try:
+        directory = provision_registry_admission_directory()
+
+    except RegistryAdmissionError:
+        raise
+    except OSError as exc:
+        raise RegistryAdmissionError(
+            "Cannot establish registry admission location"
+        ) from exc
 
+    with _registry_admission_at(directory, mode):
         yield
```

### FULL_DIFF: contextor/core/windows_private_directory.py

```diff
diff --git a/contextor/core/windows_private_directory.py b/contextor/core/windows_private_directory.py
index ff87ca9..d130532 100644
--- a/contextor/core/windows_private_directory.py
+++ b/contextor/core/windows_private_directory.py
@@ -120,20 +120,18 @@ def _current_token_user_sid() -> str:
         kernel.CloseHandle(token)
 
 
-def _assert_trusted_parent_acl(
+def _assert_filesystem_object_acl(
     parent: Path,
     *,
     allow_system_owner: bool = False,
+    existing_ancestor: bool = False,
 ) -> None:
-    """Reject parent DACLs allowing unauthorized mutation.
-
-    The parent must be owned by the current user.
-    SYSTEM ownership is accepted only when explicitly
-    enabled by the caller.
+    """Check one filesystem object against the selected ACL policy.
 
-    This validates the parent object only. It does not
-    establish protection of its complete ancestor chain
-    or provide atomic protection against path replacement.
+    Immediate parents require the current user as owner, or
+    SYSTEM when explicitly allowed. Existing ancestors use
+    the separate owner and access policy. This checks only
+    one object and gives no atomic path-replacement guarantee.
     """
     import win32api
     import win32security
@@ -187,7 +185,24 @@ def _assert_trusted_parent_acl(
 
     owner_sid = security.ConvertSidToStringSid(owner)
 
-    if owner_sid != current_sid:
+    if existing_ancestor:
+        if owner_sid not in trusted:
+            installer_sid, _, _ = security.LookupAccountName(
+                None,
+                r"NT SERVICE\TrustedInstaller",
+            )
+            installer_sid = security.ConvertSidToStringSid(
+                installer_sid
+            )
+
+            if owner_sid != installer_sid:
+                raise PrivateDirectoryError(
+                    "Ancestor owner is not trusted"
+                )
+
+            trusted.add(installer_sid)
+
+    elif owner_sid != current_sid:
         if not allow_system_owner:
             raise PrivateDirectoryError(
                 "Parent owner is not the current user"
@@ -212,6 +227,14 @@ def _assert_trusted_parent_acl(
         | 0x20000000  # GENERIC_EXECUTE
     )
 
+    if existing_ancestor:
+        import ntsecuritycon
+
+        harmless |= (
+            ntsecuritycon.FILE_ADD_FILE
+            | ntsecuritycon.FILE_ADD_SUBDIRECTORY
+        )
+
     for index in range(dacl.GetAceCount()):
         ace = dacl.GetAce(index)
         ace_type, ace_flags = ace[0]
@@ -237,6 +260,28 @@ def _assert_trusted_parent_acl(
             )
 
 
+def _assert_trusted_parent_acl(
+    parent: Path,
+    *,
+    allow_system_owner: bool = False,
+) -> None:
+    """Reject unauthorized mutation of the immediate parent."""
+    _assert_filesystem_object_acl(
+        parent,
+        allow_system_owner=allow_system_owner,
+    )
+
+
+def _assert_existing_ancestor_acl(
+    ancestor: Path,
+) -> None:
+    """Reject unauthorized mutation of an existing path component."""
+    _assert_filesystem_object_acl(
+        ancestor,
+        existing_ancestor=True,
+    )
+
+
 def _private_directory_sddl(user_sid: str) -> str:
     """Return the canonical private-directory security policy."""
     return (
```

### FULL_DIFF: contextor/core/registry_storage_transition.py

```diff
diff --git a/contextor/core/registry_storage_transition.py b/contextor/core/registry_storage_transition.py
new file mode 100644
index 0000000..a374a73
--- /dev/null
+++ b/contextor/core/registry_storage_transition.py
@@ -0,0 +1,118 @@
+"""Exclusive coordination of a registry storage transition."""
+
+from __future__ import annotations
+
+import os
+from contextlib import contextmanager
+from pathlib import Path
+from typing import Iterator
+
+from contextor.core.registry_admission import (
+    RegistryAdmissionError,
+    _registry_admission_at,
+    _validate_lock_file,
+)
+from contextor.core.registry_admission_directory import (
+    ADMISSION_DIRECTORY_NAME,
+)
+from contextor.core.registry_migration_copy import (
+    _assert_disjoint_roots,
+)
+from contextor.core.registry_migration_inventory import (
+    _assert_plain_directory_path,
+)
+from contextor.core.shared_exclusive_lock import (
+    LockMode,
+)
+from contextor.core.windows_private_directory import (
+    _assert_filesystem_object_acl,
+    _assert_trusted_parent_acl,
+    ensure_private_directory,
+)
+from contextor.core.windows_private_storage import (
+    _assert_storage_ancestor_chain,
+    provision_private_storage,
+)
+from contextor.core.windows_user_profile import (
+    current_windows_user_profile,
+)
+
+
+REGISTRY_STORAGE_DIRECTORY_NAME = "registry"
+
+
+def _legacy_coordination_directory() -> Path:
+    """Locate existing legacy coordination without adopting storage."""
+    profile = _assert_storage_ancestor_chain(
+        current_windows_user_profile()
+    )
+
+    directory = _assert_plain_directory_path(
+        profile / ADMISSION_DIRECTORY_NAME
+    )
+
+    _assert_trusted_parent_acl(directory)
+
+    return directory
+
+
+def _validate_legacy_coordination_lock(path: Path) -> None:
+    """Require an existing plain lock protected against mutation."""
+    try:
+        path.lstat()
+    except FileNotFoundError as exc:
+        raise RegistryAdmissionError(
+            "Legacy coordination lock is missing"
+        ) from exc
+
+    _validate_lock_file(path)
+
+    _assert_filesystem_object_acl(path)
+
+
+def provision_registry_storage_directory() -> Path:
+    """Provision the new private registry coordination directory."""
+    return ensure_private_directory(
+        provision_private_storage(),
+        REGISTRY_STORAGE_DIRECTORY_NAME,
+    )
+
+
+@contextmanager
+def registry_storage_transition_admission(
+) -> Iterator[tuple[Path, Path]]:
+    """Hold both exclusive locks during a storage transition.
+
+    Legacy coordination is not an authentication of legacy data.
+    This context does not migrate or publish registry routing.
+    """
+    if os.name != "nt":
+        raise RegistryAdmissionError(
+            "Registry storage transition requires Windows"
+        )
+
+    legacy = _legacy_coordination_directory()
+
+    with _registry_admission_at(
+        legacy,
+        LockMode.EXCLUSIVE,
+        validator=_validate_legacy_coordination_lock,
+    ):
+        destination = provision_registry_storage_directory()
+
+        _assert_disjoint_roots(
+            legacy,
+            destination,
+        )
+
+        with _registry_admission_at(
+            destination,
+            LockMode.EXCLUSIVE,
+        ):
+            yield legacy, destination
+
+
+__all__ = [
+    "provision_registry_storage_directory",
+    "registry_storage_transition_admission",
+]
```

### FULL_DIFF: tests/test_registry_storage_transition.py

```diff
diff --git a/tests/test_registry_storage_transition.py b/tests/test_registry_storage_transition.py
new file mode 100644
index 0000000..87e1cde
--- /dev/null
+++ b/tests/test_registry_storage_transition.py
@@ -0,0 +1,329 @@
+"""Exclusive coordination without migrating registry payloads."""
+
+import multiprocessing
+import os
+
+import pytest
+
+from contextor.core import registry_admission as admission
+from contextor.core import registry_admission_directory
+from contextor.core import registry_storage_transition as transition
+from contextor.core import windows_private_storage as storage
+from contextor.core.shared_exclusive_lock import (
+    LockMode,
+    LockUnavailableError,
+    acquire_file_lock,
+)
+from contextor.core.windows_private_directory import (
+    PrivateDirectoryError,
+    _current_token_user_sid,
+    _private_directory_sddl,
+    ensure_private_directory,
+    validate_private_directory,
+)
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Requires native Windows ACL and file locks",
+)
+
+
+def _signature(path):
+    import win32security as security
+
+    descriptor = security.GetFileSecurity(
+        str(path),
+        security.OWNER_SECURITY_INFORMATION
+        | security.DACL_SECURITY_INFORMATION,
+    )
+    control, _ = descriptor.GetSecurityDescriptorControl()
+    acl = descriptor.GetSecurityDescriptorDacl()
+    return (
+        security.ConvertSidToStringSid(
+            descriptor.GetSecurityDescriptorOwner()
+        ),
+        control,
+        tuple(
+            (
+                acl.GetAce(i)[0],
+                acl.GetAce(i)[1],
+                security.ConvertSidToStringSid(acl.GetAce(i)[2]),
+            )
+            for i in range(acl.GetAceCount())
+        ),
+    )
+
+
+def _add_ace(path, mask):
+    import win32security as security
+
+    descriptor = security.GetFileSecurity(
+        str(path),
+        security.OWNER_SECURITY_INFORMATION
+        | security.DACL_SECURITY_INFORMATION,
+    )
+    acl = descriptor.GetSecurityDescriptorDacl()
+    acl.AddAccessAllowedAce(
+        security.ACL_REVISION,
+        mask,
+        security.CreateWellKnownSid(security.WinWorldSid),
+    )
+    descriptor.SetSecurityDescriptorDacl(True, acl, False)
+    security.SetFileSecurity(
+        str(path), security.DACL_SECURITY_INFORMATION, descriptor
+    )
+
+
+@pytest.fixture
+def locations(tmp_path, monkeypatch):
+    import win32security as security
+
+    descriptor = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+        _private_directory_sddl(_current_token_user_sid()),
+        security.SDDL_REVISION_1,
+    )
+    security.SetFileSecurity(
+        str(tmp_path), security.DACL_SECURITY_INFORMATION, descriptor
+    )
+    legacy = ensure_private_directory(
+        tmp_path, registry_admission_directory.ADMISSION_DIRECTORY_NAME
+    )
+    lock = legacy / admission.ADMISSION_LOCK_NAME
+    lock.write_bytes(b"existing legacy lock")
+    private_root = ensure_private_directory(tmp_path, "isolated-private")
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
+
+    return legacy, lock, private_root
+
+
+def test_existing_legacy_lock_and_destination_are_coordinated(locations):
+    legacy, lock, private_root = locations
+    with transition.registry_storage_transition_admission() as pair:
+        assert pair == (
+            legacy,
+            private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME,
+        )
+        assert validate_private_directory(pair[1]) == pair[1]
+    assert lock.read_bytes() == b"existing legacy lock"
+
+
+def test_read_only_extra_aces_preserved_on_legacy_directory_and_lock(
+    locations,
+):
+    import ntsecuritycon
+
+    legacy, lock, _ = locations
+    read_execute = (
+        ntsecuritycon.FILE_GENERIC_READ
+        | ntsecuritycon.FILE_GENERIC_EXECUTE
+    )
+    _add_ace(legacy, read_execute)
+    _add_ace(lock, read_execute)
+    before = (_signature(legacy), _signature(lock))
+
+    with transition.registry_storage_transition_admission():
+        pass
+
+    assert (_signature(legacy), _signature(lock)) == before
+
+
+@pytest.mark.parametrize("object_name", ("directory", "lock"))
+def test_legacy_mutation_ace_is_rejected(locations, object_name):
+    import ntsecuritycon
+
+    legacy, lock, private_root = locations
+    target = legacy if object_name == "directory" else lock
+    _add_ace(target, ntsecuritycon.WRITE_DAC)
+    before = _signature(target)
+
+    with pytest.raises((PrivateDirectoryError, admission.RegistryAdmissionError)):
+        with transition.registry_storage_transition_admission():
+            pytest.fail("Mutation right was accepted")
+
+    assert _signature(target) == before
+    assert not (
+        private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME
+    ).exists()
+
+
+def test_missing_legacy_lock_is_not_created(locations):
+    legacy, lock, private_root = locations
+    lock.unlink()
+    with pytest.raises(admission.RegistryAdmissionError, match="missing"):
+        with transition.registry_storage_transition_admission():
+            pytest.fail("Missing lock was accepted")
+    assert not lock.exists()
+    assert not (
+        private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME
+    ).exists()
+
+
+def test_hardlinked_legacy_lock_is_rejected(locations):
+    legacy, lock, _ = locations
+    original = legacy / "original"
+    lock.unlink()
+    original.write_bytes(b"original")
+    os.link(original, lock)
+    with pytest.raises(admission.RegistryAdmissionError, match="plain file"):
+        with transition.registry_storage_transition_admission():
+            pytest.fail("Hardlink was accepted")
+    assert original.read_bytes() == b"original"
+
+
+def test_reparse_legacy_lock_is_rejected(locations):
+    legacy, lock, _ = locations
+    original = legacy / "original"
+    lock.unlink()
+    original.write_bytes(b"original")
+    try:
+        lock.symlink_to(original)
+    except OSError as exc:
+        pytest.skip(f"Cannot create a test reparse point: {exc}")
+    with pytest.raises(admission.RegistryAdmissionError, match="plain file"):
+        with transition.registry_storage_transition_admission():
+            pytest.fail("Reparse lock was accepted")
+
+
+def test_shared_legacy_lock_blocks_before_destination_provisioning(
+    locations,
+):
+    legacy, lock, private_root = locations
+    with acquire_file_lock(lock, LockMode.SHARED):
+        with pytest.raises(admission.RegistryAdmissionUnavailableError):
+            with transition.registry_storage_transition_admission():
+                pytest.fail("Exclusive transition was admitted")
+    assert not (
+        private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME
+    ).exists()
+
+
+def test_shared_destination_lock_releases_legacy_on_conflict(locations):
+    legacy, lock, _ = locations
+    destination = transition.provision_registry_storage_directory()
+    destination_lock = destination / admission.ADMISSION_LOCK_NAME
+    with acquire_file_lock(destination_lock, LockMode.SHARED):
+        with pytest.raises(admission.RegistryAdmissionUnavailableError):
+            with transition.registry_storage_transition_admission():
+                pytest.fail("Destination conflict was ignored")
+        with acquire_file_lock(lock, LockMode.SHARED):
+            pass
+
+
+def test_both_locks_exclude_independent_shared_acquisition(locations):
+    legacy, lock, _ = locations
+    with transition.registry_storage_transition_admission() as pair:
+        destination_lock = pair[1] / admission.ADMISSION_LOCK_NAME
+        for path in (lock, destination_lock):
+            with pytest.raises(LockUnavailableError):
+                with acquire_file_lock(path, LockMode.SHARED):
+                    pytest.fail("Shared acquisition was admitted")
+
+
+def test_body_error_preserved_and_both_locks_released(locations):
+    _, lock, _ = locations
+    error = ValueError("transition body failed")
+    destination_lock = None
+    with pytest.raises(ValueError) as caught:
+        with transition.registry_storage_transition_admission() as pair:
+            destination_lock = pair[1] / admission.ADMISSION_LOCK_NAME
+            raise error
+    assert caught.value is error
+    for path in (lock, destination_lock):
+        with acquire_file_lock(path, LockMode.SHARED):
+            pass
+
+
+def test_overlapping_roots_rejected_and_legacy_released(
+    locations, monkeypatch
+):
+    legacy, lock, _ = locations
+    monkeypatch.setattr(
+        transition, "provision_registry_storage_directory", lambda: legacy
+    )
+    with pytest.raises(Exception, match="overlap"):
+        with transition.registry_storage_transition_admission():
+            pytest.fail("Overlapping roots were accepted")
+    with acquire_file_lock(lock, LockMode.SHARED):
+        pass
+
+
+def test_existing_runtime_still_rejects_noncanonical_legacy_dacl(
+    locations, monkeypatch
+):
+    import ntsecuritycon
+
+    legacy, _, _ = locations
+    _add_ace(legacy, ntsecuritycon.FILE_GENERIC_READ)
+    before = _signature(legacy)
+    monkeypatch.setattr(
+        registry_admission_directory,
+        "current_windows_user_profile",
+        lambda: legacy.parent,
+    )
+    with pytest.raises(admission.RegistryAdmissionError) as caught:
+        with admission.registry_runtime_admission():
+            pytest.fail("Noncanonical runtime directory was accepted")
+    assert isinstance(caught.value.__cause__, PrivateDirectoryError)
+    assert "differs" in str(caught.value.__cause__)
+    assert _signature(legacy) == before
+
+
+def _hold_shared_lock(path, connection):
+    from pathlib import Path
+    from contextor.core.shared_exclusive_lock import (
+        LockMode,
+        acquire_file_lock,
+    )
+
+    try:
+        with acquire_file_lock(Path(path), LockMode.SHARED):
+            connection.send("ready")
+            if not connection.poll(20) or connection.recv() != "release":
+                raise TimeoutError("Release not signaled")
+    finally:
+        connection.close()
+
+
+def test_cross_process_legacy_shared_blocks_transition(locations):
+    legacy, lock, private_root = locations
+    context = multiprocessing.get_context("spawn")
+    parent, child = context.Pipe()
+    process = context.Process(
+        target=_hold_shared_lock,
+        args=(str(lock), child),
+    )
+    try:
+        process.start()
+        child.close()
+        assert parent.poll(20)
+        assert parent.recv() == "ready"
+        with pytest.raises(admission.RegistryAdmissionUnavailableError):
+            with transition.registry_storage_transition_admission():
+                pytest.fail("Cross-process shared lock was ignored")
+        assert not (
+            private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME
+        ).exists()
+        parent.send("release")
+        process.join(timeout=10)
+        assert process.exitcode == 0
+    finally:
+        parent.close()
+        child.close()
+        process.join(timeout=3)
+        if process.is_alive():
+            process.terminate()
+            process.join(timeout=5)
+        if process.is_alive():
+            process.kill()
+            process.join(timeout=5)
+        process.close()
```

### FULL_DIFF: contextor/core/windows_private_storage.py

```diff
diff --git a/contextor/core/windows_private_storage.py b/contextor/core/windows_private_storage.py
index e21520c..29c4f83 100644
--- a/contextor/core/windows_private_storage.py
+++ b/contextor/core/windows_private_storage.py
@@ -7,6 +7,7 @@ from pathlib import Path
 
 from contextor.core.windows_private_directory import (
     PrivateDirectoryError,
+    _assert_existing_ancestor_acl,
     _assert_trusted_parent_acl,
     ensure_private_directory,
 )
@@ -80,21 +81,55 @@ def private_storage_path() -> Path:
     )
 
 
+def _assert_storage_ancestor_chain(base: Path) -> Path:
+    """Check existing local storage ancestors.
+
+    This is a conservative ACL policy check, not an
+    atomic guarantee against concurrent replacement.
+    """
+    import win32con
+    import win32file
+
+    if not base.is_absolute() or ".." in base.parts:
+        raise PrivateDirectoryError(
+            "Storage base must be an absolute plain path"
+        )
+
+    if (
+        len(base.drive) != 2
+        or not base.drive.endswith(":")
+        or win32file.GetDriveType(base.anchor)
+        != win32con.DRIVE_FIXED
+    ):
+        raise PrivateDirectoryError(
+            "Protected storage requires a local fixed volume"
+        )
+
+    base = _assert_plain_directory_path(base)
+
+    for ancestor in reversed(base.parents):
+        _assert_existing_ancestor_acl(ancestor)
+
+    _assert_trusted_parent_acl(
+        base,
+        allow_system_owner=True,
+    )
+
+    return base
+
+
 def provision_private_storage() -> Path:
     """Provision the canonical private application directory.
 
     Does not authorize migration or runtime admission.
-    The caller must independently establish ancestor trust.
+    Checks existing ancestors but does not guarantee atomic
+    protection against concurrent path replacement.
     """
     base = windows_application_data_directory()
 
-    application = base / APPLICATION_DIRECTORY_NAME
-
     try:
-        _assert_trusted_parent_acl(
-            base,
-            allow_system_owner=True,
-        )
+        base = _assert_storage_ancestor_chain(base)
+        application = base / APPLICATION_DIRECTORY_NAME
 
         try:
             application.lstat()
```

### FULL_DIFF: tests/test_windows_private_directory_owner_policy.py

```diff
diff --git a/tests/test_windows_private_directory_owner_policy.py b/tests/test_windows_private_directory_owner_policy.py
index 19d0160..8ff8c28 100644
--- a/tests/test_windows_private_directory_owner_policy.py
+++ b/tests/test_windows_private_directory_owner_policy.py
@@ -248,3 +248,160 @@ def test_create_private_directory_forwards_owner_policy(
     ]
 
     assert not (tmp_path / "private-child").exists()
+
+
+def _read_sddl_descriptor(monkeypatch, security, path, sddl):
+    descriptor = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+        sddl, security.SDDL_REVISION_1
+    )
+
+    def read_descriptor(actual_path, information):
+        assert actual_path == str(path)
+        assert information == (
+            security.OWNER_SECURITY_INFORMATION
+            | security.DACL_SECURITY_INFORMATION
+        )
+        return descriptor
+
+    monkeypatch.setattr(security, "GetFileSecurity", read_descriptor)
+
+
+@pytest.mark.parametrize(
+    ("owner", "accepted"),
+    [
+        ("current", True),
+        ("system", True),
+        ("administrators", True),
+        ("installer", True),
+        ("everyone", False),
+    ],
+)
+def test_existing_ancestor_owner_policy(
+    tmp_path, monkeypatch, security, principals, owner, accepted
+):
+    installer, _, _ = security.LookupAccountName(
+        None, r"NT SERVICE\TrustedInstaller"
+    )
+    principals["installer"] = security.ConvertSidToStringSid(installer)
+    _read_sddl_descriptor(
+        monkeypatch,
+        security,
+        tmp_path,
+        f"O:{principals[owner]}D:P"
+        f"(A;;FA;;;{principals['current']})"
+        f"(A;;FA;;;{principals['system']})"
+        f"(A;;FA;;;{principals['administrators']})",
+    )
+    if accepted:
+        windows_private_directory._assert_existing_ancestor_acl(tmp_path)
+    else:
+        with pytest.raises(
+            windows_private_directory.PrivateDirectoryError,
+            match="Ancestor owner is not trusted",
+        ):
+            windows_private_directory._assert_existing_ancestor_acl(
+                tmp_path
+            )
+
+
+@pytest.mark.parametrize("right", ("FILE_ADD_FILE", "FILE_ADD_SUBDIRECTORY"))
+def test_ancestor_allows_only_creation_on_distant_component(
+    tmp_path, monkeypatch, security, principals, right
+):
+    import ntsecuritycon
+
+    mask = getattr(ntsecuritycon, right)
+    _read_sddl_descriptor(
+        monkeypatch,
+        security,
+        tmp_path,
+        f"O:{principals['current']}D:P"
+        f"(A;;FA;;;{principals['current']})"
+        f"(A;;0x{mask:x};;;{principals['everyone']})",
+    )
+    windows_private_directory._assert_existing_ancestor_acl(tmp_path)
+    with pytest.raises(
+        windows_private_directory.PrivateDirectoryError,
+        match="mutation rights",
+    ):
+        windows_private_directory._assert_trusted_parent_acl(tmp_path)
+
+
+@pytest.mark.parametrize(
+    "right",
+    (
+        "DELETE",
+        "FILE_DELETE_CHILD",
+        "FILE_WRITE_ATTRIBUTES",
+        "FILE_WRITE_EA",
+        "WRITE_DAC",
+        "WRITE_OWNER",
+        "GENERIC_WRITE",
+        "GENERIC_ALL",
+    ),
+)
+def test_ancestor_rejects_mutation_of_existing_component(
+    tmp_path, monkeypatch, security, principals, right
+):
+    import ntsecuritycon
+
+    mask = getattr(ntsecuritycon, right)
+    _read_sddl_descriptor(
+        monkeypatch,
+        security,
+        tmp_path,
+        f"O:{principals['current']}D:P"
+        f"(A;;FA;;;{principals['current']})"
+        f"(A;;0x{mask:x};;;{principals['everyone']})",
+    )
+    with pytest.raises(
+        windows_private_directory.PrivateDirectoryError,
+        match="mutation rights",
+    ):
+        windows_private_directory._assert_existing_ancestor_acl(tmp_path)
+
+
+def test_ancestor_rejects_null_dacl(
+    tmp_path, monkeypatch, security, principals
+):
+    _read_sddl_descriptor(
+        monkeypatch,
+        security,
+        tmp_path,
+        f"O:{principals['current']}D:NO_ACCESS_CONTROL",
+    )
+    with pytest.raises(
+        windows_private_directory.PrivateDirectoryError,
+        match="NULL DACL",
+    ):
+        windows_private_directory._assert_existing_ancestor_acl(tmp_path)
+
+
+def test_ancestor_rejects_unsupported_ace(
+    tmp_path, monkeypatch, security, principals
+):
+    _read_sddl_descriptor(
+        monkeypatch,
+        security,
+        tmp_path,
+        f"O:{principals['current']}D:P"
+        f"(D;;FW;;;{principals['everyone']})",
+    )
+    with pytest.raises(
+        windows_private_directory.PrivateDirectoryError,
+        match="unsupported ACE type",
+    ):
+        windows_private_directory._assert_existing_ancestor_acl(tmp_path)
+
+
+def test_ancestor_ignores_inherit_only_ace(
+    tmp_path, monkeypatch, security, principals
+):
+    _read_sddl_descriptor(
+        monkeypatch,
+        security,
+        tmp_path,
+        f"O:{principals['current']}D:P"
+        f"(A;OICIIO;FA;;;{principals['everyone']})",
+    )
+    windows_private_directory._assert_existing_ancestor_acl(tmp_path)
```

### FULL_DIFF: tests/test_windows_private_storage.py

```diff
diff --git a/tests/test_windows_private_storage.py b/tests/test_windows_private_storage.py
index 98c714f..635238e 100644
--- a/tests/test_windows_private_storage.py
+++ b/tests/test_windows_private_storage.py
@@ -263,8 +263,9 @@ def test_reparse_point_fails_closed(monkeypatch, tmp_path):
 
 
 @pytest.fixture
-def trusted_base(tmp_path):
+def trusted_base(tmp_path, monkeypatch):
     security = pytest.importorskip("win32security")
+    from contextor.core import windows_private_storage as storage
     from contextor.core.windows_private_directory import (
         _current_token_user_sid,
         _private_directory_sddl,
@@ -277,6 +278,11 @@ def trusted_base(tmp_path):
     security.SetFileSecurity(
         str(tmp_path), security.DACL_SECURITY_INFORMATION, descriptor
     )
+    # Pytest's temporary hierarchy is outside the production path policy.
+    # Keep the real checks on base, application, and private storage.
+    monkeypatch.setattr(
+        storage, "_assert_existing_ancestor_acl", lambda ancestor: None
+    )
     return tmp_path
 
 
@@ -505,3 +511,185 @@ def test_provision_calls_resolver_once(monkeypatch, trusted_base):
     monkeypatch.setattr(storage, "windows_application_data_directory", resolve)
     provision_private_storage()
     assert len(calls) == 1
+
+
+@_WINDOWS_ONLY
+def test_ancestor_chain_checks_root_to_base_in_order(
+    monkeypatch, tmp_path
+):
+    from contextor.core import windows_private_storage as storage
+
+    calls = []
+    monkeypatch.setattr(
+        storage,
+        "_assert_existing_ancestor_acl",
+        lambda ancestor: calls.append(("ancestor", ancestor)),
+    )
+    monkeypatch.setattr(
+        storage,
+        "_assert_trusted_parent_acl",
+        lambda base, **kwargs: calls.append(("base", base, kwargs)),
+    )
+    assert storage._assert_storage_ancestor_chain(tmp_path) == tmp_path
+    assert calls == [
+        *( ("ancestor", ancestor) for ancestor in reversed(tmp_path.parents) ),
+        ("base", tmp_path, {"allow_system_owner": True}),
+    ]
+
+
+@_WINDOWS_ONLY
+def test_ancestor_chain_fails_at_untrusted_component_without_creation(
+    monkeypatch, tmp_path
+):
+    from contextor.core import windows_private_storage as storage
+
+    ancestors = tuple(reversed(tmp_path.parents))
+    rejected = ancestors[0]
+    calls = []
+
+    def check(ancestor):
+        calls.append(ancestor)
+        if ancestor == rejected:
+            raise PrivateDirectoryError("untrusted ancestor")
+
+    monkeypatch.setattr(storage, "_assert_existing_ancestor_acl", check)
+    for rejected in ancestors:
+        calls.clear()
+        with pytest.raises(PrivateDirectoryError, match="untrusted ancestor"):
+            storage._assert_storage_ancestor_chain(tmp_path)
+        assert calls == list(ancestors[:ancestors.index(rejected) + 1])
+
+    rejected = ancestors[0]
+    calls.clear()
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: tmp_path
+    )
+    monkeypatch.setattr(
+        storage,
+        "ensure_private_directory",
+        lambda *_args, **_kwargs: pytest.fail("must not create"),
+    )
+    with pytest.raises(PrivateDirectoryError, match="untrusted ancestor"):
+        provision_private_storage()
+    assert calls == [rejected]
+    assert not (tmp_path / APPLICATION_DIRECTORY_NAME).exists()
+
+
+@_WINDOWS_ONLY
+def test_ancestor_chain_rejects_missing_component(tmp_path):
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.registry_migration_inventory import (
+        RegistryMigrationError,
+    )
+
+    with pytest.raises(RegistryMigrationError, match="inaccessible"):
+        storage._assert_storage_ancestor_chain(tmp_path / "missing")
+
+
+@_WINDOWS_ONLY
+def test_ancestor_chain_rejects_symlink(monkeypatch, tmp_path):
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.registry_migration_inventory import (
+        RegistryMigrationError,
+    )
+
+    target = tmp_path / "target"
+    target.mkdir()
+    link = tmp_path / "link"
+    try:
+        link.symlink_to(target, target_is_directory=True)
+    except OSError as exc:
+        pytest.skip(f"Cannot create a test reparse point: {exc}")
+    with pytest.raises(
+        RegistryMigrationError, match="symbolic link|reparse point"
+    ):
+        storage._assert_storage_ancestor_chain(link)
+
+
+@_WINDOWS_ONLY
+def test_ancestor_chain_rejects_junction(tmp_path):
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.registry_migration_inventory import (
+        RegistryMigrationError,
+    )
+
+    target = tmp_path / "target"
+    target.mkdir()
+    junction = tmp_path / "junction"
+    completed = subprocess.run(
+        ["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(target)],
+        capture_output=True,
+        text=True,
+    )
+    if completed.returncode:
+        pytest.skip("Cannot create a test junction")
+    assert junction.is_junction()
+    with pytest.raises(RegistryMigrationError, match="reparse point"):
+        storage._assert_storage_ancestor_chain(junction)
+
+
+@_WINDOWS_ONLY
+def test_ancestor_chain_rejects_junction_or_other_reparse(
+    monkeypatch, tmp_path
+):
+    import stat
+    from types import SimpleNamespace
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.registry_migration_inventory import (
+        RegistryMigrationError,
+    )
+
+    plain_lstat = Path.lstat
+
+    def reparse_lstat(path):
+        if path == tmp_path:
+            return SimpleNamespace(
+                st_mode=stat.S_IFDIR,
+                st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
+            )
+        return plain_lstat(path)
+
+    monkeypatch.setattr(Path, "lstat", reparse_lstat)
+    with pytest.raises(RegistryMigrationError, match="reparse point"):
+        storage._assert_storage_ancestor_chain(tmp_path)
+
+
+@_WINDOWS_ONLY
+def test_ancestor_chain_rejects_relative_and_unc_paths():
+    from contextor.core import windows_private_storage as storage
+
+    with pytest.raises(PrivateDirectoryError, match="absolute plain"):
+        storage._assert_storage_ancestor_chain(Path("relative"))
+    with pytest.raises(PrivateDirectoryError, match="local fixed volume"):
+        storage._assert_storage_ancestor_chain(Path(r"\\server\share\folder"))
+
+
+@_WINDOWS_ONLY
+def test_ancestor_chain_rejects_network_volume(monkeypatch, tmp_path):
+    import win32con
+    import win32file
+    from contextor.core import windows_private_storage as storage
+
+    monkeypatch.setattr(
+        win32file, "GetDriveType", lambda anchor: win32con.DRIVE_REMOTE
+    )
+    with pytest.raises(PrivateDirectoryError, match="local fixed volume"):
+        storage._assert_storage_ancestor_chain(tmp_path)
+
+
+@_WINDOWS_ONLY
+def test_ancestor_chain_keeps_strict_base_policy(monkeypatch, tmp_path):
+    from contextor.core import windows_private_storage as storage
+
+    monkeypatch.setattr(
+        storage, "_assert_existing_ancestor_acl", lambda ancestor: None
+    )
+
+    def reject(base, **kwargs):
+        assert base == tmp_path
+        assert kwargs == {"allow_system_owner": True}
+        raise PrivateDirectoryError("untrusted base")
+
+    monkeypatch.setattr(storage, "_assert_trusted_parent_acl", reject)
+    with pytest.raises(PrivateDirectoryError, match="untrusted base"):
+        storage._assert_storage_ancestor_chain(tmp_path)
```

## UNKNOWN

- End-to-end zachowanie na produkcyjnej lokalizacji i przy działających właścicielach admission: nie uruchamiano nowej koordynacji na produkcyjnym storage.
- Atomowa odporność ścieżek na zewnętrzną podmianę między walidacją i otwarciem locka; istniejące `acquire_file_lock` jawnie wymaga, by plik nie był usuwany/zastępowany w czasie uczestnictwa.
- Aktywne procesy MCP/runtime mają wcześniej załadowany kod; zmiana `registry_admission.py` wymaga późniejszego reloadu, by ich zachowanie odpowiadało workspace. Restartu nie wykonano.
