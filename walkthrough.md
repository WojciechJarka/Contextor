# P17-F3-CLEAN-I1-R2 — explicit fresh registry reset

## VERDICT

**PASS** dla wskazanej implementacji i izolowanych testów. Produkcyjny legacy registry pozostaje obecny; domyślne uruchomienie na Windows odmówi do czasu jawnego resetu wykonanego przez operatora. Nie usuwano danych.

## FILES_CHANGED

- `contextor/core/repository_storage.py`
- `tests/test_private_default_registry_root.py`

## TEST_RESULTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_private_default_registry_root.py tests/test_windows_private_directory.py`: **19 passed**.
- Testy używały izolowanego profilu i podmienionej ścieżki legacy. Nie uruchomiono produkcyjnego Contextora, migracji ani FULL scan.

## CONTRACT_PROVED / LIMITS

- Oba providery bez override wskazują tę samą ścieżkę z profilu tokenu. Brak starego registry pozwala utworzyć prywatny katalog; istniejący katalog jest walidowany. Obecność starego katalogu blokuje oba providery przed utworzeniem nowego.
- `CONTEXTOR_STATE_DIR` nie wpływa na ścieżkę domyślną. Jawny `CONTEXTOR_REGISTRY_DIR` zachowuje pierwszeństwo. Samo rozwiązanie lokalizacji nie przydziela repo_id.
- Obecność produkcyjnego legacy root została potwierdzona w D4-R1; jego aktualnego stanu nie odczytywano w tym zadaniu. Nie weryfikowano adopcji przez aktywny runtime.

## FULL_DIFFS

```diff
diff --git a/contextor/core/repository_storage.py b/contextor/core/repository_storage.py
index 6d14a90..4ab0c60 100644
--- a/contextor/core/repository_storage.py
+++ b/contextor/core/repository_storage.py
@@ -6,6 +6,9 @@ import os
 from pathlib import Path
 
 
+PRIVATE_REGISTRY_DIRECTORY_NAME = ".contextor-registry"
+
+
 def _configured_registry_root() -> Path | None:
@@ -19,30 +22,87 @@ def _configured_registry_root() -> Path | None:
     return Path(configured).expanduser()
 
 
+def _default_windows_registry_path() -> Path:
+    """Resolve the default registry using the process token."""
+    from contextor.core.windows_user_profile import (
+        current_windows_user_profile,
+    )
+
+    return (
+        current_windows_user_profile()
+        / PRIVATE_REGISTRY_DIRECTORY_NAME
+    )
+
+
+def _legacy_installation_registry_path() -> Path:
+    """Return the former installation-scoped registry path."""
+    return (
+        Path(__file__).absolute().parents[2]
+        / ".contextor"
+        / "repositories"
+    )
+
+
+def _assert_legacy_registry_reset() -> None:
+    """Require removal of the old registry before fresh initialization."""
+    if _legacy_installation_registry_path().exists():
+        raise RuntimeError(
+            "Legacy installation registry still exists; "
+            "explicit fresh reset requires its removal"
+        )
+
+
+def _ensure_default_windows_registry_root() -> Path:
+    """Create or validate the private default registry."""
+    from contextor.core.windows_private_directory import (
+        create_private_directory,
+        validate_private_directory,
+    )
+
+    _assert_legacy_registry_reset()
+
+    directory = _default_windows_registry_path()
+
+    try:
+        create_private_directory(
+            directory.parent,
+            directory.name,
+            allow_system_owner=True,
+        )
+    except OSError as exc:
+        if getattr(exc, "winerror", None) != 183:
+            raise
+
+    return validate_private_directory(directory)
+
+
 def _registry_root_before_resolution() -> Path:
-    """Preserve path components for migration validation."""
+    """Resolve the registry path without creating storage."""
 
     configured = _configured_registry_root()
 
     if configured is not None:
         return configured.absolute()
 
-    installation_root = Path(__file__).absolute().parents[2]
+    if os.name == "nt":
+        _assert_legacy_registry_reset()
+        return _default_windows_registry_path()
 
-    return installation_root / ".contextor" / "repositories"
+    return _legacy_installation_registry_path()
 
 
 def _resolve_repository_registry_root() -> Path:
-    """Resolve the configured registry location without admission."""
+    """Resolve the configured or default registry root."""
 
     configured = _configured_registry_root()
 
     if configured is not None:
         return configured.resolve()
 
-    installation_root = Path(__file__).resolve().parents[2]
+    if os.name == "nt":
+        return _ensure_default_windows_registry_root()
 
-    return installation_root / ".contextor" / "repositories"
+    return _legacy_installation_registry_path()
 
 
 def _ensure_registry_runtime_admission() -> None:
```

```diff
diff --git a/tests/test_private_default_registry_root.py b/tests/test_private_default_registry_root.py
new file mode 100644
--- /dev/null
+++ b/tests/test_private_default_registry_root.py
@@ -0,0 +1,177 @@
+import os
+
+import pytest
+
+from contextor.core import repository_storage as storage
+from contextor.core import windows_user_profile
+from contextor.core import windows_private_directory as private
+
+
+pytestmark = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Requires native Windows ACL",
+)
+
+
+@pytest.fixture
+def isolated_profile(tmp_path, monkeypatch):
+    security = pytest.importorskip("win32security")
+
+    user = private._current_token_user_sid()
+
+    descriptor = (
+        security
+        .ConvertStringSecurityDescriptorToSecurityDescriptor(
+            private._private_directory_sddl(user),
+            security.SDDL_REVISION_1,
+        )
+    )
+
+    security.SetNamedSecurityInfo(
+        str(tmp_path),
+        security.SE_FILE_OBJECT,
+        security.DACL_SECURITY_INFORMATION
+        | security.PROTECTED_DACL_SECURITY_INFORMATION,
+        None,
+        None,
+        descriptor.GetSecurityDescriptorDacl(),
+        None,
+    )
+
+    monkeypatch.setattr(
+        windows_user_profile,
+        "current_windows_user_profile",
+        lambda: tmp_path,
+    )
+
+    monkeypatch.setattr(
+        storage,
+        "_legacy_installation_registry_path",
+        lambda: tmp_path / "legacy" / "repositories",
+    )
+
+    monkeypatch.delenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        raising=False,
+    )
+
+    return tmp_path
+
+
+def test_fresh_default_creates_private_registry(
+    isolated_profile,
+):
+    expected = (
+        isolated_profile
+        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
+    )
+
+    assert storage._registry_root_before_resolution() == expected
+    assert not expected.exists()
+
+    result = storage._resolve_repository_registry_root()
+
+    assert result == expected
+    assert private.validate_private_directory(result) == result
+
+
+def test_existing_private_registry_is_reused(
+    isolated_profile,
+):
+    first = storage._resolve_repository_registry_root()
+
+    marker = first / "marker.json"
+    marker.write_bytes(b"preserved")
+
+    second = storage._resolve_repository_registry_root()
+
+    assert second == first
+    assert marker.read_bytes() == b"preserved"
+
+
+def test_invalid_private_registry_is_rejected(
+    isolated_profile,
+):
+    target = (
+        isolated_profile
+        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
+    )
+    target.mkdir()
+
+    with pytest.raises(private.PrivateDirectoryError):
+        storage._resolve_repository_registry_root()
+
+
+def test_existing_legacy_registry_blocks_fresh_reset(
+    isolated_profile,
+):
+    legacy = (
+        storage._legacy_installation_registry_path()
+    )
+    legacy.mkdir(parents=True)
+    (legacy / "repo.meta.json").write_bytes(b"preserved")
+
+    with pytest.raises(RuntimeError, match="Legacy installation registry"):
+        storage._resolve_repository_registry_root()
+
+    with pytest.raises(RuntimeError, match="Legacy installation registry"):
+        storage._registry_root_before_resolution()
+
+    assert (legacy / "repo.meta.json").read_bytes() == b"preserved"
+
+    assert not (
+        isolated_profile
+        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
+    ).exists()
+
+
+def test_state_override_does_not_change_default_registry(
+    isolated_profile,
+    monkeypatch,
+):
+    monkeypatch.setenv(
+        "CONTEXTOR_STATE_DIR",
+        str(isolated_profile / "different-state"),
+    )
+
+    expected = (
+        isolated_profile
+        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
+    )
+
+    assert storage._registry_root_before_resolution() == expected
+    assert storage._resolve_repository_registry_root() == expected
+
+
+def test_explicit_registry_override_remains_supported(
+    isolated_profile,
+    monkeypatch,
+):
+    configured = isolated_profile / "custom-registry"
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(configured),
+    )
+
+    assert (
+        storage._registry_root_before_resolution()
+        == configured.absolute()
+    )
+    assert (
+        storage._resolve_repository_registry_root()
+        == configured.resolve()
+    )
+
+    assert not configured.exists()
+
+
+def test_public_provider_uses_fresh_private_registry(
+    isolated_profile,
+    monkeypatch,
+):
+    monkeypatch.setattr(
+        storage,
+        "_ensure_registry_runtime_admission",
+        lambda: None,
+    )
+    monkeypatch.setattr(
+        storage,
+        "_published_registry_root",
+        lambda: None,
+    )
+
+    expected = (
+        isolated_profile
+        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
+    )
+
+    assert storage.repository_registry_root() == expected
+    assert private.validate_private_directory(expected) == expected
```
