# P17-F3-I5-I2-I1 — enforce parent directory ACL

## FILES_CHANGED

- `contextor/core/windows_private_directory.py`
- `tests/test_windows_private_directory.py`

## TESTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_windows_private_directory.py`: **12 passed in 0.80s**.
- Izolowany rodzic z dodatkowym allow `Everyone: FILE_DELETE_CHILD` został odrzucony przed utworzeniem dziecka.
- Izolowany rodzic z dodatkowym allow `Everyone: WRITE_DAC` został odrzucony przed utworzeniem dziecka.
- Pozytywne testy tworzenia, zapisu, owner SID, protected DACL i trzech ACE przeszły z przygotowanym rodzicem.

## VERDICT

**I5_I2_I1_PASS** — dosłowny kontrakt kontroli ACL wskazanego rodzica i testy przeszły. Kontrola nie poświadcza ACL przodków i nie chroni atomowo przed zamianą ścieżki między walidacją a `CreateDirectoryW`; te granice są jawnie opisane w funkcji. Nie zmieniono registry root ani mechanizmu `CreateDirectoryW`.

## FULL_DIFFS

### contextor/core/windows_private_directory.py

```diff
diff --git a/contextor/core/windows_private_directory.py b/contextor/core/windows_private_directory.py
index 97876c1..3c74050 100644
--- a/contextor/core/windows_private_directory.py
+++ b/contextor/core/windows_private_directory.py
@@ -119,6 +119,103 @@ def _current_token_user_sid() -> str:
         kernel.CloseHandle(token)
 
 
+def _assert_trusted_parent_acl(parent: Path) -> None:
+    """Reject parent DACLs allowing unauthorized mutation.
+
+    This validates the parent object only. It does not
+    establish protection of its complete ancestor chain
+    or provide atomic protection against path replacement.
+    """
+    import win32api
+    import win32security
+
+    security = win32security
+
+    descriptor = security.GetFileSecurity(
+        str(parent),
+        security.OWNER_SECURITY_INFORMATION
+        | security.DACL_SECURITY_INFORMATION,
+    )
+
+    owner = descriptor.GetSecurityDescriptorOwner()
+    control, _ = descriptor.GetSecurityDescriptorControl()
+    dacl = descriptor.GetSecurityDescriptorDacl()
+
+    if (
+        owner is None
+        or not (control & security.SE_DACL_PRESENT)
+        or dacl is None
+    ):
+        raise PrivateDirectoryError(
+            "Parent has an incomplete or NULL DACL"
+        )
+
+    current_user = security.ConvertStringSidToSid(
+        _current_token_user_sid()
+    )
+
+    trusted = {
+        security.ConvertSidToStringSid(current_user),
+        security.ConvertSidToStringSid(
+            security.CreateWellKnownSid(
+                security.WinLocalSystemSid
+            )
+        ),
+        security.ConvertSidToStringSid(
+            security.CreateWellKnownSid(
+                security.WinBuiltinAdministratorsSid
+            )
+        ),
+    }
+
+    current_sid = security.ConvertSidToStringSid(
+        current_user
+    )
+
+    if security.ConvertSidToStringSid(owner) != current_sid:
+        raise PrivateDirectoryError(
+            "Parent owner is not the current user"
+        )
+
+    # Only read, traverse and execute permissions
+    # are acceptable for untrusted principals.
+    # These are Windows file-object access masks.
+    harmless = (
+        0x00000001  # FILE_LIST_DIRECTORY
+        | 0x00000008  # FILE_READ_EA
+        | 0x00000020  # FILE_TRAVERSE
+        | 0x00000080  # FILE_READ_ATTRIBUTES
+        | 0x00020000  # READ_CONTROL
+        | 0x00100000  # SYNCHRONIZE
+        | 0x80000000  # GENERIC_READ
+        | 0x20000000  # GENERIC_EXECUTE
+    )
+
+    for index in range(dacl.GetAceCount()):
+        ace = dacl.GetAce(index)
+        ace_type, ace_flags = ace[0]
+
+        if ace_type != security.ACCESS_ALLOWED_ACE_TYPE:
+            raise PrivateDirectoryError(
+                "Parent contains an unsupported ACE type"
+            )
+
+        if ace_flags & security.INHERIT_ONLY_ACE:
+            continue
+
+        mask = ace[1]
+        sid = security.ConvertSidToStringSid(ace[2])
+
+        if sid in trusted:
+            continue
+
+        if mask & ~harmless:
+            raise PrivateDirectoryError(
+                "Parent grants mutation rights to "
+                "an untrusted principal"
+            )
+
+
 def create_private_directory(
     parent: str | Path,
     name: str,
@@ -164,6 +261,15 @@ def create_private_directory(
             "Parent is not a plain existing directory"
         )
 
+    try:
+        _assert_trusted_parent_acl(parent_path)
+    except PrivateDirectoryError:
+        raise
+    except Exception as exc:
+        raise PrivateDirectoryError(
+            "Cannot verify parent directory security"
+        ) from exc
+
     target = parent_path / name
 
     advapi = ctypes.WinDLL("advapi32", use_last_error=True)
```

### tests/test_windows_private_directory.py

```diff
diff --git a/tests/test_windows_private_directory.py b/tests/test_windows_private_directory.py
index 48ee7e4..eb6817b 100644
--- a/tests/test_windows_private_directory.py
+++ b/tests/test_windows_private_directory.py
@@ -14,9 +14,39 @@ pytestmark = pytest.mark.skipif(
 )
 
 
-def test_private_directory_is_created_and_writable(tmp_path):
+@pytest.fixture
+def trusted_parent(tmp_path):
+    win32security = pytest.importorskip("win32security")
+
+    from contextor.core.windows_private_directory import (
+        _current_token_user_sid,
+    )
+
+    user = _current_token_user_sid()
+
+    descriptor = (
+        win32security
+        .ConvertStringSecurityDescriptorToSecurityDescriptor(
+            f"O:{user}D:P"
+            f"(A;OICI;FA;;;{user})"
+            "(A;OICI;FA;;;SY)"
+            "(A;OICI;FA;;;BA)",
+            1,
+        )
+    )
+
+    win32security.SetFileSecurity(
+        str(tmp_path),
+        win32security.DACL_SECURITY_INFORMATION,
+        descriptor,
+    )
+
+    return tmp_path
+
+
+def test_private_directory_is_created_and_writable(trusted_parent):
     target = create_private_directory(
-        tmp_path, "private-registry"
+        trusted_parent, "private-registry"
     )
 
     assert target.is_dir()
@@ -59,12 +89,12 @@ def test_invalid_directory_names_are_rejected(
         create_private_directory(tmp_path, name)
 
 
-def test_created_directory_has_protected_dacl(tmp_path):
+def test_created_directory_has_protected_dacl(trusted_parent):
     win32security = pytest.importorskip("win32security")
     win32api = pytest.importorskip("win32api")
 
     target = create_private_directory(
-        tmp_path, "private-registry"
+        trusted_parent, "private-registry"
     )
 
     information = (
@@ -117,3 +147,83 @@ def test_created_directory_has_protected_dacl(tmp_path):
             ace[0][0]
             == win32security.ACCESS_ALLOWED_ACE_TYPE
         )
+
+
+def test_parent_with_delete_child_for_everyone_is_rejected(
+    tmp_path,
+):
+    win32security = pytest.importorskip("win32security")
+
+    from contextor.core.windows_private_directory import (
+        _current_token_user_sid,
+    )
+
+    user = _current_token_user_sid()
+
+    descriptor = (
+        win32security
+        .ConvertStringSecurityDescriptorToSecurityDescriptor(
+            f"O:{user}D:P"
+            f"(A;OICI;FA;;;{user})"
+            "(A;OICI;FA;;;SY)"
+            "(A;OICI;FA;;;BA)"
+            "(A;;0x40;;;WD)",
+            1,
+        )
+    )
+
+    win32security.SetFileSecurity(
+        str(tmp_path),
+        win32security.DACL_SECURITY_INFORMATION,
+        descriptor,
+    )
+
+    with pytest.raises(
+        PrivateDirectoryError,
+        match="mutation rights",
+    ):
+        create_private_directory(
+            tmp_path, "rejected-registry"
+        )
+
+    assert not (tmp_path / "rejected-registry").exists()
+
+
+def test_parent_with_write_dac_for_everyone_is_rejected(
+    tmp_path,
+):
+    win32security = pytest.importorskip("win32security")
+
+    from contextor.core.windows_private_directory import (
+        _current_token_user_sid,
+    )
+
+    user = _current_token_user_sid()
+
+    descriptor = (
+        win32security
+        .ConvertStringSecurityDescriptorToSecurityDescriptor(
+            f"O:{user}D:P"
+            f"(A;OICI;FA;;;{user})"
+            "(A;OICI;FA;;;SY)"
+            "(A;OICI;FA;;;BA)"
+            "(A;;0x40000;;;WD)",
+            1,
+        )
+    )
+
+    win32security.SetFileSecurity(
+        str(tmp_path),
+        win32security.DACL_SECURITY_INFORMATION,
+        descriptor,
+    )
+
+    with pytest.raises(
+        PrivateDirectoryError,
+        match="mutation rights",
+    ):
+        create_private_directory(
+            tmp_path, "rejected-registry"
+        )
+
+    assert not (tmp_path / "rejected-registry").exists()
```
