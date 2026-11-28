# P17-F3-I5-I1-R2 — fix SID comparison

## FILES_CHANGED

- `tests/test_windows_private_directory.py`

## TESTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_windows_private_directory.py`: **10 passed in 0.78s**.
- Test potwierdził zgodność owner SID z bieżącym tokenem, flagę `SE_DACL_PROTECTED` i dokładnie trzy ACE.

## VERDICT

**I5_I1_R2_PASS** — wskazana zamiana porównania SID działa; mechanizm produkcyjny nie został zmieniony. Bieżący diff testu obejmuje tylko zmianę R2.

## FULL_DIFFS

### tests/test_windows_private_directory.py

```diff
diff --git a/tests/test_windows_private_directory.py b/tests/test_windows_private_directory.py
index 0b1a1e0..48ee7e4 100644
--- a/tests/test_windows_private_directory.py
+++ b/tests/test_windows_private_directory.py
@@ -86,9 +86,10 @@ def test_created_directory_has_protected_dacl(tmp_path):
         win32security.TokenUser,
     )[0]
 
-    assert win32security.EqualSid(
-        descriptor.GetSecurityDescriptorOwner(),
-        current_user,
+    assert win32security.ConvertSidToStringSid(
+        descriptor.GetSecurityDescriptorOwner()
+    ) == win32security.ConvertSidToStringSid(
+        current_user
     )
 
     control, _ = descriptor.GetSecurityDescriptorControl()
```
