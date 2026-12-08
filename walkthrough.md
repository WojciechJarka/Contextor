# MCP-15-I2 — private storage provisioning

## IMPLEMENTATION

Dodano `ensure_private_directory()` do `contextor/core/windows_private_directory.py` zgodnie z żądanym kontraktem. Najpierw próbuje `create_private_directory`; tylko systemowy `ERROR_ALREADY_EXISTS` przechodzi do `validate_private_directory` istniejącej ścieżki. `PrivateDirectoryError` i inne `OSError` pozostają bez adopcji lub naprawy. Sprawdzenie `getattr(exc, "winerror", None)` zachowuje także wyjątek bez tego atrybutu.

Dodano `provision_private_storage()` do `contextor/core/windows_private_storage.py` oraz `__all__`. Funkcja wyznacza base raz, sprawdza jego guard, tworzy brakujący application przez `ensure_private_directory`, sprawdza plain path i guard application, a następnie tworzy lub waliduje private. Nie zmieniono `private_storage_path()` ani `windows_application_data_directory()`. Nie podłączono produkcyjnych konsumentów, nie utworzono produkcyjnego storage, nie migrowano danych.

## PROVISIONING_CONTRACT

DIRECT_EVIDENCE z testów izolowanych katalogów: brakujący application i private są tworzone z kanoniczną DACL; istniejący zaufany application zachowuje DACL i plik; nieufny base lub application powoduje odmowę; application jako plik lub reparse point powoduje odmowę; istniejący private z dodatkowym ACE powoduje odmowę bez modyfikacji deskryptora i zawartości. Błąd resolvera kończy operację przed storage; resolver jest wywoływany raz na provisioning. Brak automatycznej naprawy niezgodnej DACL. Istniejący helper `_assert_plain_directory_path` pozostaje odczytowy i nie daje atomowej ochrony przed podmianą ścieżki; odpowiedzialność za trust przodków nadal należy do callera, zgodnie z docstringiem.

W pierwszym przebiegu cztery testy negatywne nie aktywowały warunku, ponieważ testowy `AddAccessAllowedAce` modyfikował kopię DACL bez ponownego przypisania jej do security descriptor. To błąd fixture, nie dowód zachowania produktu. Po `SetSecurityDescriptorDacl(True, dacl, False)` w izolowanych katalogach testy rzeczywiście instalują dodatkowy ACE; celowany podzbiór przechodzi. Nie zmieniano oczekiwanych odmów ani kodu produkcyjnego dla uzyskania PASS.

## CONCURRENCY_VERIFICATION

Dwa wątki synchronizowane `Barrier(2)` wykonały `ensure_private_directory` dla tej samej nazwy w tym samym zaufanym katalogu. Obie operacje zwróciły tę samą ścieżkę, a końcowy katalog przeszedł `validate_private_directory`. To jest jedna obserwacja zbieżności dla testowanego przypadku; nie stanowi dowodu atomowej odporności na podmianę ścieżki przez zewnętrzny proces.

## SECURITY_POLICY_PRESERVATION

Nie zmieniono `_private_directory_sddl`, `_assert_trusted_parent_acl` ani `validate_private_directory`. Testy porównują OWNER, control i wszystkie ACE przed/po odmowie dla niezgodnego private; porównują DACL aplikacji i zachowanie danych przy ponownym provisioningu. Nowy helper wywołuje istniejącą walidację, nie usuwa ACE i nie nadaje uprawnień istniejącym obiektom. Zmiany ACL w testach dotyczą wyłącznie izolowanych katalogów `tmp_path`.

## TEST_RESULTS

```text
.venv\Scripts\python.exe -B -m pytest -q tests/test_windows_private_directory.py tests/test_windows_private_storage.py -k "ensure or provision or resolver_error" --tb=short
16 passed, 28 deselected in 1.17s

.venv\Scripts\python.exe -B -m pytest -q tests/test_windows_private_directory.py tests/test_windows_private_directory_validation.py tests/test_windows_private_directory_owner_policy.py --tb=short
57 passed in 1.73s
```

Znana blokada środowiskowa I1-R1 dotyczy tylko testów rzeczywistego profilu tokenu sandboxa w `test_windows_private_storage.py`; nie uruchamiano ich ponownie, ponieważ I2 używa izolowanych katalogów i nie zmienia resolvera. Nie zgłoszono jej jako regresji provisioningu. Bez FULL i restartów.

## EXACT_DIFFS

FILES_CHANGED:

- `contextor/core/windows_private_directory.py` — nowy helper.
- `contextor/core/windows_private_storage.py` — nowy provisioning; plik pozostaje nieśledzony od I1-R1, więc pełny diff pokazuje całą zawartość.
- `tests/test_windows_private_directory.py` — celowane testy helpera.
- `tests/test_windows_private_storage.py` — celowane testy provisioningu; plik pozostaje nieśledzony od I1-R1, więc pełny diff pokazuje całą zawartość.
- `walkthrough.md` — bieżący raport, wyłączony z liczenia source/test/docs przez `AGENTS.md` 10.

### FULL_DIFF: contextor/core/windows_private_directory.py

```diff
diff --git a/contextor/core/windows_private_directory.py b/contextor/core/windows_private_directory.py
index faa6009..ff87ca9 100644
--- a/contextor/core/windows_private_directory.py
+++ b/contextor/core/windows_private_directory.py
@@ -492,3 +492,32 @@ def validate_private_directory(
         ) from exc
 
     return directory
+
+
+def ensure_private_directory(
+    parent: str | Path,
+    name: str,
+    *,
+    allow_system_owner: bool = False,
+) -> Path:
+    """Create or validate a private directory without repairing it.
+
+    Ancestor trust remains the caller's responsibility.
+    """
+    try:
+        directory = create_private_directory(
+            parent,
+            name,
+            allow_system_owner=allow_system_owner,
+        )
+    except PrivateDirectoryError:
+        raise
+    except OSError as exc:
+        from winerror import ERROR_ALREADY_EXISTS
+
+        if getattr(exc, "winerror", None) != ERROR_ALREADY_EXISTS:
+            raise
+
+        directory = Path(parent).expanduser() / name
+
+    return validate_private_directory(directory)
```

### FULL_DIFF: contextor/core/windows_private_storage.py

```diff
diff --git a/contextor/core/windows_private_storage.py b/contextor/core/windows_private_storage.py
new file mode 100644
index 0000000..e21520c
--- /dev/null
+++ b/contextor/core/windows_private_storage.py
@@ -0,0 +1,135 @@
+"""Canonical Windows location for protected application storage."""
+
+from __future__ import annotations
+
+import os
+from pathlib import Path
+
+from contextor.core.windows_private_directory import (
+    PrivateDirectoryError,
+    _assert_trusted_parent_acl,
+    ensure_private_directory,
+)
+from contextor.core.registry_migration_inventory import (
+    _assert_plain_directory_path,
+)
+
+
+APPLICATION_DIRECTORY_NAME = "Contextor"
+PRIVATE_STORAGE_DIRECTORY_NAME = "private"
+
+
+def windows_application_data_directory() -> Path:
+    """Resolve existing application data for the current process user."""
+    if os.name != "nt":
+        raise PrivateDirectoryError(
+            "Private Windows storage requires Windows"
+        )
+
+    try:
+        import win32api
+        import win32con
+        import win32security
+
+        from win32com.shell import shell
+
+        token = win32security.OpenProcessToken(
+            win32api.GetCurrentProcess(),
+            win32con.TOKEN_QUERY
+            | win32con.TOKEN_IMPERSONATE
+            | win32con.TOKEN_DUPLICATE,
+        )
+
+        try:
+            value = shell.SHGetKnownFolderPath(
+                shell.FOLDERID_RoamingAppData,
+                0,
+                token,
+            )
+        finally:
+            token.Close()
+
+        if not isinstance(value, str) or not value:
+            raise PrivateDirectoryError(
+                "System application data path is empty"
+            )
+
+        path = Path(value)
+
+        if not path.is_absolute():
+            raise PrivateDirectoryError(
+                "System application data path is not absolute"
+            )
+
+        return _assert_plain_directory_path(path)
+
+    except PrivateDirectoryError:
+        raise
+    except Exception as exc:
+        raise PrivateDirectoryError(
+            "Cannot resolve system application data directory"
+        ) from exc
+
+
+def private_storage_path() -> Path:
+    """Resolve storage without creating or adopting it."""
+    return (
+        windows_application_data_directory()
+        / APPLICATION_DIRECTORY_NAME
+        / PRIVATE_STORAGE_DIRECTORY_NAME
+    )
+
+
+def provision_private_storage() -> Path:
+    """Provision the canonical private application directory.
+
+    Does not authorize migration or runtime admission.
+    The caller must independently establish ancestor trust.
+    """
+    base = windows_application_data_directory()
+
+    application = base / APPLICATION_DIRECTORY_NAME
+
+    try:
+        _assert_trusted_parent_acl(
+            base,
+            allow_system_owner=True,
+        )
+
+        try:
+            application.lstat()
+        except FileNotFoundError:
+            application = ensure_private_directory(
+                base,
+                APPLICATION_DIRECTORY_NAME,
+                allow_system_owner=True,
+            )
+
+        application = _assert_plain_directory_path(
+            application
+        )
+
+        _assert_trusted_parent_acl(
+            application,
+            allow_system_owner=True,
+        )
+
+        return ensure_private_directory(
+            application,
+            PRIVATE_STORAGE_DIRECTORY_NAME,
+            allow_system_owner=True,
+        )
+
+    except PrivateDirectoryError:
+        raise
+    except Exception as exc:
+        raise PrivateDirectoryError(
+            "Cannot provision private application storage"
+        ) from exc
+
+
+__all__ = [
+    "windows_application_data_directory",
+    "private_storage_path",
+    "provision_private_storage",
+]
```

### FULL_DIFF: tests/test_windows_private_directory.py

```diff
diff --git a/tests/test_windows_private_directory.py b/tests/test_windows_private_directory.py
index eb6817b..1dd1c85 100644
--- a/tests/test_windows_private_directory.py
+++ b/tests/test_windows_private_directory.py
@@ -1,10 +1,14 @@
 import os
+from concurrent.futures import ThreadPoolExecutor
+from threading import Barrier
 
 import pytest
 
 from contextor.core.windows_private_directory import (
     PrivateDirectoryError,
     create_private_directory,
+    ensure_private_directory,
+    validate_private_directory,
 )
 
 
@@ -56,6 +60,131 @@ def test_private_directory_is_created_and_writable(trusted_parent):
     assert marker.read_text(encoding="utf-8") == "{}"
 
 
+def test_ensure_creates_and_validates_private_directory(trusted_parent):
+    target = ensure_private_directory(trusted_parent, "private")
+    assert target == trusted_parent / "private"
+    assert validate_private_directory(target) == target
+
+
+def test_ensure_reuses_canonical_directory_and_preserves_data(
+    trusted_parent,
+):
+    target = ensure_private_directory(trusted_parent, "private")
+    marker = target / "existing.txt"
+    marker.write_text("preserved", encoding="utf-8")
+
+    assert ensure_private_directory(trusted_parent, "private") == target
+    assert marker.read_text(encoding="utf-8") == "preserved"
+
+
+def test_ensure_already_exists_validates_candidate(monkeypatch, tmp_path):
+    import ctypes
+    import winerror
+    from contextor.core import windows_private_directory as private
+
+    expected = tmp_path / "existing"
+    calls = []
+
+    def already_exists(*args, **kwargs):
+        raise ctypes.WinError(winerror.ERROR_ALREADY_EXISTS)
+
+    monkeypatch.setattr(private, "create_private_directory", already_exists)
+    monkeypatch.setattr(
+        private,
+        "validate_private_directory",
+        lambda candidate: calls.append(candidate) or candidate,
+    )
+
+    assert ensure_private_directory(tmp_path, "existing") == expected
+    assert calls == [expected]
+
+
+def test_ensure_other_creation_error_propagates(monkeypatch, tmp_path):
+    from contextor.core import windows_private_directory as private
+
+    error = OSError("creation failed")
+
+    def fail(*args, **kwargs):
+        raise error
+
+    monkeypatch.setattr(private, "create_private_directory", fail)
+    with pytest.raises(OSError) as caught:
+        ensure_private_directory(tmp_path, "private")
+    assert caught.value is error
+
+
+def test_ensure_private_error_never_adopts(monkeypatch, tmp_path):
+    from contextor.core import windows_private_directory as private
+
+    def fail(*args, **kwargs):
+        raise PrivateDirectoryError("untrusted parent")
+
+    monkeypatch.setattr(private, "create_private_directory", fail)
+    monkeypatch.setattr(
+        private,
+        "validate_private_directory",
+        lambda *_: pytest.fail("must not validate after private error"),
+    )
+    with pytest.raises(PrivateDirectoryError, match="untrusted parent"):
+        ensure_private_directory(tmp_path, "private")
+
+
+def test_ensure_rejects_noncanonical_dacl_without_repair(
+    trusted_parent,
+):
+    import ntsecuritycon
+
+    security = pytest.importorskip("win32security")
+    target = ensure_private_directory(trusted_parent, "private")
+    marker = target / "existing.txt"
+    marker.write_text("preserved", encoding="utf-8")
+    info = (
+        security.OWNER_SECURITY_INFORMATION
+        | security.DACL_SECURITY_INFORMATION
+    )
+    descriptor = security.GetFileSecurity(str(target), info)
+    dacl = descriptor.GetSecurityDescriptorDacl()
+    dacl.AddAccessAllowedAce(
+        security.ACL_REVISION,
+        ntsecuritycon.FILE_GENERIC_READ,
+        security.CreateWellKnownSid(security.WinWorldSid),
+    )
+    descriptor.SetSecurityDescriptorDacl(True, dacl, False)
+    security.SetFileSecurity(
+        str(target), security.DACL_SECURITY_INFORMATION, descriptor
+    )
+    before = security.GetFileSecurity(str(target), info)
+    before_aces = [
+        before.GetSecurityDescriptorDacl().GetAce(index)
+        for index in range(before.GetSecurityDescriptorDacl().GetAceCount())
+    ]
+
+    with pytest.raises(PrivateDirectoryError, match="differs"):
+        ensure_private_directory(trusted_parent, "private")
+
+    after = security.GetFileSecurity(str(target), info)
+    assert [
+        after.GetSecurityDescriptorDacl().GetAce(index)
+        for index in range(after.GetSecurityDescriptorDacl().GetAceCount())
+    ] == before_aces
+    assert marker.read_text(encoding="utf-8") == "preserved"
+
+
+def test_concurrent_ensure_converges_on_one_directory(trusted_parent):
+    barrier = Barrier(2)
+
+    def worker():
+        barrier.wait(timeout=10)
+        return ensure_private_directory(trusted_parent, "shared")
+
+    with ThreadPoolExecutor(max_workers=2) as executor:
+        futures = [executor.submit(worker) for _ in range(2)]
+        results = [future.result(timeout=30) for future in futures]
+
+    assert results == [trusted_parent / "shared"] * 2
+    assert validate_private_directory(results[0]) == results[0]
+
+
 def test_existing_directory_is_not_adopted(tmp_path):
     target = tmp_path / "existing"
     target.mkdir()
```

### FULL_DIFF: tests/test_windows_private_storage.py

```diff
diff --git a/tests/test_windows_private_storage.py b/tests/test_windows_private_storage.py
new file mode 100644
index 0000000..98c714f
--- /dev/null
+++ b/tests/test_windows_private_storage.py
@@ -0,0 +1,507 @@
+"""Contract tests for the Windows private storage resolver."""
+
+import json
+import os
+import subprocess
+import sys
+from pathlib import Path
+
+import pytest
+
+from contextor.core.windows_private_directory import (
+    PrivateDirectoryError,
+)
+from contextor.core.windows_private_storage import (
+    APPLICATION_DIRECTORY_NAME,
+    PRIVATE_STORAGE_DIRECTORY_NAME,
+    private_storage_path,
+    provision_private_storage,
+    windows_application_data_directory,
+)
+
+
+_WINDOWS_ONLY = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Requires the native Windows known-folder API",
+)
+_OVERRIDES = (
+    "APPDATA",
+    "LOCALAPPDATA",
+    "USERPROFILE",
+    "CONTEXTOR_STATE_DIR",
+    "CONTEXTOR_CACHE_DIR",
+    "CONTEXTOR_REGISTRY_DIR",
+)
+
+
+def test_non_windows_fails_closed(monkeypatch):
+    from contextor.core import windows_private_storage
+
+    monkeypatch.setattr(windows_private_storage.os, "name", "posix")
+    with pytest.raises(PrivateDirectoryError, match="requires Windows"):
+        windows_application_data_directory()
+
+
+@_WINDOWS_ONLY
+def test_matches_known_folder_for_current_token_without_creation():
+    import win32api
+    import win32con
+    import win32security
+    from win32com.shell import shell
+
+    token = win32security.OpenProcessToken(
+        win32api.GetCurrentProcess(),
+        win32con.TOKEN_QUERY
+        | win32con.TOKEN_IMPERSONATE
+        | win32con.TOKEN_DUPLICATE,
+    )
+    try:
+        expected = Path(shell.SHGetKnownFolderPath(
+            shell.FOLDERID_RoamingAppData, 0, token
+        ))
+    finally:
+        token.Close()
+
+    target = private_storage_path()
+    assert windows_application_data_directory() == expected
+    assert target == (
+        expected / APPLICATION_DIRECTORY_NAME
+        / PRIVATE_STORAGE_DIRECTORY_NAME
+    )
+    assert expected.is_dir()
+
+
+@_WINDOWS_ONLY
+@pytest.mark.parametrize("variable", _OVERRIDES)
+def test_environment_override_does_not_redirect(
+    monkeypatch, tmp_path, variable
+):
+    expected = private_storage_path()
+    override = tmp_path / variable.lower()
+    monkeypatch.setenv(variable, str(override))
+    assert private_storage_path() == expected
+    assert not override.exists()
+
+
+def _read_child(environment):
+    program = """
+import json
+import win32api
+import win32con
+import win32security
+from contextor.core.windows_private_storage import private_storage_path
+token = win32security.OpenProcessToken(
+    win32api.GetCurrentProcess(), win32con.TOKEN_QUERY
+)
+try:
+    sid = win32security.ConvertSidToStringSid(
+        win32security.GetTokenInformation(
+            token, win32security.TokenUser
+        )[0]
+    )
+finally:
+    token.Close()
+print(json.dumps({"sid": sid, "path": str(private_storage_path())}))
+"""
+    completed = subprocess.run(
+        [sys.executable, "-B", "-c", program],
+        env=environment,
+        capture_output=True,
+        text=True,
+        check=True,
+        timeout=30,
+    )
+    return json.loads(completed.stdout)
+
+
+@_WINDOWS_ONLY
+def test_same_token_user_across_processes_with_distinct_overrides(tmp_path):
+    import win32api
+    import win32con
+    import win32security
+
+    token = win32security.OpenProcessToken(
+        win32api.GetCurrentProcess(), win32con.TOKEN_QUERY
+    )
+    try:
+        expected_sid = win32security.ConvertSidToStringSid(
+            win32security.GetTokenInformation(
+                token, win32security.TokenUser
+            )[0]
+        )
+    finally:
+        token.Close()
+
+    expected_path = private_storage_path()
+    results = []
+    for index in (1, 2):
+        environment = os.environ.copy()
+        environment.update({
+            name: str(tmp_path / str(index) / name.lower())
+            for name in _OVERRIDES
+        })
+        results.append(_read_child(environment))
+
+    assert results == [
+        {"sid": expected_sid, "path": str(expected_path)},
+        {"sid": expected_sid, "path": str(expected_path)},
+    ]
+
+
+class _Token:
+    def __init__(self):
+        self.closes = 0
+
+    def Close(self):
+        self.closes += 1
+
+
+@_WINDOWS_ONLY
+def test_token_closed_once_on_success(monkeypatch, tmp_path):
+    import win32con
+    import win32security
+    from win32com.shell import shell
+
+    token = _Token()
+    calls = []
+
+    def open_token(process, flags):
+        calls.append((process, flags))
+        return token
+
+    def known_folder(folder, flags, received_token):
+        assert folder == shell.FOLDERID_RoamingAppData
+        assert flags == 0
+        assert received_token is token
+        return str(tmp_path)
+
+    monkeypatch.setattr(win32security, "OpenProcessToken", open_token)
+    monkeypatch.setattr(shell, "SHGetKnownFolderPath", known_folder)
+    assert windows_application_data_directory() == tmp_path
+    assert token.closes == 1
+    assert len(calls) == 1
+    assert calls[0][1] == (
+        win32con.TOKEN_QUERY
+        | win32con.TOKEN_IMPERSONATE
+        | win32con.TOKEN_DUPLICATE
+    )
+
+
+@_WINDOWS_ONLY
+def test_token_closed_once_on_known_folder_error(monkeypatch):
+    import win32security
+    from win32com.shell import shell
+
+    token = _Token()
+    monkeypatch.setattr(
+        win32security, "OpenProcessToken", lambda *_: token
+    )
+
+    def fail(*_):
+        raise OSError("known folder unavailable")
+
+    monkeypatch.setattr(shell, "SHGetKnownFolderPath", fail)
+    with pytest.raises(PrivateDirectoryError, match="Cannot resolve"):
+        windows_application_data_directory()
+    assert token.closes == 1
+
+
+@_WINDOWS_ONLY
+def test_open_process_token_error_fails_closed(monkeypatch):
+    import win32security
+
+    def fail(*_):
+        raise OSError("token unavailable")
+
+    monkeypatch.setattr(win32security, "OpenProcessToken", fail)
+    with pytest.raises(PrivateDirectoryError, match="Cannot resolve"):
+        windows_application_data_directory()
+
+
+@_WINDOWS_ONLY
+@pytest.mark.parametrize("value", ("", "relative/path"))
+def test_empty_or_relative_system_path_fails_closed(
+    monkeypatch, value
+):
+    from win32com.shell import shell
+
+    monkeypatch.setattr(shell, "SHGetKnownFolderPath", lambda *_: value)
+    with pytest.raises(PrivateDirectoryError):
+        private_storage_path()
+
+
+@_WINDOWS_ONLY
+def test_missing_system_path_fails_without_creation(monkeypatch, tmp_path):
+    from win32com.shell import shell
+
+    absent = tmp_path / "absent"
+    monkeypatch.setattr(
+        shell, "SHGetKnownFolderPath", lambda *_: str(absent)
+    )
+    with pytest.raises(PrivateDirectoryError):
+        private_storage_path()
+    assert not absent.exists()
+
+
+@_WINDOWS_ONLY
+def test_reparse_point_fails_closed(monkeypatch, tmp_path):
+    from win32com.shell import shell
+
+    target = tmp_path / "target"
+    target.mkdir()
+    link = tmp_path / "link"
+    try:
+        link.symlink_to(target, target_is_directory=True)
+    except OSError as exc:
+        pytest.skip(f"Cannot create a test reparse point: {exc}")
+
+    monkeypatch.setattr(
+        shell, "SHGetKnownFolderPath", lambda *_: str(link)
+    )
+    with pytest.raises(PrivateDirectoryError):
+        private_storage_path()
+
+
+@pytest.fixture
+def trusted_base(tmp_path):
+    security = pytest.importorskip("win32security")
+    from contextor.core.windows_private_directory import (
+        _current_token_user_sid,
+        _private_directory_sddl,
+    )
+
+    descriptor = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+        _private_directory_sddl(_current_token_user_sid()),
+        security.SDDL_REVISION_1,
+    )
+    security.SetFileSecurity(
+        str(tmp_path), security.DACL_SECURITY_INFORMATION, descriptor
+    )
+    return tmp_path
+
+
+def _acl_signature(path):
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
+def _add_untrusted_ace(path, mask):
+    import win32security as security
+
+    descriptor = security.GetFileSecurity(
+        str(path),
+        security.OWNER_SECURITY_INFORMATION
+        | security.DACL_SECURITY_INFORMATION,
+    )
+    dacl = descriptor.GetSecurityDescriptorDacl()
+    dacl.AddAccessAllowedAce(
+        security.ACL_REVISION,
+        mask,
+        security.CreateWellKnownSid(security.WinWorldSid),
+    )
+    descriptor.SetSecurityDescriptorDacl(True, dacl, False)
+    security.SetFileSecurity(
+        str(path), security.DACL_SECURITY_INFORMATION, descriptor
+    )
+
+
+@_WINDOWS_ONLY
+def test_provision_creates_missing_application(
+    monkeypatch, trusted_base
+):
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.windows_private_directory import (
+        validate_private_directory,
+    )
+
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+    target = provision_private_storage()
+    assert target == (
+        trusted_base / APPLICATION_DIRECTORY_NAME
+        / PRIVATE_STORAGE_DIRECTORY_NAME
+    )
+    assert validate_private_directory(target.parent) == target.parent
+    assert validate_private_directory(target) == target
+
+
+@_WINDOWS_ONLY
+def test_provision_preserves_existing_trusted_application(
+    monkeypatch, trusted_base
+):
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.windows_private_directory import (
+        ensure_private_directory,
+    )
+
+    app = ensure_private_directory(
+        trusted_base, APPLICATION_DIRECTORY_NAME
+    )
+    marker = app / "existing.txt"
+    marker.write_text("preserved", encoding="utf-8")
+    before = _acl_signature(app)
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+
+    target = provision_private_storage()
+    assert target == app / PRIVATE_STORAGE_DIRECTORY_NAME
+    assert _acl_signature(app) == before
+    assert marker.read_text(encoding="utf-8") == "preserved"
+
+
+@_WINDOWS_ONLY
+def test_provision_rejects_untrusted_base(monkeypatch, trusted_base):
+    import ntsecuritycon
+    from contextor.core import windows_private_storage as storage
+
+    _add_untrusted_ace(trusted_base, ntsecuritycon.WRITE_DAC)
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+    with pytest.raises(PrivateDirectoryError):
+        provision_private_storage()
+    assert not (trusted_base / APPLICATION_DIRECTORY_NAME).exists()
+
+
+@_WINDOWS_ONLY
+def test_provision_rejects_untrusted_application(
+    monkeypatch, trusted_base
+):
+    import ntsecuritycon
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.windows_private_directory import (
+        ensure_private_directory,
+    )
+
+    app = ensure_private_directory(
+        trusted_base, APPLICATION_DIRECTORY_NAME
+    )
+    _add_untrusted_ace(app, ntsecuritycon.WRITE_DAC)
+    before = _acl_signature(app)
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+    with pytest.raises(PrivateDirectoryError):
+        provision_private_storage()
+    assert _acl_signature(app) == before
+    assert not (app / PRIVATE_STORAGE_DIRECTORY_NAME).exists()
+
+
+@_WINDOWS_ONLY
+def test_provision_rejects_application_file(monkeypatch, trusted_base):
+    from contextor.core import windows_private_storage as storage
+
+    app = trusted_base / APPLICATION_DIRECTORY_NAME
+    app.write_text("not a directory", encoding="utf-8")
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+    with pytest.raises(PrivateDirectoryError):
+        provision_private_storage()
+    assert app.read_text(encoding="utf-8") == "not a directory"
+
+
+@_WINDOWS_ONLY
+def test_provision_rejects_application_reparse_point(
+    monkeypatch, trusted_base
+):
+    from contextor.core import windows_private_storage as storage
+
+    target = trusted_base / "target"
+    target.mkdir()
+    app = trusted_base / APPLICATION_DIRECTORY_NAME
+    try:
+        app.symlink_to(target, target_is_directory=True)
+    except OSError as exc:
+        pytest.skip(f"Cannot create a test reparse point: {exc}")
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+    with pytest.raises(PrivateDirectoryError):
+        provision_private_storage()
+    assert not (target / PRIVATE_STORAGE_DIRECTORY_NAME).exists()
+
+
+@_WINDOWS_ONLY
+def test_provision_rejects_existing_private_dacl_without_repair(
+    monkeypatch, trusted_base
+):
+    import ntsecuritycon
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.windows_private_directory import (
+        ensure_private_directory,
+    )
+
+    app = ensure_private_directory(
+        trusted_base, APPLICATION_DIRECTORY_NAME
+    )
+    private = ensure_private_directory(
+        app, PRIVATE_STORAGE_DIRECTORY_NAME
+    )
+    marker = private / "existing.txt"
+    marker.write_text("preserved", encoding="utf-8")
+    _add_untrusted_ace(private, ntsecuritycon.FILE_GENERIC_READ)
+    before = _acl_signature(private)
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+
+    with pytest.raises(PrivateDirectoryError, match="differs"):
+        provision_private_storage()
+    assert _acl_signature(private) == before
+    assert marker.read_text(encoding="utf-8") == "preserved"
+
+
+@_WINDOWS_ONLY
+def test_resolver_error_stops_provisioning(monkeypatch):
+    from contextor.core import windows_private_storage as storage
+
+    def fail():
+        raise PrivateDirectoryError("system resolver unavailable")
+
+    monkeypatch.setattr(storage, "windows_application_data_directory", fail)
+    monkeypatch.setattr(
+        storage,
+        "ensure_private_directory",
+        lambda *_args, **_kwargs: pytest.fail("must not create"),
+    )
+    with pytest.raises(PrivateDirectoryError, match="system resolver"):
+        provision_private_storage()
+
+
+@_WINDOWS_ONLY
+def test_provision_calls_resolver_once(monkeypatch, trusted_base):
+    from contextor.core import windows_private_storage as storage
+
+    calls = []
+
+    def resolve():
+        calls.append(None)
+        return trusted_base
+
+    monkeypatch.setattr(storage, "windows_application_data_directory", resolve)
+    provision_private_storage()
+    assert len(calls) == 1
```

## UNKNOWN

- Pozytywny end-to-end provisioning z realnego profilu innego niż izolowany `tmp_path` nie był uruchamiany, zgodnie z zakazem tworzenia produkcyjnego storage.
- Zewnętrzna współbieżna podmiana komponentu ścieżki między odczytem i utworzeniem nie była badana; istniejące helpery same deklarują brak atomowej ochrony.
- Pełny I1-R1 test rzeczywistego profilu pozostaje ENVIRONMENT_BLOCKED dla zaobserwowanego tokenu sandboxa; nie zmieniano sandboxa ani istniejących resolverów.
