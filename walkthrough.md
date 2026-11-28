# P17-F3-I5-I1-R1 — fix pywin32 test contract

## FILES_CHANGED

- `tests/test_windows_private_directory.py`

## TESTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_windows_private_directory.py`: **9 passed, 1 failed**.
- Nowy dokładny błąd: `tests/test_windows_private_directory.py:89`, `AttributeError: module 'win32security' has no attribute 'EqualSid'`, w asercji `assert win32security.EqualSid(descriptor.GetSecurityDescriptorOwner(), current_user)`.
- `git diff --check`: bez błędów whitespace; Git wypisał ostrzeżenie o przyszłej konwersji LF/CRLF.

## VERDICT

**BLOCKED_TEST_CONTRACT** — poprawka `GetCurrentProcess` zadziałała i test doszedł do sprawdzenia ownera, lecz specyfikacja testu używa kolejnego nieistniejącego API `win32security.EqualSid`. Warunek STOP zabrania dalszych zmian asercji. Nie zmieniono mechanizmu produkcyjnego. Wymagane 10 PASS oraz asercje owner/protected DACL/trzy ACE nie zostały uzyskane.

## FULL_DIFFS

### tests/test_windows_private_directory.py

```diff
diff --git a/tests/test_windows_private_directory.py b/tests/test_windows_private_directory.py
index b37b0a3..0b1a1e0 100644
--- a/tests/test_windows_private_directory.py
+++ b/tests/test_windows_private_directory.py
@@ -61,6 +61,7 @@ def test_invalid_directory_names_are_rejected(
 
 def test_created_directory_has_protected_dacl(tmp_path):
     win32security = pytest.importorskip("win32security")
+    win32api = pytest.importorskip("win32api")
 
     target = create_private_directory(
         tmp_path, "private-registry"
@@ -76,7 +77,7 @@ def test_created_directory_has_protected_dacl(tmp_path):
     )
 
     token = win32security.OpenProcessToken(
-        win32security.GetCurrentProcess(),
+        win32api.GetCurrentProcess(),
         win32security.TOKEN_QUERY,
     )
 
```
