# P17-F3-I6-I5 — admission directory provisioning

## FILES_CHANGED

- `contextor/core/registry_admission_directory.py` — nowy provisioning katalogu admission pod profilem systemowym; tworzenie lub walidacja istniejącego katalogu.
- `tests/test_registry_admission_directory.py` — dziewięć testów izolowanego katalogu, odmów i zbieżności międzyprocesowej.
- `walkthrough.md` — raport.

## TESTS

- `.\.venv\Scripts\python.exe -m pytest -x -q -o faulthandler_timeout=30 tests/test_registry_admission_directory.py`: **9 passed in 2.22s**.
- Wskazany zestaw regresyjny: **93 passed in 11.14s**.
- **RUNTIME_VERIFIED:** Nowy katalog powstał w izolowanym profilu i przeszedł `validate_private_directory()`. Ponowne wywołanie zachowało sentinel i binarną reprezentację deskryptora. Istniejący katalog z nadmiarowym ACE został odrzucony bez zmiany deskryptora; istniejący plik nie został zastąpiony.
- **RUNTIME_VERIFIED:** Dwa osobne procesy otrzymały tę samą ścieżkę i końcowy katalog przeszedł walidację rzeczywistego deskryptora. Jednoczesne wysłanie sygnału startu nie dowodzi, że oba procesy wykonały `CreateDirectoryW` dokładnie równocześnie.
- **CODE_PATH_PROVED:** Wyłącznie `ERROR_ALREADY_EXISTS` po nieudanym tworzeniu przechodzi do walidacji; inne błędy kończą operację. Każdy wynik przechodzi `validate_private_directory()`. Brak fallbacku, naprawy ACL i adopcji niezweryfikowanego katalogu.

## Kontrola MCP

- Pierwszy odczyt nowego modułu: brak w grafie i `workspace_sync=unverified`. Celowana `analyze_single_file` zakończyła się sukcesem.
- Po analizie `get_module_context` i `get_symbol_implementation(provision_registry_admission_directory)`: `workspace_sync=verified`, `canonical_state=fresh`, rewizja **1627**, `syntax_errors=0`; sygnatura i pełne ciało zgodne ze źródłem.
- Graf wykazuje dokładnie dwie wychodzące zależności repozytoryjne: `windows_private_directory` i `windows_user_profile`.

## Ograniczenia i UNKNOWN

- PASS dotyczy wyłącznie provisioningu katalogu na badanym Windows. Nie utworzono katalogu w rzeczywistym profilu, nie nabyto locka i nie uruchomiono migracji.
- `Path.lstat`, kontrola rodzica, `CreateDirectoryW` i walidacja dziecka są osobnymi operacjami ścieżkowymi; wcześniejsze ograniczenie podmiany ścieżki między nimi pozostaje. Test nie obejmuje innego konta, administratora/SYSTEM ani wszystkich sesji tego samego SID.

## VERDICT

**PASS** — wskazany kontrakt provisioningu katalogu admission został spełniony w izolowanych testach. Nie jest to PASS całego admission lifecycle.

## FULL_DIFFS

### contextor/core/registry_admission_directory.py

```diff
diff --git a/contextor/core/registry_admission_directory.py b/contextor/core/registry_admission_directory.py
new file mode 100644
index 0000000..2bc34dc
--- /dev/null
+++ b/contextor/core/registry_admission_directory.py
@@ -0,0 +1,86 @@
+
+"""Provision the Windows registry migration admission directory."""
+
+from __future__ import annotations
+
+import stat
+from pathlib import Path
+
+from contextor.core.windows_private_directory import (
+    PrivateDirectoryError,
+    _assert_trusted_parent_acl,
+    create_private_directory,
+    validate_private_directory,
+)
+from contextor.core.windows_user_profile import (
+    current_windows_user_profile,
+)
+
+
+ADMISSION_DIRECTORY_NAME = ".contextor-admission"
+
+ERROR_ALREADY_EXISTS = 183
+
+
+def provision_registry_admission_directory() -> Path:
+    """Create or validate the current user's admission directory.
+
+    Existing directories are never repaired or modified.
+
+    The location is independent of Contextor configuration,
+    installation paths, repository identities and registry roots.
+
+    This operation does not acquire admission or establish
+    atomic protection against concurrent path replacement.
+    """
+    profile = current_windows_user_profile()
+
+    try:
+        metadata = profile.lstat()
+
+        if (
+            not stat.S_ISDIR(metadata.st_mode)
+            or metadata.st_file_attributes
+            & stat.FILE_ATTRIBUTE_REPARSE_POINT
+        ):
+            raise PrivateDirectoryError(
+                "System profile is not a plain directory"
+            )
+
+        _assert_trusted_parent_acl(
+            profile,
+            allow_system_owner=True,
+        )
+
+        target = profile / ADMISSION_DIRECTORY_NAME
+
+        try:
+            create_private_directory(
+                profile,
+                ADMISSION_DIRECTORY_NAME,
+                allow_system_owner=True,
+            )
+        except PrivateDirectoryError:
+            raise
+        except OSError as exc:
+            if (
+                getattr(exc, "winerror", None)
+                != ERROR_ALREADY_EXISTS
+            ):
+                raise
+
+        return validate_private_directory(target)
+
+    except PrivateDirectoryError:
+        raise
+    except Exception as exc:
+        raise PrivateDirectoryError(
+            "Cannot provision registry admission directory"
+        ) from exc
+
+
+__all__ = [
+    "ADMISSION_DIRECTORY_NAME",
+    "provision_registry_admission_directory",
+]
+
```

### tests/test_registry_admission_directory.py

```diff
diff --git a/tests/test_registry_admission_directory.py b/tests/test_registry_admission_directory.py
new file mode 100644
index 0000000..efc794d
--- /dev/null
+++ b/tests/test_registry_admission_directory.py
@@ -0,0 +1,437 @@
+
+import os
+
+import pytest
+
+from contextor.core import registry_admission_directory as admission
+from contextor.core import windows_private_directory as private
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Windows admission directory contract",
+)
+
+
+@pytest.fixture
+def security():
+    return pytest.importorskip("win32security")
+
+
+@pytest.fixture
+def profile(tmp_path, monkeypatch, security):
+    directory = tmp_path / "isolated-profile"
+    directory.mkdir()
+
+    user_sid = private._current_token_user_sid()
+
+    descriptor = (
+        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+            (
+                f"O:{user_sid}"
+                "D:P"
+                f"(A;OICI;FA;;;{user_sid})"
+                "(A;OICI;FA;;;SY)"
+                "(A;OICI;FA;;;BA)"
+            ),
+            security.SDDL_REVISION_1,
+        )
+    )
+
+    security.SetNamedSecurityInfo(
+        str(directory),
+        security.SE_FILE_OBJECT,
+        security.DACL_SECURITY_INFORMATION
+        | security.PROTECTED_DACL_SECURITY_INFORMATION,
+        None,
+        None,
+        descriptor.GetSecurityDescriptorDacl(),
+        None,
+    )
+
+    private._assert_trusted_parent_acl(directory)
+
+    monkeypatch.setattr(
+        admission,
+        "current_windows_user_profile",
+        lambda: directory,
+    )
+
+    return directory
+
+
+def _read_descriptor(security, path):
+    return bytes(
+        security.GetFileSecurity(
+            str(path),
+            security.OWNER_SECURITY_INFORMATION
+            | security.DACL_SECURITY_INFORMATION,
+        )
+    )
+
+
+def test_provisions_missing_directory(profile):
+    expected = (
+        profile / admission.ADMISSION_DIRECTORY_NAME
+    )
+
+    assert not expected.exists()
+
+    result = (
+        admission.provision_registry_admission_directory()
+    )
+
+    assert result == expected
+    assert private.validate_private_directory(result) == result
+
+
+def test_reuses_valid_existing_directory(
+    profile,
+    security,
+):
+    first = (
+        admission.provision_registry_admission_directory()
+    )
+
+    before = _read_descriptor(security, first)
+
+    sentinel = first / "sentinel"
+    sentinel.write_bytes(b"preserved")
+
+    second = (
+        admission.provision_registry_admission_directory()
+    )
+
+    assert second == first
+    assert sentinel.read_bytes() == b"preserved"
+    assert _read_descriptor(security, second) == before
+
+
+def test_rejects_noncanonical_existing_directory(
+    profile,
+    security,
+):
+    target = (
+        profile / admission.ADMISSION_DIRECTORY_NAME
+    )
+
+    target.mkdir()
+
+    user_sid = private._current_token_user_sid()
+
+    descriptor = (
+        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+            (
+                f"O:{user_sid}"
+                "D:P"
+                f"(A;OICI;FA;;;{user_sid})"
+                "(A;OICI;FA;;;SY)"
+                "(A;OICI;FA;;;BA)"
+                "(A;;FR;;;WD)"
+            ),
+            security.SDDL_REVISION_1,
+        )
+    )
+
+    security.SetNamedSecurityInfo(
+        str(target),
+        security.SE_FILE_OBJECT,
+        security.DACL_SECURITY_INFORMATION
+        | security.PROTECTED_DACL_SECURITY_INFORMATION,
+        None,
+        None,
+        descriptor.GetSecurityDescriptorDacl(),
+        None,
+    )
+
+    before = _read_descriptor(security, target)
+
+    with pytest.raises(private.PrivateDirectoryError):
+        admission.provision_registry_admission_directory()
+
+    assert target.is_dir()
+    assert _read_descriptor(security, target) == before
+
+
+def test_rejects_existing_regular_file(profile):
+    target = (
+        profile / admission.ADMISSION_DIRECTORY_NAME
+    )
+
+    target.write_bytes(b"preserved")
+
+    with pytest.raises(private.PrivateDirectoryError):
+        admission.provision_registry_admission_directory()
+
+    assert target.is_file()
+    assert target.read_bytes() == b"preserved"
+
+
+def test_rejects_untrusted_profile(
+    profile,
+    security,
+):
+    user_sid = private._current_token_user_sid()
+
+    descriptor = (
+        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+            (
+                f"O:{user_sid}"
+                "D:P"
+                f"(A;OICI;FA;;;{user_sid})"
+                "(A;OICI;FA;;;SY)"
+                "(A;OICI;FA;;;BA)"
+                "(A;;0x00000040;;;WD)"
+            ),
+            security.SDDL_REVISION_1,
+        )
+    )
+
+    security.SetNamedSecurityInfo(
+        str(profile),
+        security.SE_FILE_OBJECT,
+        security.DACL_SECURITY_INFORMATION
+        | security.PROTECTED_DACL_SECURITY_INFORMATION,
+        None,
+        None,
+        descriptor.GetSecurityDescriptorDacl(),
+        None,
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="mutation rights",
+    ):
+        admission.provision_registry_admission_directory()
+
+    assert not (
+        profile / admission.ADMISSION_DIRECTORY_NAME
+    ).exists()
+
+
+def test_unexpected_creation_failure_is_not_adopted(
+    profile,
+    monkeypatch,
+):
+    error = PermissionError("creation denied")
+
+    def fail_creation(*args, **kwargs):
+        raise error
+
+    def unexpected_validation(*args, **kwargs):
+        pytest.fail(
+            "Validation must not follow unexpected creation failure"
+        )
+
+    monkeypatch.setattr(
+        admission,
+        "create_private_directory",
+        fail_creation,
+    )
+
+    monkeypatch.setattr(
+        admission,
+        "validate_private_directory",
+        unexpected_validation,
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError
+    ) as exc_info:
+        admission.provision_registry_admission_directory()
+
+    assert exc_info.value.__cause__ is error
+
+
+def test_new_directory_must_pass_validation(
+    profile,
+    monkeypatch,
+):
+    error = private.PrivateDirectoryError(
+        "validation rejected directory"
+    )
+
+    def fail_validation(path):
+        assert path.is_dir()
+        raise error
+
+    monkeypatch.setattr(
+        admission,
+        "validate_private_directory",
+        fail_validation,
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError
+    ) as exc_info:
+        admission.provision_registry_admission_directory()
+
+    assert exc_info.value is error
+
+    assert (
+        profile / admission.ADMISSION_DIRECTORY_NAME
+    ).is_dir()
+
+
+def test_profile_resolution_failure_has_no_fallback(
+    monkeypatch,
+):
+    from contextor.core.windows_user_profile import (
+        WindowsUserProfileError,
+    )
+
+    error = WindowsUserProfileError(
+        "profile unavailable"
+    )
+
+    def fail_profile():
+        raise error
+
+    def unexpected_creation(*args, **kwargs):
+        pytest.fail(
+            "Creation must not follow profile resolution failure"
+        )
+
+    monkeypatch.setattr(
+        admission,
+        "current_windows_user_profile",
+        fail_profile,
+    )
+
+    monkeypatch.setattr(
+        admission,
+        "create_private_directory",
+        unexpected_creation,
+    )
+
+    with pytest.raises(
+        WindowsUserProfileError
+    ) as exc_info:
+        admission.provision_registry_admission_directory()
+
+    assert exc_info.value is error
+
+
+def _provision_worker(profile, connection):
+    from pathlib import Path
+
+    from contextor.core import (
+        registry_admission_directory as worker_admission,
+    )
+
+    worker_admission.current_windows_user_profile = (
+        lambda: Path(profile)
+    )
+
+    try:
+        connection.send("ready")
+
+        if not connection.poll(20):
+            raise TimeoutError(
+                "Worker start was not signaled"
+            )
+
+        if connection.recv() != "start":
+            raise RuntimeError(
+                "Invalid worker start signal"
+            )
+
+        result = (
+            worker_admission
+            .provision_registry_admission_directory()
+        )
+
+        connection.send(str(result))
+
+    finally:
+        connection.close()
+
+
+def test_cross_process_provisioning_converges(
+    profile,
+):
+    import multiprocessing
+    from pathlib import Path
+
+    context = multiprocessing.get_context("spawn")
+    workers = []
+
+    expected = (
+        profile / admission.ADMISSION_DIRECTORY_NAME
+    )
+
+    assert not expected.exists()
+
+    try:
+        for _ in range(2):
+            parent_connection, child_connection = (
+                context.Pipe()
+            )
+
+            process = context.Process(
+                target=_provision_worker,
+                args=(
+                    str(profile),
+                    child_connection,
+                ),
+            )
+
+            try:
+                process.start()
+            except BaseException:
+                parent_connection.close()
+                child_connection.close()
+                process.close()
+                raise
+
+            child_connection.close()
+
+            workers.append(
+                (process, parent_connection)
+            )
+
+        for process, connection in workers:
+            assert connection.poll(20)
+            assert connection.recv() == "ready"
+
+        for process, connection in workers:
+            connection.send("start")
+
+        results = []
+
+        for process, connection in workers:
+            assert connection.poll(20)
+            results.append(
+                Path(connection.recv())
+            )
+
+        for process, connection in workers:
+            process.join(timeout=10)
+            assert process.exitcode == 0
+
+        assert results == [
+            expected,
+            expected,
+        ]
+
+        assert private.validate_private_directory(
+            expected
+        ) == expected
+
+    finally:
+        for process, connection in workers:
+            connection.close()
+
+            process.join(timeout=3)
+
+            if process.is_alive():
+                process.terminate()
+                process.join(timeout=5)
+
+            if process.is_alive():
+                process.kill()
+                process.join(timeout=5)
+
+            assert not process.is_alive()
+            process.close()
+
```
