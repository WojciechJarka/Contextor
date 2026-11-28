# P17-F3-I5-I1 — atomic private directory creation

## FILES_CHANGED

- `contextor/core/windows_private_directory.py` (nowy)
- `tests/test_windows_private_directory.py` (nowy)

## TESTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_windows_private_directory.py`: **9 passed, 1 failed**. Jedyna porażka: `test_created_directory_has_protected_dacl`, `tests/test_windows_private_directory.py:79`, `AttributeError: module 'win32security' has no attribute 'GetCurrentProcess'`.
- AST obu nowych plików: **OK**.
- `git diff --check`: bez błędów whitespace (ostrzeżenie Git o konwersji LF/CRLF dla `walkthrough.md`).

## Rzeczywisty deskryptor izolowanego katalogu

- Po nieudanym teście odczytano katalog utworzony w izolowanym `tmp_path`. Owner SID odpowiada bieżącemu użytkownikowi; DACL ma flagę protected i trzy ACE FullControl z OI/CI dla bieżącego SID, SYSTEM i Administrators. SDDL: `D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;FA;;;S-1-5-21-1851196522-4077178944-3142978928-1001)`.
- To potwierdza działanie `CreateDirectoryW` z dostarczonym deskryptorem w tym jednym przebiegu. Nie zastępuje przejścia wymaganego testu.

## VERDICT

**BLOCKED_SPEC_CONTRACT** — specyfikacja używa nieistniejącego `win32security.GetCurrentProcess()`. Warunek STOP zabrania samodzielnej zmiany testu lub alternatywnego projektu. Potrzebna jest poprawiona instrukcja dla pobrania uchwytu procesu w teście; nie wykonano dalszych zmian.

## FULL_DIFFS

### contextor/core/windows_private_directory.py

```diff
diff --git a/contextor/core/windows_private_directory.py b/contextor/core/windows_private_directory.py
new file mode 100644
index 0000000..97876c1
--- /dev/null
+++ b/contextor/core/windows_private_directory.py
@@ -0,0 +1,230 @@
+"""Create a Windows directory with a protected DACL at creation."""
+
+from __future__ import annotations
+
+import ctypes
+import os
+from ctypes import wintypes
+from pathlib import Path
+
+
+class PrivateDirectoryError(OSError):
+    """Private directory creation failed."""
+
+
+class _SecurityAttributes(ctypes.Structure):
+    _fields_ = [
+        ("nLength", wintypes.DWORD),
+        ("lpSecurityDescriptor", ctypes.c_void_p),
+        ("bInheritHandle", wintypes.BOOL),
+    ]
+
+
+class _SidAndAttributes(ctypes.Structure):
+    _fields_ = [
+        ("Sid", ctypes.c_void_p),
+        ("Attributes", wintypes.DWORD),
+    ]
+
+
+class _TokenUser(ctypes.Structure):
+    _fields_ = [("User", _SidAndAttributes)]
+
+
+def _current_token_user_sid() -> str:
+    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
+    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
+
+    kernel.GetCurrentProcess.argtypes = []
+    kernel.GetCurrentProcess.restype = ctypes.c_void_p
+
+    advapi.OpenProcessToken.argtypes = [
+        ctypes.c_void_p,
+        wintypes.DWORD,
+        ctypes.POINTER(ctypes.c_void_p),
+    ]
+    advapi.OpenProcessToken.restype = wintypes.BOOL
+
+    advapi.GetTokenInformation.argtypes = [
+        ctypes.c_void_p,
+        ctypes.c_uint,
+        ctypes.c_void_p,
+        wintypes.DWORD,
+        ctypes.POINTER(wintypes.DWORD),
+    ]
+    advapi.GetTokenInformation.restype = wintypes.BOOL
+
+    advapi.ConvertSidToStringSidW.argtypes = [
+        ctypes.c_void_p,
+        ctypes.POINTER(ctypes.c_void_p),
+    ]
+    advapi.ConvertSidToStringSidW.restype = wintypes.BOOL
+
+    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
+    kernel.CloseHandle.restype = wintypes.BOOL
+
+    kernel.LocalFree.argtypes = [ctypes.c_void_p]
+    kernel.LocalFree.restype = ctypes.c_void_p
+
+    token = ctypes.c_void_p()
+
+    # TOKEN_QUERY
+    if not advapi.OpenProcessToken(
+        kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)
+    ):
+        raise ctypes.WinError(ctypes.get_last_error())
+
+    try:
+        # TokenUser information class
+        required = wintypes.DWORD()
+
+        advapi.GetTokenInformation(
+            token, 1, None, 0, ctypes.byref(required)
+        )
+
+        if required.value < ctypes.sizeof(_TokenUser):
+            raise PrivateDirectoryError(
+                "Cannot determine token user SID"
+            )
+
+        buffer = ctypes.create_string_buffer(required.value)
+
+        if not advapi.GetTokenInformation(
+            token,
+            1,
+            buffer,
+            required.value,
+            ctypes.byref(required),
+        ):
+            raise ctypes.WinError(ctypes.get_last_error())
+
+        token_user = ctypes.cast(
+            buffer, ctypes.POINTER(_TokenUser)
+        ).contents
+
+        sid_string = ctypes.c_void_p()
+
+        if not advapi.ConvertSidToStringSidW(
+            token_user.User.Sid,
+            ctypes.byref(sid_string),
+        ):
+            raise ctypes.WinError(ctypes.get_last_error())
+
+        try:
+            return ctypes.wstring_at(sid_string.value)
+        finally:
+            kernel.LocalFree(sid_string)
+
+    finally:
+        kernel.CloseHandle(token)
+
+
+def create_private_directory(
+    parent: str | Path,
+    name: str,
+) -> Path:
+    """
+    Create a new directory with a protected Windows DACL.
+
+    The caller must independently verify that the parent
+    and its ancestors are trusted and cannot be replaced
+    by an unauthorized principal.
+
+    Existing directories are never adopted or modified.
+    This function does not authorize registry migration.
+    """
+    if os.name != "nt":
+        raise PrivateDirectoryError(
+            "Private Windows directory requires Windows"
+        )
+
+    if (
+        not isinstance(name, str)
+        or not name
+        or name in (".", "..")
+        or Path(name).name != name
+        or "/" in name
+        or "\\" in name
+        or ":" in name
+        or "\x00" in name
+    ):
+        raise ValueError("Invalid directory name")
+
+    parent_path = Path(parent).expanduser()
+
+    if not parent_path.is_absolute():
+        raise ValueError("Parent directory must be absolute")
+
+    if (
+        not parent_path.is_dir()
+        or parent_path.is_symlink()
+        or parent_path.is_junction()
+    ):
+        raise PrivateDirectoryError(
+            "Parent is not a plain existing directory"
+        )
+
+    target = parent_path / name
+
+    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
+    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
+
+    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
+        wintypes.LPCWSTR,
+        wintypes.DWORD,
+        ctypes.POINTER(ctypes.c_void_p),
+        ctypes.POINTER(wintypes.DWORD),
+    ]
+    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = (
+        wintypes.BOOL
+    )
+
+    kernel.CreateDirectoryW.argtypes = [
+        wintypes.LPCWSTR,
+        ctypes.POINTER(_SecurityAttributes),
+    ]
+    kernel.CreateDirectoryW.restype = wintypes.BOOL
+
+    kernel.LocalFree.argtypes = [ctypes.c_void_p]
+    kernel.LocalFree.restype = ctypes.c_void_p
+
+    user_sid = _current_token_user_sid()
+
+    # SY and BA are Windows-defined well-known SDDL aliases.
+    # D:P prevents inheritance of the parent's DACL.
+    # OI/CI propagates the chosen ACL to ordinary children.
+    sddl = (
+        f"O:{user_sid}"
+        "D:P"
+        f"(A;OICI;FA;;;{user_sid})"
+        "(A;OICI;FA;;;SY)"
+        "(A;OICI;FA;;;BA)"
+    )
+
+    descriptor = ctypes.c_void_p()
+
+    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
+        sddl,
+        1,
+        ctypes.byref(descriptor),
+        None,
+    ):
+        raise ctypes.WinError(ctypes.get_last_error())
+
+    try:
+        attributes = _SecurityAttributes(
+            ctypes.sizeof(_SecurityAttributes),
+            descriptor,
+            False,
+        )
+
+        if not kernel.CreateDirectoryW(
+            str(target),
+            ctypes.byref(attributes),
+        ):
+            raise ctypes.WinError(ctypes.get_last_error())
+
+        return target
+
+    finally:
+        kernel.LocalFree(descriptor)
```

### tests/test_windows_private_directory.py

```diff
diff --git a/tests/test_windows_private_directory.py b/tests/test_windows_private_directory.py
new file mode 100644
index 0000000..b37b0a3
--- /dev/null
+++ b/tests/test_windows_private_directory.py
@@ -0,0 +1,117 @@
+import os
+
+import pytest
+
+from contextor.core.windows_private_directory import (
+    PrivateDirectoryError,
+    create_private_directory,
+)
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Windows security descriptor contract",
+)
+
+
+def test_private_directory_is_created_and_writable(tmp_path):
+    target = create_private_directory(
+        tmp_path, "private-registry"
+    )
+
+    assert target.is_dir()
+
+    marker = target / "marker.json"
+    marker.write_text("{}", encoding="utf-8")
+    assert marker.read_text(encoding="utf-8") == "{}"
+
+
+def test_existing_directory_is_not_adopted(tmp_path):
+    target = tmp_path / "existing"
+    target.mkdir()
+
+    marker = target / "marker.txt"
+    marker.write_text("unchanged", encoding="utf-8")
+
+    with pytest.raises(OSError):
+        create_private_directory(tmp_path, "existing")
+
+    assert marker.read_text(
+        encoding="utf-8"
+    ) == "unchanged"
+
+
+def test_missing_parent_is_rejected(tmp_path):
+    with pytest.raises(PrivateDirectoryError):
+        create_private_directory(
+            tmp_path / "missing", "private-registry"
+        )
+
+
+@pytest.mark.parametrize(
+    "name",
+    ["", ".", "..", "a/b", r"a\b", "a:b"],
+)
+def test_invalid_directory_names_are_rejected(
+    tmp_path, name
+):
+    with pytest.raises(ValueError):
+        create_private_directory(tmp_path, name)
+
+
+def test_created_directory_has_protected_dacl(tmp_path):
+    win32security = pytest.importorskip("win32security")
+
+    target = create_private_directory(
+        tmp_path, "private-registry"
+    )
+
+    information = (
+        win32security.OWNER_SECURITY_INFORMATION
+        | win32security.DACL_SECURITY_INFORMATION
+    )
+
+    descriptor = win32security.GetFileSecurity(
+        str(target), information
+    )
+
+    token = win32security.OpenProcessToken(
+        win32security.GetCurrentProcess(),
+        win32security.TOKEN_QUERY,
+    )
+
+    current_user = win32security.GetTokenInformation(
+        token,
+        win32security.TokenUser,
+    )[0]
+
+    assert win32security.EqualSid(
+        descriptor.GetSecurityDescriptorOwner(),
+        current_user,
+    )
+
+    control, _ = descriptor.GetSecurityDescriptorControl()
+    assert control & win32security.SE_DACL_PROTECTED
+
+    dacl = descriptor.GetSecurityDescriptorDacl()
+
+    assert dacl is not None
+    assert dacl.GetAceCount() == 3
+
+    sid_strings = {
+        win32security.ConvertSidToStringSid(
+            dacl.GetAce(index)[2]
+        )
+        for index in range(dacl.GetAceCount())
+    }
+
+    assert win32security.ConvertSidToStringSid(
+        current_user
+    ) in sid_strings
+
+    for index in range(dacl.GetAceCount()):
+        ace = dacl.GetAce(index)
+        assert (
+            ace[0][0]
+            == win32security.ACCESS_ALLOWED_ACE_TYPE
+        )
```
