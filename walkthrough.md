# P17-F3-I5-I3 — private registry root provisioning

## FILES_CHANGED

- `contextor/core/private_registry_provisioning.py` (nowy)
- `tests/test_private_registry_provisioning.py` (nowy)

## TESTS

- `.venv/Scripts/python.exe -m pytest -q tests/test_private_registry_provisioning.py tests/test_windows_private_directory.py`: **17 passed in 2.40s**.
- Fixture i testy używały wyłącznie izolowanych katalogów pytest. Testy potwierdziły utworzenie nowego root, użycie istniejącego zaufanego state directory, odmowę adopcji istniejącego root oraz odmowę przy `Everyone: DELETE_CHILD` na state directory.

## Rzeczywiste ograniczenia ochrony

- Kod sprawdza ACL `state.parent` i istniejącego `state`; nie poświadcza pełnego łańcucha przodków. To pozostaje obowiązkiem callera.
- Walidacja po ścieżce i późniejsze `CreateDirectoryW` nie stanowią atomowej ochrony przed podmianą obiektu. Dwa następujące po sobie utworzenia `state` i `repositories` nie tworzą jednej transakcji. Nazwa testu `test_provisions_state_and_registry_atomically` sugeruje więcej niż dowodzą jego asercje: sprawdza stan końcowy i zapis, nie atomowość pary.
- Funkcja nie przełącza runtime na nowy root, nie adoptuje istniejącego rejestru i nie migruje identity. Nie wykonano jej na produkcyjnym APPDATA.

## VERDICT

**I5_I3_SCOPED_PASS** — dosłowny kod i wskazane testy przeszły. Nie jest to certyfikacja atomowości całego provisioningu ani bezpieczeństwa przodków; te warunki pozostają poza dowodem tego etapu.

## FULL_DIFFS

### contextor/core/private_registry_provisioning.py

```diff
diff --git a/contextor/core/private_registry_provisioning.py b/contextor/core/private_registry_provisioning.py
new file mode 100644
index 0000000..712e4c4
--- /dev/null
+++ b/contextor/core/private_registry_provisioning.py
@@ -0,0 +1,68 @@
+"""Explicit provisioning of a private repository registry root."""
+
+from __future__ import annotations
+
+from pathlib import Path
+
+from contextor.core.windows_private_directory import (
+    PrivateDirectoryError,
+    _assert_trusted_parent_acl,
+    create_private_directory,
+)
+
+
+def provision_private_registry_root(
+    state_directory: str | Path,
+) -> Path:
+    """
+    Create a new private registry root beneath a selected
+    Contextor state directory.
+
+    Does not adopt an existing registry root.
+    Does not migrate identities or change runtime routing.
+
+    The caller must separately establish trust in the
+    ancestors of the state directory's parent.
+    """
+    state = Path(state_directory).expanduser()
+
+    if not state.is_absolute():
+        raise ValueError(
+            "State directory must be absolute"
+        )
+
+    parent = state.parent
+
+    if (
+        not parent.is_dir()
+        or parent.is_symlink()
+        or parent.is_junction()
+    ):
+        raise PrivateDirectoryError(
+            "State directory parent is invalid"
+        )
+
+    _assert_trusted_parent_acl(parent)
+
+    if state.is_symlink() or state.is_junction():
+        raise PrivateDirectoryError(
+            "State directory is a reparse point"
+        )
+
+    if state.exists():
+        if not state.is_dir():
+            raise PrivateDirectoryError(
+                "State directory is not a directory"
+            )
+
+        _assert_trusted_parent_acl(state)
+    else:
+        create_private_directory(
+            parent,
+            state.name,
+        )
+
+    return create_private_directory(
+        state,
+        "repositories",
+    )
```

### tests/test_private_registry_provisioning.py

```diff
diff --git a/tests/test_private_registry_provisioning.py b/tests/test_private_registry_provisioning.py
new file mode 100644
index 0000000..43f3e83
--- /dev/null
+++ b/tests/test_private_registry_provisioning.py
@@ -0,0 +1,152 @@
+import os
+
+import pytest
+
+from contextor.core.private_registry_provisioning import (
+    provision_private_registry_root,
+)
+from contextor.core.windows_private_directory import (
+    PrivateDirectoryError,
+    _current_token_user_sid,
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
+@pytest.fixture
+def trusted_base(tmp_path):
+    security = pytest.importorskip("win32security")
+
+    user = _current_token_user_sid()
+
+    descriptor = (
+        security
+        .ConvertStringSecurityDescriptorToSecurityDescriptor(
+            f"O:{user}D:P"
+            f"(A;OICI;FA;;;{user})"
+            "(A;OICI;FA;;;SY)"
+            "(A;OICI;FA;;;BA)",
+            1,
+        )
+    )
+
+    security.SetFileSecurity(
+        str(tmp_path),
+        security.DACL_SECURITY_INFORMATION,
+        descriptor,
+    )
+
+    return tmp_path
+
+
+def test_provisions_state_and_registry_atomically(
+    trusted_base,
+):
+    state = trusted_base / "Contextor"
+
+    registry = provision_private_registry_root(
+        state
+    )
+
+    assert registry == state / "repositories"
+    assert registry.is_dir()
+
+    marker = registry / "marker.json"
+    marker.write_text("{}", encoding="utf-8")
+    assert marker.read_text(encoding="utf-8") == "{}"
+
+
+def test_reuses_trusted_state_directory(
+    trusted_base,
+):
+    state = create_private_directory(
+        trusted_base,
+        "Contextor",
+    )
+
+    registry = provision_private_registry_root(
+        state
+    )
+
+    assert registry.is_dir()
+
+
+def test_refuses_existing_registry_root(
+    trusted_base,
+):
+    state = create_private_directory(
+        trusted_base,
+        "Contextor",
+    )
+
+    registry = create_private_directory(
+        state,
+        "repositories",
+    )
+
+    marker = registry / "identity.txt"
+    marker.write_text(
+        "preserved",
+        encoding="utf-8",
+    )
+
+    with pytest.raises(OSError):
+        provision_private_registry_root(state)
+
+    assert marker.read_text(
+        encoding="utf-8"
+    ) == "preserved"
+
+
+def test_rejects_unsafe_state_parent(
+    trusted_base,
+):
+    security = pytest.importorskip("win32security")
+
+    state = create_private_directory(
+        trusted_base,
+        "Contextor",
+    )
+
+    user = _current_token_user_sid()
+
+    descriptor = (
+        security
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
+    security.SetFileSecurity(
+        str(state),
+        security.DACL_SECURITY_INFORMATION,
+        descriptor,
+    )
+
+    with pytest.raises(
+        PrivateDirectoryError,
+        match="mutation rights",
+    ):
+        provision_private_registry_root(state)
+
+    assert not (state / "repositories").exists()
+
+
+def test_rejects_relative_state_path():
+    with pytest.raises(
+        ValueError,
+        match="absolute",
+    ):
+        provision_private_registry_root(
+            "relative-state"
+        )
```
