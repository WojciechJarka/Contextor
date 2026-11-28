# P17-F3-I6-I4 — Windows system profile provider

## FILES_CHANGED

- `contextor/core/windows_user_profile.py` — nowy provider profilu z tokenu bieżącego procesu i `GetUserProfileDirectoryW`, bez fallbacków środowiskowych i bez zależności od registry.
- `tests/test_windows_user_profile.py` — 13 celowanych testów systemowego profilu i izolacji środowiska.
- `walkthrough.md` — raport.

## TESTS

- `.\.venv\Scripts\python.exe -m pytest -x -q tests/test_windows_user_profile.py`: **13 passed in 2.65s**.
- Wskazany zestaw regresyjny: **84 passed in 8.81s**.
- **RUNTIME_VERIFIED:** Dziewięć pojedynczych override nie zmieniło wyniku `current_windows_user_profile()`; test potomnego procesu ze wszystkimi override potwierdził tę samą ścieżkę profilu i ten sam SID tokenu. Wszystkie wartości override pochodziły z `tmp_path`; żadna ścieżka nie została utworzona.
- **CODE_PATH_PROVED:** Provider otwiera token procesu z `TOKEN_QUERY`, ustala rozmiar bufora przez API, ponawia odczyt przy powiększeniu bufora, zamyka token w `finally`, odrzuca pustą/względną/nieistniejącą ścieżkę. Nie cache’uje wyniku, nie tworzy katalogów i nie używa zmiennych środowiskowych. Test `non-Windows` symuluje tylko dispatch; nie jest testem runtime POSIX.

## Kontrola MCP

- Pierwszy odczyt nowego modułu: brak w grafie, `workspace_sync=unverified`. Celowana `analyze_single_file` dla tego jednego pliku zakończyła się sukcesem.
- Po analizie `get_module_context` i `get_symbol_implementation(current_windows_user_profile)`: `workspace_sync=verified`, `canonical_state=fresh`, rewizja **1626**, `syntax_errors=0`; pełna implementacja i sygnatura `def current_windows_user_profile() -> Path` zgodne ze źródłem.
- Graf modułu wykazuje zero wychodzących zależności repozytoryjnych; importy `ctypes`, `os` i `pathlib` są w źródle. Brak zależności od `windows_private_directory` i registry w nowym pliku.

## Ograniczenia i UNKNOWN

- PASS dotyczy wyłącznie providera na badanym Windows/CPython 3.15.2. Nie weryfikowano runtime POSIX, innych sesji/tokenów, chwilowo niedostępnego profilu ani zmiany położenia profilu przez system.
- Provider nie dowodzi ACL ani zaufania do przodków i nie wyznacza jeszcze pliku admission. Nie uruchomiono usług ani migracji.

## VERDICT

**PASS** — systemowy provider profilu spełnia wskazany kontrakt w testowanym zakresie.

## FULL_DIFFS

### contextor/core/windows_user_profile.py

```diff
diff --git a/contextor/core/windows_user_profile.py b/contextor/core/windows_user_profile.py
new file mode 100644
index 0000000..a77591a
--- /dev/null
+++ b/contextor/core/windows_user_profile.py
@@ -0,0 +1,161 @@
+
+"""Resolve the current Windows process user's system profile."""
+
+from __future__ import annotations
+
+import ctypes
+import os
+from ctypes import wintypes
+from pathlib import Path
+
+
+class WindowsUserProfileError(OSError):
+    """The system user profile could not be established."""
+
+
+def current_windows_user_profile() -> Path:
+    """Return the existing profile directory of the process token.
+
+    Environment variables and Contextor path overrides are
+    not used. This function does not establish directory
+    security or authorize use of the profile for storage.
+    """
+    if os.name != "nt":
+        raise WindowsUserProfileError(
+            "Windows user profile requires Windows"
+        )
+
+    TOKEN_QUERY = 0x0008
+    ERROR_INSUFFICIENT_BUFFER = 122
+
+    advapi = ctypes.WinDLL(
+        "advapi32",
+        use_last_error=True,
+    )
+
+    kernel = ctypes.WinDLL(
+        "kernel32",
+        use_last_error=True,
+    )
+
+    userenv = ctypes.WinDLL(
+        "userenv",
+        use_last_error=True,
+    )
+
+    kernel.GetCurrentProcess.argtypes = []
+    kernel.GetCurrentProcess.restype = wintypes.HANDLE
+
+    advapi.OpenProcessToken.argtypes = [
+        wintypes.HANDLE,
+        wintypes.DWORD,
+        ctypes.POINTER(wintypes.HANDLE),
+    ]
+    advapi.OpenProcessToken.restype = wintypes.BOOL
+
+    kernel.CloseHandle.argtypes = [
+        wintypes.HANDLE,
+    ]
+    kernel.CloseHandle.restype = wintypes.BOOL
+
+    get_profile = userenv.GetUserProfileDirectoryW
+
+    get_profile.argtypes = [
+        wintypes.HANDLE,
+        wintypes.LPWSTR,
+        ctypes.POINTER(wintypes.DWORD),
+    ]
+    get_profile.restype = wintypes.BOOL
+
+    token = wintypes.HANDLE()
+
+    if not advapi.OpenProcessToken(
+        kernel.GetCurrentProcess(),
+        TOKEN_QUERY,
+        ctypes.byref(token),
+    ):
+        raise WindowsUserProfileError(
+            "Cannot open the current process token"
+        ) from ctypes.WinError(
+            ctypes.get_last_error()
+        )
+
+    try:
+        required = wintypes.DWORD()
+
+        ctypes.set_last_error(0)
+
+        succeeded = get_profile(
+            token,
+            None,
+            ctypes.byref(required),
+        )
+
+        error = ctypes.get_last_error()
+
+        if (
+            succeeded
+            or error != ERROR_INSUFFICIENT_BUFFER
+            or required.value == 0
+        ):
+            raise WindowsUserProfileError(
+                "Cannot determine system profile buffer size"
+            ) from ctypes.WinError(error)
+
+        while True:
+            capacity = required.value
+
+            buffer = ctypes.create_unicode_buffer(
+                capacity
+            )
+
+            if get_profile(
+                token,
+                buffer,
+                ctypes.byref(required),
+            ):
+                break
+
+            error = ctypes.get_last_error()
+
+            if (
+                error != ERROR_INSUFFICIENT_BUFFER
+                or required.value <= capacity
+            ):
+                raise WindowsUserProfileError(
+                    "Cannot retrieve system user profile"
+                ) from ctypes.WinError(error)
+
+        if not buffer.value:
+            raise WindowsUserProfileError(
+                "System user profile path is empty"
+            )
+
+        profile = Path(buffer.value)
+
+        if not profile.is_absolute():
+            raise WindowsUserProfileError(
+                "System user profile path is not absolute"
+            )
+
+        if not profile.is_dir():
+            raise WindowsUserProfileError(
+                "System user profile is not an existing directory"
+            )
+
+        return profile
+
+    finally:
+        if not kernel.CloseHandle(token):
+            raise WindowsUserProfileError(
+                "Cannot close the current process token"
+            ) from ctypes.WinError(
+                ctypes.get_last_error()
+            )
+
+
+__all__ = [
+    "WindowsUserProfileError",
+    "current_windows_user_profile",
+]
+
```

### tests/test_windows_user_profile.py

```diff
diff --git a/tests/test_windows_user_profile.py b/tests/test_windows_user_profile.py
new file mode 100644
index 0000000..dfe8e02
--- /dev/null
+++ b/tests/test_windows_user_profile.py
@@ -0,0 +1,159 @@
+
+import json
+import os
+import subprocess
+import sys
+from pathlib import Path
+
+import pytest
+
+from contextor.core.windows_user_profile import (
+    WindowsUserProfileError,
+    current_windows_user_profile,
+)
+
+
+_ENVIRONMENT_OVERRIDES = (
+    "CONTEXTOR_STATE_DIR",
+    "CONTEXTOR_REGISTRY_DIR",
+    "APPDATA",
+    "LOCALAPPDATA",
+    "USERPROFILE",
+    "HOME",
+    "HOMEDRIVE",
+    "HOMEPATH",
+    "XDG_CONFIG_HOME",
+)
+
+
+_WINDOWS_ONLY = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Requires native Windows profile API",
+)
+
+
+def test_non_windows_fails_closed(monkeypatch):
+    from contextor.core import windows_user_profile
+
+    monkeypatch.setattr(
+        windows_user_profile.os,
+        "name",
+        "posix",
+    )
+
+    with pytest.raises(
+        WindowsUserProfileError,
+        match="requires Windows",
+    ):
+        current_windows_user_profile()
+
+
+@_WINDOWS_ONLY
+def test_returns_existing_absolute_directory():
+    profile = current_windows_user_profile()
+
+    assert isinstance(profile, Path)
+    assert profile.is_absolute()
+    assert profile.is_dir()
+
+
+@_WINDOWS_ONLY
+def test_repeated_resolution_returns_same_profile():
+    first = current_windows_user_profile()
+    second = current_windows_user_profile()
+
+    assert first == second
+
+
+@_WINDOWS_ONLY
+@pytest.mark.parametrize(
+    "variable",
+    _ENVIRONMENT_OVERRIDES,
+)
+def test_independent_of_environment_override(
+    tmp_path,
+    monkeypatch,
+    variable,
+):
+    expected = current_windows_user_profile()
+
+    override = tmp_path / variable.lower()
+
+    monkeypatch.setenv(
+        variable,
+        str(override),
+    )
+
+    assert current_windows_user_profile() == expected
+    assert not override.exists()
+
+
+def _read_child_profile(environment):
+    program = """
+import json
+
+from contextor.core.windows_private_directory import (
+    _current_token_user_sid,
+)
+from contextor.core.windows_user_profile import (
+    current_windows_user_profile,
+)
+
+print(json.dumps({
+    "sid": _current_token_user_sid(),
+    "profile": str(current_windows_user_profile()),
+}))
+"""
+
+    completed = subprocess.run(
+        [
+            sys.executable,
+            "-B",
+            "-c",
+            program,
+        ],
+        env=environment,
+        capture_output=True,
+        text=True,
+        check=True,
+        timeout=30,
+    )
+
+    return json.loads(completed.stdout)
+
+
+@_WINDOWS_ONLY
+def test_cross_process_profile_independent_of_environment(
+    tmp_path,
+):
+    from contextor.core.windows_private_directory import (
+        _current_token_user_sid,
+    )
+
+    expected_sid = _current_token_user_sid()
+    expected_profile = current_windows_user_profile()
+
+    environment = os.environ.copy()
+
+    overrides = {
+        variable: str(
+            tmp_path / variable.lower()
+        )
+        for variable in _ENVIRONMENT_OVERRIDES
+    }
+
+    environment.update(overrides)
+
+    result = _read_child_profile(environment)
+
+    assert result["sid"] == expected_sid
+
+    assert Path(
+        result["profile"]
+    ) == expected_profile
+
+    assert all(
+        not Path(value).exists()
+        for value in overrides.values()
+    )
+
```
