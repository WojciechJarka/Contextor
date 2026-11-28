# P17-F3-I6-I2 — explicit SYSTEM owner admission

## FILES_CHANGED

- `contextor/core/windows_private_directory.py`: dodano `allow_system_owner: bool = False` do validatora i `create_private_directory()`; opt-in dopuszcza tylko owner SID SYSTEM, bez zmiany zbioru trusted, analizy ACE, maski harmless ani SDDL dziecka.
- `tests/test_windows_private_directory_owner_policy.py`: dodano 17 testów polityki ownera, praw modyfikacji i przekazania opt-in.
- `walkthrough.md`: ten raport; nie jest liczony jako source/test/docs changed file.

## TESTS

- `.\.venv\Scripts\python.exe -m pytest -x -q tests/test_windows_private_directory_owner_policy.py`: **17 passed in 1.79s**.
- `.\.venv\Scripts\python.exe -m pytest -x -q tests/test_windows_private_directory.py tests/test_private_registry_provisioning.py tests/test_windows_private_directory_owner_policy.py`: **34 passed in 2.40s**; 17 istniejących testów regresyjnych i 17 nowych.
- Nowe przypadki odrzucają Administrators i Everyone jako ownera przy obu wartościach flagi, SYSTEM bez opt-in, oraz sześć praw modyfikacji dla niezaufanego SID nawet z opt-in. Deskryptory pochodzą z Windows security API, lecz testy podmieniają wyłącznie odczyt deskryptora; nie są dowodem rzeczywistej odmowy systemowej dla innego tokenu.
- **RUNTIME_VERIFIED:** Profil pobrany przez `OpenProcessToken` + `GetUserProfileDirectoryW`: wywołanie `_assert_trusted_parent_acl(profile)` zwróciło `PrivateDirectoryError: Parent owner is not the current user`; wywołanie z `allow_system_owner=True` zakończyło się sukcesem. Nie utworzono katalogu ani nie zmieniono ACL profilu.

## Kontrakt i kontrola Contextor

- Domyślny parametr pozostaje `False`; `private_registry_provisioning.py` nadal wywołuje validator i creator bez opt-in. Żaden dotychczasowy produkcyjny caller nie zmienił zachowania.
- Contextor MCP `get_symbol_implementation`: obie zmienione sygnatury i pełne implementacje rozwiązane z aktualnego source, `workspace_sync=verified`, `canonical_state=fresh`, rewizja 1620, `syntax_errors=0`. `get_module_context` potwierdził bezpośredni produkcyjny inbound dependency z `private_registry_provisioning`. Literalny odczyt callerów potwierdził brak przekazania nowej flagi.
- MCP model i testy nie dowodzą odporności na podmianę ścieżki między walidacją a utworzeniem. Nie testowano odrębnego tokenu zwykłego konta ani POSIX runtime; ten etap dotyczy wyłącznie Windows owner policy.

## VERDICT

**PASS** — jawne rozszerzenie kontraktu zaufanego rodzica działa dla SYSTEM i zachowuje domyślną odmowę oraz kontrolę mutation rights. PASS nie obejmuje adopcji istniejącego katalogu, providera profilu ani migracji.

## FULL_DIFFS

### contextor/core/windows_private_directory.py

```diff
diff --git a/contextor/core/windows_private_directory.py b/contextor/core/windows_private_directory.py
index 3c74050..d4df2e8 100644
--- a/contextor/core/windows_private_directory.py
+++ b/contextor/core/windows_private_directory.py
@@ -119,9 +119,17 @@ def _current_token_user_sid() -> str:
         kernel.CloseHandle(token)
 
 
-def _assert_trusted_parent_acl(parent: Path) -> None:
+def _assert_trusted_parent_acl(
+    parent: Path,
+    *,
+    allow_system_owner: bool = False,
+) -> None:
     """Reject parent DACLs allowing unauthorized mutation.
 
+    The parent must be owned by the current user.
+    SYSTEM ownership is accepted only when explicitly
+    enabled by the caller.
+
     This validates the parent object only. It does not
     establish protection of its complete ancestor chain
     or provide atomic protection against path replacement.
@@ -154,28 +162,40 @@ def _assert_trusted_parent_acl(parent: Path) -> None:
         _current_token_user_sid()
     )
 
-    trusted = {
-        security.ConvertSidToStringSid(current_user),
-        security.ConvertSidToStringSid(
-            security.CreateWellKnownSid(
-                security.WinLocalSystemSid
-            )
-        ),
-        security.ConvertSidToStringSid(
-            security.CreateWellKnownSid(
-                security.WinBuiltinAdministratorsSid
-            )
-        ),
-    }
-
     current_sid = security.ConvertSidToStringSid(
         current_user
     )
 
-    if security.ConvertSidToStringSid(owner) != current_sid:
-        raise PrivateDirectoryError(
-            "Parent owner is not the current user"
+    system_sid = security.ConvertSidToStringSid(
+        security.CreateWellKnownSid(
+            security.WinLocalSystemSid
+        )
+    )
+
+    administrators_sid = security.ConvertSidToStringSid(
+        security.CreateWellKnownSid(
+            security.WinBuiltinAdministratorsSid
         )
+    )
+
+    trusted = {
+        current_sid,
+        system_sid,
+        administrators_sid,
+    }
+
+    owner_sid = security.ConvertSidToStringSid(owner)
+
+    if owner_sid != current_sid:
+        if not allow_system_owner:
+            raise PrivateDirectoryError(
+                "Parent owner is not the current user"
+            )
+
+        if owner_sid != system_sid:
+            raise PrivateDirectoryError(
+                "Parent owner is neither the current user nor SYSTEM"
+            )
 
     # Only read, traverse and execute permissions
     # are acceptable for untrusted principals.
@@ -219,6 +239,8 @@ def _assert_trusted_parent_acl(parent: Path) -> None:
 def create_private_directory(
     parent: str | Path,
     name: str,
+    *,
+    allow_system_owner: bool = False,
 ) -> Path:
     """
     Create a new directory with a protected Windows DACL.
@@ -227,6 +249,10 @@ def create_private_directory(
     and its ancestors are trusted and cannot be replaced
     by an unauthorized principal.
 
+    SYSTEM ownership of the parent is accepted only
+    when explicitly enabled by the caller. All other
+    parent security requirements remain unchanged.
+
     Existing directories are never adopted or modified.
     This function does not authorize registry migration.
     """
@@ -262,7 +288,10 @@ def create_private_directory(
         )
 
     try:
-        _assert_trusted_parent_acl(parent_path)
+        _assert_trusted_parent_acl(
+            parent_path,
+            allow_system_owner=allow_system_owner,
+        )
     except PrivateDirectoryError:
         raise
     except Exception as exc:
```

### tests/test_windows_private_directory_owner_policy.py

```diff
diff --git a/tests/test_windows_private_directory_owner_policy.py b/tests/test_windows_private_directory_owner_policy.py
new file mode 100644
index 0000000..19d0160
--- /dev/null
+++ b/tests/test_windows_private_directory_owner_policy.py
@@ -0,0 +1,250 @@
+import os
+
+import pytest
+
+from contextor.core import windows_private_directory
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Windows security descriptor contract",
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
+    current = (
+        windows_private_directory._current_token_user_sid()
+    )
+
+    system = security.ConvertSidToStringSid(
+        security.CreateWellKnownSid(
+            security.WinLocalSystemSid
+        )
+    )
+
+    administrators = security.ConvertSidToStringSid(
+        security.CreateWellKnownSid(
+            security.WinBuiltinAdministratorsSid
+        )
+    )
+
+    everyone = security.ConvertSidToStringSid(
+        security.CreateWellKnownSid(
+            security.WinWorldSid
+        )
+    )
+
+    assert current != system
+    assert current != administrators
+    assert current != everyone
+
+    return {
+        "current": current,
+        "system": system,
+        "administrators": administrators,
+        "everyone": everyone,
+    }
+
+
+@pytest.mark.parametrize(
+    ("owner", "allow_system_owner", "accepted"),
+    [
+        ("current", False, True),
+        ("current", True, True),
+        ("system", False, False),
+        ("system", True, True),
+        ("administrators", False, False),
+        ("administrators", True, False),
+        ("everyone", False, False),
+        ("everyone", True, False),
+    ],
+)
+def test_parent_owner_policy(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+    owner,
+    allow_system_owner,
+    accepted,
+):
+    sddl = (
+        f"O:{principals[owner]}"
+        "D:P"
+        f"(A;;FA;;;{principals['current']})"
+        f"(A;;FA;;;{principals['system']})"
+        f"(A;;FA;;;{principals['administrators']})"
+    )
+
+    descriptor = (
+        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+            sddl,
+            security.SDDL_REVISION_1,
+        )
+    )
+
+    def read_descriptor(path, information):
+        assert path == str(tmp_path)
+        assert information == (
+            security.OWNER_SECURITY_INFORMATION
+            | security.DACL_SECURITY_INFORMATION
+        )
+        return descriptor
+
+    monkeypatch.setattr(
+        security,
+        "GetFileSecurity",
+        read_descriptor,
+    )
+
+    if accepted:
+        windows_private_directory._assert_trusted_parent_acl(
+            tmp_path,
+            allow_system_owner=allow_system_owner,
+        )
+    else:
+        with pytest.raises(
+            windows_private_directory.PrivateDirectoryError,
+            match="Parent owner",
+        ):
+            windows_private_directory._assert_trusted_parent_acl(
+                tmp_path,
+                allow_system_owner=allow_system_owner,
+            )
+
+
+def test_system_owner_remains_rejected_by_default(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+):
+    sddl = (
+        f"O:{principals['system']}"
+        "D:P"
+        f"(A;;FA;;;{principals['current']})"
+        f"(A;;FA;;;{principals['system']})"
+    )
+
+    descriptor = (
+        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+            sddl,
+            security.SDDL_REVISION_1,
+        )
+    )
+
+    monkeypatch.setattr(
+        security,
+        "GetFileSecurity",
+        lambda path, information: descriptor,
+    )
+
+    with pytest.raises(
+        windows_private_directory.PrivateDirectoryError,
+        match="Parent owner is not the current user",
+    ):
+        windows_private_directory._assert_trusted_parent_acl(
+            tmp_path
+        )
+
+
+@pytest.mark.parametrize(
+    "mutation_right",
+    [
+        "0x00000002",  # FILE_ADD_FILE
+        "0x00000004",  # FILE_ADD_SUBDIRECTORY
+        "0x00000040",  # FILE_DELETE_CHILD
+        "0x00010000",  # DELETE
+        "0x00040000",  # WRITE_DAC
+        "0x00080000",  # WRITE_OWNER
+    ],
+)
+def test_system_owner_does_not_bypass_mutation_policy(
+    tmp_path,
+    monkeypatch,
+    security,
+    principals,
+    mutation_right,
+):
+    sddl = (
+        f"O:{principals['system']}"
+        "D:P"
+        f"(A;;FA;;;{principals['current']})"
+        f"(A;;FA;;;{principals['system']})"
+        f"(A;;{mutation_right};;;{principals['everyone']})"
+    )
+
+    descriptor = (
+        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
+            sddl,
+            security.SDDL_REVISION_1,
+        )
+    )
+
+    monkeypatch.setattr(
+        security,
+        "GetFileSecurity",
+        lambda path, information: descriptor,
+    )
+
+    with pytest.raises(
+        windows_private_directory.PrivateDirectoryError,
+        match="mutation rights",
+    ):
+        windows_private_directory._assert_trusted_parent_acl(
+            tmp_path,
+            allow_system_owner=True,
+        )
+
+
+@pytest.mark.parametrize(
+    "allow_system_owner",
+    [False, True],
+)
+def test_create_private_directory_forwards_owner_policy(
+    tmp_path,
+    monkeypatch,
+    allow_system_owner,
+):
+    class ValidationReached(Exception):
+        pass
+
+    calls = []
+
+    def validate(parent, *, allow_system_owner=False):
+        calls.append(
+            (parent, allow_system_owner)
+        )
+        raise ValidationReached()
+
+    monkeypatch.setattr(
+        windows_private_directory,
+        "_assert_trusted_parent_acl",
+        validate,
+    )
+
+    with pytest.raises(
+        windows_private_directory.PrivateDirectoryError
+    ) as exc_info:
+        windows_private_directory.create_private_directory(
+            tmp_path,
+            "private-child",
+            allow_system_owner=allow_system_owner,
+        )
+
+    assert isinstance(
+        exc_info.value.__cause__,
+        ValidationReached,
+    )
+
+    assert calls == [
+        (tmp_path, allow_system_owner)
+    ]
+
+    assert not (tmp_path / "private-child").exists()
```
