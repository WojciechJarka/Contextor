# P17-F3-I6-I3-R1 — deterministic ACL test fixture

## FILES_CHANGED

- `tests/test_windows_private_directory_validation.py`: zastąpiono wyłącznie `test_accepts_actually_created_private_directory` dokładną funkcją z promptu.
- `walkthrough.md`: ten raport. Brak zmian kodu produkcyjnego i pozostałych testów.

## TESTS

- `.\.venv\Scripts\python.exe -m pytest -x -vv tests/test_windows_private_directory_validation.py::test_accepts_actually_created_private_directory`: **FAILED**.
- Fixture utworzyła izolowany `trusted-parent`, ustawiła DACL przez rzeczywiste `SetNamedSecurityInfo`, przeszła `_assert_trusted_parent_acl(parent)` i `create_private_directory(parent, "private-child")`. Dziecko zostało rzeczywiście utworzone.
- Test zatrzymał się **przed** `validate_private_directory(child)` przy `security.GetFileSecurity(str(child), information).GetSecurityDescriptorBinaryForm()` (linia 447). Rzeczywisty obiekt `PySECURITY_DESCRIPTOR` w używanym pywin32 nie udostępnia metody `GetSecurityDescriptorBinaryForm`.
- Nie wykonano 21-testowego ani 55-testowego zestawu, ponieważ pierwszy wskazany test nie przeszedł. Nie wykonano celowanej kontroli MCP, ponieważ specyfikacja przewiduje ją po pozytywnych testach.
- Zgodność rzeczywistej DACL dziecka z polityką tworzenia i niezmienność deskryptora podczas walidacji pozostają **UNKNOWN**: do walidacji nie doszło. Nie ma podstaw do PASS.

## Dokładny błąd

```text
_______________ test_accepts_actually_created_private_directory _______________

tmp_path = WindowsPath('C:/Users/DafoO/AppData/Local/Temp/pytest-of-DafoO/pytest-1455/test_accepts_actually_created_0')
security = <module 'win32security' from 'C:\Temp\Contextor_Repo\.venv\Lib\site-packages\win32\win32security.pyd'>
principals = {'current': 'S-1-5-21-1851196522-4077178944-3142978928-1001', 'system': 'S-1-5-18', 'administrators': 'S-1-5-32-544', 'everyone': 'S-1-1-0'}

    def test_accepts_actually_created_private_directory(
        tmp_path,
        security,
        principals,
    ):
        parent = tmp_path / "trusted-parent"
        parent.mkdir()
        parent_descriptor = _descriptor(
            security,
            _sddl(
                principals["current"],
                _canonical_aces(principals),
            ),
        )
        parent_dacl = (
            parent_descriptor.GetSecurityDescriptorDacl()
        )
        assert parent_dacl is not None
        security.SetNamedSecurityInfo(
            str(parent),
            security.SE_FILE_OBJECT,
            security.DACL_SECURITY_INFORMATION
            | security.PROTECTED_DACL_SECURITY_INFORMATION,
            None,
            None,
            parent_dacl,
            None,
        )
        private._assert_trusted_parent_acl(parent)
        child = private.create_private_directory(
            parent,
            "private-child",
        )
        information = (
            security.OWNER_SECURITY_INFORMATION
            | security.DACL_SECURITY_INFORMATION
        )
        before = (
            security.GetFileSecurity(
                str(child),
                information,
            )
>           .GetSecurityDescriptorBinaryForm()
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
        )
E       AttributeError: 'PySECURITY_DESCRIPTOR' object has no attribute 'GetSecurityDescriptorBinaryForm'. Did you mean '.GetSecurityDescriptorControl' instead of '.GetSecurityDescriptorBinaryForm'?

tests\test_windows_private_directory_validation.py:447: AttributeError
```

Jest to niezgodność dostarczonej asercji z rzeczywistym API pywin32, nie dowód rozbieżności ACL. Nie zmieniono metody porównania, asercji ani implementacji samodzielnie.

## VERDICT

**BLOCKED** — wymagany test integracyjny nie osiąga validatora z powodu niedostępnej metody pywin32. Potrzebna poprawiona instrukcja testowa.

## FULL_DIFFS

### tests/test_windows_private_directory_validation.py

```diff
diff --git a/tests/test_windows_private_directory_validation.py b/tests/test_windows_private_directory_validation.py
index 2638a70..5d3633c 100644
--- a/tests/test_windows_private_directory_validation.py
+++ b/tests/test_windows_private_directory_validation.py
@@ -397,11 +397,40 @@ def test_descriptor_read_failure_is_fail_closed(
 def test_accepts_actually_created_private_directory(
     tmp_path,
     security,
+    principals,
 ):
-    private._assert_trusted_parent_acl(tmp_path)
+    parent = tmp_path / "trusted-parent"
+    parent.mkdir()
+
+    parent_descriptor = _descriptor(
+        security,
+        _sddl(
+            principals["current"],
+            _canonical_aces(principals),
+        ),
+    )
+
+    parent_dacl = (
+        parent_descriptor.GetSecurityDescriptorDacl()
+    )
+
+    assert parent_dacl is not None
+
+    security.SetNamedSecurityInfo(
+        str(parent),
+        security.SE_FILE_OBJECT,
+        security.DACL_SECURITY_INFORMATION
+        | security.PROTECTED_DACL_SECURITY_INFORMATION,
+        None,
+        None,
+        parent_dacl,
+        None,
+    )
+
+    private._assert_trusted_parent_acl(parent)
 
     child = private.create_private_directory(
-        tmp_path,
+        parent,
         "private-child",
     )
 
@@ -411,7 +440,10 @@ def test_accepts_actually_created_private_directory(
     )
 
     before = (
-        security.GetFileSecurity(str(child), information)
+        security.GetFileSecurity(
+            str(child),
+            information,
+        )
         .GetSecurityDescriptorBinaryForm()
     )
 
@@ -420,7 +452,10 @@ def test_accepts_actually_created_private_directory(
     ) == child
 
     after = (
-        security.GetFileSecurity(str(child), information)
+        security.GetFileSecurity(
+            str(child),
+            information,
+        )
         .GetSecurityDescriptorBinaryForm()
     )
 
```
