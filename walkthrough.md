# P17-F3-I6-I3 — existing private directory validation

## FILES_CHANGED

- `contextor/core/windows_private_directory.py`: dodano `stat`, wspólny `_private_directory_sddl()`, odczytowy `validate_private_directory()`; `create_private_directory()` używa helpera bez zmiany wynikowego SDDL.
- `tests/test_windows_private_directory_validation.py`: dokładnie testy z dostarczonej specyfikacji.
- `walkthrough.md`: raport. Nie zmieniono innych source/test/docs/config.

## TESTS

- Wskazany test: `.\.venv\Scripts\python.exe -m pytest -x -q tests/test_windows_private_directory_validation.py` → **20 passed, 1 failed**.
- Dokładny punkt: `test_accepts_actually_created_private_directory`, linia 401: `private._assert_trusted_parent_acl(tmp_path)` zgłosiło `PrivateDirectoryError: Parent grants mutation rights to an untrusted principal` z `contextor/core/windows_private_directory.py:234`.
- To nastąpiło **przed** `create_private_directory()` i `validate_private_directory()`; test nie sprawdził rzeczywistego deskryptora utworzonego dziecka. Przyczyny konkretnego ACE `tmp_path` nie ustalono; nie klasyfikuję tego jako defektu validatora, race ani flaky. Pozostałe 20 przypadków testujących deskryptory i odmowę przeszło.
- Drugi zestaw regresyjny nie został uruchomiony, ponieważ specyfikacja uzależnia go od pozytywnego pierwszego wyniku i zabrania samodzielnej poprawki po błędzie. Kontroli MCP również nie wykonano, ponieważ została zapisana jako etap po pozytywnych testach.
- Dowód zgodności rzeczywistego deskryptora z polityką tworzenia i niezmienności jego ACL: **UNKNOWN** — test integracyjny zatrzymał się na rodzicu. Nie wolno deklarować PASS na podstawie pozostałych testów z podmienionym odczytem deskryptora.

## BLOCKER

Dostarczony test zakłada, że `tmp_path` przechodzi obecny kontrakt `_assert_trusted_parent_acl()`. Na tej maszynie założenie jest fałszywe: walidacja rodzica kończy się `PrivateDirectoryError` przed utworzeniem dziecka. Zgodnie z zakazem nie zmieniono fixture, ACL, asercji ani implementacji. Wymagana jest poprawiona instrukcja testowa lub dodatkowy dowód pozwalający rozstrzygnąć fixture; agent nie projektuje poprawki.

## VERDICT

**BLOCKED** — brak wymaganego rzeczywistego testu zgodności deskryptora. Scope produkcyjny/testowy pozostaje w roboczym drzewie do oceny; nie ma certyfikacji.

## FULL_DIFFS

### contextor/core/windows_private_directory.py

```diff
diff --git a/contextor/core/windows_private_directory.py b/contextor/core/windows_private_directory.py
index d4df2e8..faa6009 100644
--- a/contextor/core/windows_private_directory.py
+++ b/contextor/core/windows_private_directory.py
@@ -4,6 +4,7 @@ from __future__ import annotations
 
 import ctypes
 import os
+import stat
 from ctypes import wintypes
 from pathlib import Path
 
@@ -236,6 +237,17 @@ def _assert_trusted_parent_acl(
             )
 
 
+def _private_directory_sddl(user_sid: str) -> str:
+    """Return the canonical private-directory security policy."""
+    return (
+        f"O:{user_sid}"
+        "D:P"
+        f"(A;OICI;FA;;;{user_sid})"
+        "(A;OICI;FA;;;SY)"
+        "(A;OICI;FA;;;BA)"
+    )
+
+
 def create_private_directory(
     parent: str | Path,
     name: str,
@@ -328,13 +340,7 @@ def create_private_directory(
     # SY and BA are Windows-defined well-known SDDL aliases.
     # D:P prevents inheritance of the parent's DACL.
     # OI/CI propagates the chosen ACL to ordinary children.
-    sddl = (
-        f"O:{user_sid}"
-        "D:P"
-        f"(A;OICI;FA;;;{user_sid})"
-        "(A;OICI;FA;;;SY)"
-        "(A;OICI;FA;;;BA)"
-    )
+    sddl = _private_directory_sddl(user_sid)
 
     descriptor = ctypes.c_void_p()
 
@@ -363,3 +369,126 @@ def create_private_directory(
 
     finally:
         kernel.LocalFree(descriptor)
+
+
+def validate_private_directory(
+    path: str | Path,
+) -> Path:
+    """Validate an existing directory against the creation policy.
+
+    This operation is read-only. It never repairs or changes ACLs.
+
+    The caller remains responsible for ancestor trust and
+    protection against concurrent path replacement.
+    """
+    if os.name != "nt":
+        raise PrivateDirectoryError(
+            "Private Windows directory requires Windows"
+        )
+
+    import win32security
+
+    security = win32security
+    directory = Path(path)
+
+    if not directory.is_absolute():
+        raise ValueError(
+            "Private directory must be absolute"
+        )
+
+    try:
+        metadata = directory.lstat()
+
+        if (
+            not stat.S_ISDIR(metadata.st_mode)
+            or metadata.st_file_attributes
+            & stat.FILE_ATTRIBUTE_REPARSE_POINT
+        ):
+            raise PrivateDirectoryError(
+                "Private directory is not a plain directory"
+            )
+
+        descriptor = security.GetFileSecurity(
+            str(directory),
+            security.OWNER_SECURITY_INFORMATION
+            | security.DACL_SECURITY_INFORMATION,
+        )
+
+        user_sid = _current_token_user_sid()
+
+        owner = descriptor.GetSecurityDescriptorOwner()
+        control, _ = descriptor.GetSecurityDescriptorControl()
+        dacl = descriptor.GetSecurityDescriptorDacl()
+
+        if (
+            owner is None
+            or security.ConvertSidToStringSid(owner)
+            != user_sid
+        ):
+            raise PrivateDirectoryError(
+                "Private directory owner is not the current user"
+            )
+
+        if (
+            not control & security.SE_DACL_PRESENT
+            or dacl is None
+        ):
+            raise PrivateDirectoryError(
+                "Private directory has an incomplete or NULL DACL"
+            )
+
+        if not control & security.SE_DACL_PROTECTED:
+            raise PrivateDirectoryError(
+                "Private directory DACL is not protected"
+            )
+
+        expected_descriptor = (
+            security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+                _private_directory_sddl(user_sid),
+                security.SDDL_REVISION_1,
+            )
+        )
+
+        expected_dacl = (
+            expected_descriptor.GetSecurityDescriptorDacl()
+        )
+
+        def ace_signature(acl, index):
+            ace = acl.GetAce(index)
+            ace_type, ace_flags = ace[0]
+
+            if ace_type != security.ACCESS_ALLOWED_ACE_TYPE:
+                raise PrivateDirectoryError(
+                    "Private directory contains an unsupported ACE type"
+                )
+
+            return (
+                ace_type,
+                ace_flags,
+                ace[1],
+                security.ConvertSidToStringSid(ace[2]),
+            )
+
+        actual_aces = sorted(
+            ace_signature(dacl, index)
+            for index in range(dacl.GetAceCount())
+        )
+
+        expected_aces = sorted(
+            ace_signature(expected_dacl, index)
+            for index in range(expected_dacl.GetAceCount())
+        )
+
+        if actual_aces != expected_aces:
+            raise PrivateDirectoryError(
+                "Private directory DACL differs from creation policy"
+            )
+
+    except PrivateDirectoryError:
+        raise
+    except Exception as exc:
+        raise PrivateDirectoryError(
+            "Cannot verify private directory security"
+        ) from exc
+
+    return directory
```

### tests/test_windows_private_directory_validation.py

```diff
diff --git a/tests/test_windows_private_directory_validation.py b/tests/test_windows_private_directory_validation.py
new file mode 100644
index 0000000..2638a70
--- /dev/null
+++ b/tests/test_windows_private_directory_validation.py
@@ -0,0 +1,427 @@
+import os
+
+import pytest
+
+from contextor.core import windows_private_directory as private
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Windows private directory security contract",
+)
+
+
+@pytest.fixture
+def security():
+    return pytest.importorskip("win32security")
+
+
+@pytest.fixture
+def principals(security):
+    return {
+        "current": private._current_token_user_sid(),
+        "system": security.ConvertSidToStringSid(
+            security.CreateWellKnownSid(
+                security.WinLocalSystemSid
+            )
+        ),
+        "administrators": security.ConvertSidToStringSid(
+            security.CreateWellKnownSid(
+                security.WinBuiltinAdministratorsSid
+            )
+        ),
+        "everyone": security.ConvertSidToStringSid(
+            security.CreateWellKnownSid(
+                security.WinWorldSid
+            )
+        ),
+    }
+
+
+def _descriptor(security, sddl):
+    return (
+        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+            sddl,
+            security.SDDL_REVISION_1,
+        )
+    )
+
+
+def _install_descriptor(
+    monkeypatch,
+    security,
+    descriptor,
+):
+    monkeypatch.setattr(
+        security,
+        "GetFileSecurity",
+        lambda path, information: descriptor,
+    )
+
+
+def _canonical_aces(principals):
+    return [
+        f"(A;OICI;FA;;;{principals['current']})",
+        "(A;OICI;FA;;;SY)",
+        "(A;OICI;FA;;;BA)",
+    ]
+
+
+def _sddl(owner, aces, *, protected=True):
+    return (
+        f"O:{owner}"
+        + ("D:P" if protected else "D:")
+        + "".join(aces)
+    )
+
+
+def test_accepts_canonical_descriptor(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+):
+    descriptor = _descriptor(
+        security,
+        _sddl(
+            principals["current"],
+            _canonical_aces(principals),
+        ),
+    )
+
+    _install_descriptor(
+        monkeypatch, security, descriptor
+    )
+
+    assert private.validate_private_directory(
+        tmp_path
+    ) == tmp_path
+
+
+def test_accepts_reordered_allow_aces(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+):
+    descriptor = _descriptor(
+        security,
+        _sddl(
+            principals["current"],
+            list(reversed(_canonical_aces(principals))),
+        ),
+    )
+
+    _install_descriptor(
+        monkeypatch, security, descriptor
+    )
+
+    assert private.validate_private_directory(
+        tmp_path
+    ) == tmp_path
+
+
+@pytest.mark.parametrize(
+    "owner",
+    ["system", "administrators", "everyone"],
+)
+def test_rejects_other_owner(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+    owner,
+):
+    if principals[owner] == principals["current"]:
+        pytest.skip(
+            "Alternative owner equals current token SID"
+        )
+
+    descriptor = _descriptor(
+        security,
+        _sddl(
+            principals[owner],
+            _canonical_aces(principals),
+        ),
+    )
+
+    _install_descriptor(
+        monkeypatch, security, descriptor
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="owner",
+    ):
+        private.validate_private_directory(tmp_path)
+
+
+def test_rejects_unprotected_dacl(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+):
+    descriptor = _descriptor(
+        security,
+        _sddl(
+            principals["current"],
+            _canonical_aces(principals),
+            protected=False,
+        ),
+    )
+
+    _install_descriptor(
+        monkeypatch, security, descriptor
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="not protected",
+    ):
+        private.validate_private_directory(tmp_path)
+
+
+@pytest.mark.parametrize(
+    "variant",
+    [
+        "missing",
+        "duplicate",
+        "extra_read",
+        "extra_write",
+        "changed_mask",
+        "changed_inheritance",
+    ],
+)
+def test_rejects_noncanonical_acl(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+    variant,
+):
+    aces = _canonical_aces(principals)
+
+    if variant == "missing":
+        aces.pop()
+    elif variant == "duplicate":
+        aces.append(aces[0])
+    elif variant == "extra_read":
+        aces.append(
+            f"(A;;FR;;;{principals['everyone']})"
+        )
+    elif variant == "extra_write":
+        aces.append(
+            f"(A;;FA;;;{principals['everyone']})"
+        )
+    elif variant == "changed_mask":
+        aces[0] = (
+            f"(A;OICI;FR;;;{principals['current']})"
+        )
+    elif variant == "changed_inheritance":
+        aces[0] = (
+            f"(A;;FA;;;{principals['current']})"
+        )
+
+    descriptor = _descriptor(
+        security,
+        _sddl(principals["current"], aces),
+    )
+
+    _install_descriptor(
+        monkeypatch, security, descriptor
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="differs from creation policy",
+    ):
+        private.validate_private_directory(tmp_path)
+
+
+def test_rejects_deny_ace(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+):
+    aces = [
+        f"(D;;FW;;;{principals['everyone']})",
+        *_canonical_aces(principals),
+    ]
+
+    descriptor = _descriptor(
+        security,
+        _sddl(principals["current"], aces),
+    )
+
+    _install_descriptor(
+        monkeypatch, security, descriptor
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="unsupported ACE type",
+    ):
+        private.validate_private_directory(tmp_path)
+
+
+def test_rejects_null_dacl(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+):
+    descriptor = _descriptor(
+        security,
+        f"O:{principals['current']}D:NO_ACCESS_CONTROL",
+    )
+
+    _install_descriptor(
+        monkeypatch, security, descriptor
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="NULL DACL",
+    ):
+        private.validate_private_directory(tmp_path)
+
+
+def test_rejects_missing_dacl(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+):
+    descriptor = _descriptor(
+        security,
+        f"O:{principals['current']}",
+    )
+
+    _install_descriptor(
+        monkeypatch, security, descriptor
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="incomplete or NULL DACL",
+    ):
+        private.validate_private_directory(tmp_path)
+
+
+def test_rejects_relative_path():
+    with pytest.raises(
+        ValueError,
+        match="absolute",
+    ):
+        private.validate_private_directory(
+            "relative-directory"
+        )
+
+
+def test_rejects_missing_directory(tmp_path):
+    path = tmp_path / "missing"
+
+    with pytest.raises(private.PrivateDirectoryError):
+        private.validate_private_directory(path)
+
+    assert not path.exists()
+
+
+def test_rejects_regular_file(tmp_path):
+    path = tmp_path / "file"
+    path.write_bytes(b"unchanged")
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="not a plain directory",
+    ):
+        private.validate_private_directory(path)
+
+    assert path.read_bytes() == b"unchanged"
+
+
+def test_rejects_directory_reparse_point(
+    tmp_path,
+    monkeypatch,
+):
+    import stat
+    from pathlib import Path
+    from types import SimpleNamespace
+
+    monkeypatch.setattr(
+        Path,
+        "lstat",
+        lambda self: SimpleNamespace(
+            st_mode=stat.S_IFDIR,
+            st_file_attributes=(
+                stat.FILE_ATTRIBUTE_REPARSE_POINT
+            ),
+        ),
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="not a plain directory",
+    ):
+        private.validate_private_directory(tmp_path)
+
+
+def test_descriptor_read_failure_is_fail_closed(
+    tmp_path,
+    monkeypatch,
+    security,
+):
+    def fail_read(*args):
+        raise OSError("descriptor unavailable")
+
+    monkeypatch.setattr(
+        security,
+        "GetFileSecurity",
+        fail_read,
+    )
+
+    with pytest.raises(
+        private.PrivateDirectoryError,
+        match="Cannot verify private directory security",
+    ) as exc_info:
+        private.validate_private_directory(tmp_path)
+
+    assert isinstance(
+        exc_info.value.__cause__,
+        OSError,
+    )
+
+
+def test_accepts_actually_created_private_directory(
+    tmp_path,
+    security,
+):
+    private._assert_trusted_parent_acl(tmp_path)
+
+    child = private.create_private_directory(
+        tmp_path,
+        "private-child",
+    )
+
+    information = (
+        security.OWNER_SECURITY_INFORMATION
+        | security.DACL_SECURITY_INFORMATION
+    )
+
+    before = (
+        security.GetFileSecurity(str(child), information)
+        .GetSecurityDescriptorBinaryForm()
+    )
+
+    assert private.validate_private_directory(
+        child
+    ) == child
+
+    after = (
+        security.GetFileSecurity(str(child), information)
+        .GetSecurityDescriptorBinaryForm()
+    )
+
+    assert after == before
```
