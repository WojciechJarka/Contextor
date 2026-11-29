# P17-F3-I6-I7-I2-R2 — isolated integration owner

## FILES_CHANGED

- `contextor/core/repository_storage.py` — admission przed rozwiązaniem registry root; prywatny resolver.
- `contextor/core/repository_identity.py` — przekazanie raz ustalonego root do `_find_identity`.
- `tests/conftest.py` — izolacja zwykłych testów na granicy providera.
- `tests/test_repository_storage_admission.py` — dziewięć testów integracyjnych z osobnym tymczasowym ownerem i katalogiem admission.

## TESTS

- Publiczna delegacja: `1 passed`.
- Wcześniej nieizolowany lookup identity: `1 passed`.
- Nowy moduł: `9 passed`.
- Wskazany zestaw regresyjny: `131 passed` (Windows, CPython 3.15.2).
- `git diff --check`: exit 0; wyłącznie ostrzeżenia o przyszłej normalizacji LF/CRLF.

## EVIDENCE

- **CODE_PATH_PROVED:** `repository_registry_root()` wywołuje `_ensure_registry_runtime_admission()` przed `_resolve_repository_registry_root()`; na Windows granica wywołuje rzeczywiste publiczne `ensure_process_registry_admission()`. Test kolejności i test błędu admission przechodzą. Przy błędzie resolver i zapis identity nie są osiągane; test EXCLUSIVE sprawdził brak katalogu registry po odmowie.
- **CONTRACT_PROVED:** Globalna fixture podmienia tylko granicę w `repository_storage`; nie podmienia publicznego API. Istniejący test `test_public_api_delegates_to_process_owner` przechodzi.
- **CONTRACT_PROVED:** W nowym module lokalna fixture zastępuje globalną, kieruje provisioner do `tmp_path`, instaluje osobnego `_ProcessRegistryAdmission` i zawsze wywołuje `owner._close_at_exit()`. Dwa testy z własnym ownerem używają własnego tymczasowego katalogu i również zwalniają go w `finally`. Dziewięć testów przechodzi bez produkcyjnego katalogu admission.
- **CONTRACT_PROVED:** Testy potwierdzają dynamiczny `CONTEXTOR_REGISTRY_DIR`, pojedyncze rozstrzygnięcie root podczas `ensure_repository_identity` i wyłączność admission. Brak zapisu do registry po odmowie EXCLUSIVE potwierdza asercja `not registry_directory.exists()`.
- **DIRECT_EVIDENCE MCP:** Dla pięciu zmienionych symboli `workspace_sync=verified`, rewizja 1636, składnia `0 errors`; źródło modelu odpowiada bieżącym implementacjom. `get_module_context` pokazuje zależność `repository_storage → registry_process_admission`. `get_symbol_call_context` wskazuje jedynego produkcyjnego callera prywatnego resolvera: `repository_registry_root` (zakres intra-module).
- **UNKNOWN:** Testy z niezależnymi procesami potomnymi poza wskazanym zestawem nie dziedziczą pytest fixture; nie certyfikowano ich izolacji ani uruchomionego wcześniej backendu. POSIX ścieżka admission nie była weryfikowana runtime w tych testach.

## FULL_DIFFS

```diff
diff --git a/contextor/core/repository_identity.py b/contextor/core/repository_identity.py
index a069119..c3d8b69 100644
--- a/contextor/core/repository_identity.py
+++ b/contextor/core/repository_identity.py
@@ -85,8 +85,13 @@ def _identity_from_meta(
     )
 
 
-def _find_identity(repo_root: Path) -> tuple[RepositoryIdentity, Path] | None:
-    registry_root = _central_root()
+def _find_identity(
+    repo_root: Path,
+    *,
+    registry_root: Path | None = None,
+) -> tuple[RepositoryIdentity, Path] | None:
+    if registry_root is None:
+        registry_root = _central_root()
     if not registry_root.is_dir():
         return None
     matches = []
@@ -170,7 +175,10 @@ def ensure_repository_identity(
                 raise TimeoutError(f"Timed out creating repository identity for {root}")
             time.sleep(0.02)
     try:
-        found = _find_identity(root)
+        found = _find_identity(
+            root,
+            registry_root=registry_root,
+        )
         if found:
             return found
         repo_id = f"ctx_{uuid.uuid4().hex[:8]}"
diff --git a/contextor/core/repository_storage.py b/contextor/core/repository_storage.py
index 0f260f4..4d3c112 100644
--- a/contextor/core/repository_storage.py
+++ b/contextor/core/repository_storage.py
@@ -6,14 +6,38 @@ import os
 from pathlib import Path
 
 
-def repository_registry_root() -> Path:
-    """Return the central registry without importing higher-level path logic."""
+def _resolve_repository_registry_root() -> Path:
+    """Resolve the configured registry location without admission."""
+
+    configured = os.environ.get(
+        "CONTEXTOR_REGISTRY_DIR", ""
+    ).strip()
 
-    configured = os.environ.get("CONTEXTOR_REGISTRY_DIR", "").strip()
     if configured:
         return Path(configured).expanduser().resolve()
+
     installation_root = Path(__file__).resolve().parents[2]
+
     return installation_root / ".contextor" / "repositories"
 
 
+def _ensure_registry_runtime_admission() -> None:
+    """Establish process admission on supported platforms."""
+
+    if os.name == "nt":
+        from contextor.core.registry_process_admission import (
+            ensure_process_registry_admission,
+        )
+
+        ensure_process_registry_admission()
+
+
+def repository_registry_root() -> Path:
+    """Return the central registry after runtime admission."""
+
+    _ensure_registry_runtime_admission()
+
+    return _resolve_repository_registry_root()
+
+
 __all__ = ["repository_registry_root"]
diff --git a/tests/conftest.py b/tests/conftest.py
index 2da4998..3ca058b 100644
--- a/tests/conftest.py
+++ b/tests/conftest.py
@@ -53,6 +53,19 @@ def isolate_central_registry(tmp_path, monkeypatch):
         monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(tmp_path / "registries"))
 
 
+@pytest.fixture(autouse=True)
+def isolate_registry_process_admission(monkeypatch):
+    """Keep ordinary unit tests outside the real admission domain."""
+
+    from contextor.core import repository_storage
+
+    monkeypatch.setattr(
+        repository_storage,
+        "_ensure_registry_runtime_admission",
+        lambda: None,
+    )
+
+
 @pytest.fixture
 def sample_repo(tmp_path):
     """
diff --git a/tests/test_repository_storage_admission.py b/tests/test_repository_storage_admission.py
new file mode 100644
index 0000000..0d0f99e
--- /dev/null
+++ b/tests/test_repository_storage_admission.py
@@ -0,0 +1,437 @@
+import os
+
+import pytest
+
+from contextor.core import repository_storage
+from contextor.core import repository_identity
+from contextor.core import registry_process_admission
+from contextor.core.registry_admission import (
+    RegistryAdmissionUnavailableError,
+)
+
+
+@pytest.fixture(autouse=True)
+def isolate_registry_process_admission(
+    tmp_path,
+    monkeypatch,
+):
+    """Exercise admission with an isolated process owner."""
+
+    from contextor.core import registry_admission
+
+    directory = tmp_path / "isolated-provider-admission"
+    directory.mkdir()
+
+    monkeypatch.setattr(
+        registry_admission,
+        "provision_registry_admission_directory",
+        lambda: directory,
+    )
+
+    owner = (
+        registry_process_admission
+        ._ProcessRegistryAdmission()
+    )
+
+    monkeypatch.setattr(
+        registry_process_admission,
+        "_process_admission",
+        owner,
+    )
+
+    try:
+        yield
+    finally:
+        owner._close_at_exit()
+
+
+_WINDOWS_ONLY = pytest.mark.skipif(
+    os.name != "nt",
+    reason="Requires Windows admission integration",
+)
+
+
+@_WINDOWS_ONLY
+def test_provider_acquires_before_resolution(
+    monkeypatch,
+    tmp_path,
+):
+    events = []
+    expected = tmp_path / "registry"
+
+    def ensure():
+        events.append("admission")
+
+    def resolve():
+        events.append("resolve")
+        return expected
+
+    monkeypatch.setattr(
+        registry_process_admission,
+        "ensure_process_registry_admission",
+        ensure,
+    )
+
+    monkeypatch.setattr(
+        repository_storage,
+        "_resolve_repository_registry_root",
+        resolve,
+    )
+
+    assert (
+        repository_storage.repository_registry_root()
+        == expected
+    )
+
+    assert events == [
+        "admission",
+        "resolve",
+    ]
+
+
+@_WINDOWS_ONLY
+def test_failed_admission_prevents_resolution(
+    monkeypatch,
+):
+    error = RegistryAdmissionUnavailableError(
+        "Migration is active"
+    )
+
+    def ensure():
+        raise error
+
+    def unexpected_resolution():
+        pytest.fail(
+            "Root resolved after admission failure"
+        )
+
+    monkeypatch.setattr(
+        registry_process_admission,
+        "ensure_process_registry_admission",
+        ensure,
+    )
+
+    monkeypatch.setattr(
+        repository_storage,
+        "_resolve_repository_registry_root",
+        unexpected_resolution,
+    )
+
+    with pytest.raises(
+        RegistryAdmissionUnavailableError
+    ) as exc_info:
+        repository_storage.repository_registry_root()
+
+    assert exc_info.value is error
+
+
+def test_private_resolver_does_not_acquire_admission(
+    monkeypatch,
+    tmp_path,
+):
+    expected = tmp_path / "registry"
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(expected),
+    )
+
+    def unexpected_admission():
+        pytest.fail(
+            "Location-only resolution acquired admission"
+        )
+
+    monkeypatch.setattr(
+        registry_process_admission,
+        "ensure_process_registry_admission",
+        unexpected_admission,
+    )
+
+    assert (
+        repository_storage
+        ._resolve_repository_registry_root()
+        == expected.resolve()
+    )
+
+    assert not expected.exists()
+
+
+def test_provider_preserves_dynamic_configuration(
+    monkeypatch,
+    tmp_path,
+):
+    first = tmp_path / "first"
+    second = tmp_path / "second"
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(first),
+    )
+
+    assert (
+        repository_storage.repository_registry_root()
+        == first.resolve()
+    )
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(second),
+    )
+
+    assert (
+        repository_storage.repository_registry_root()
+        == second.resolve()
+    )
+
+    assert not first.exists()
+    assert not second.exists()
+
+
+def test_resolver_preserves_default_location(
+    monkeypatch,
+):
+    from pathlib import Path
+
+    monkeypatch.delenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        raising=False,
+    )
+
+    expected = (
+        Path(repository_storage.__file__)
+        .resolve()
+        .parents[2]
+        / ".contextor"
+        / "repositories"
+    )
+
+    assert (
+        repository_storage
+        ._resolve_repository_registry_root()
+        == expected
+    )
+
+
+def test_identity_creation_resolves_root_once(
+    monkeypatch,
+    tmp_path,
+):
+    repo = tmp_path / "repository"
+    repo.mkdir()
+
+    first = tmp_path / "first"
+    second = tmp_path / "second"
+
+    calls = []
+
+    def resolve():
+        calls.append("resolve")
+
+        if len(calls) == 1:
+            return first
+
+        return second
+
+    monkeypatch.setattr(
+        repository_identity,
+        "_central_root",
+        resolve,
+    )
+
+    identity, directory = (
+        repository_identity.ensure_repository_identity(
+            repo
+        )
+    )
+
+    assert calls == ["resolve"]
+    assert directory.parent == first
+    assert (directory / "repo.meta.json").is_file()
+    assert identity.root_path == str(repo.resolve())
+    assert not second.exists()
+
+
+def test_existing_identity_lookup_uses_selected_root(
+    monkeypatch,
+    tmp_path,
+):
+    repo = tmp_path / "repository"
+    repo.mkdir()
+
+    first = tmp_path / "first"
+    second = tmp_path / "second"
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(first),
+    )
+
+    original_identity, original_directory = (
+        repository_identity.ensure_repository_identity(
+            repo
+        )
+    )
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(second),
+    )
+
+    other_identity, other_directory = (
+        repository_identity.ensure_repository_identity(
+            repo
+        )
+    )
+
+    assert original_identity != other_identity
+    assert original_directory != other_directory
+
+    calls = []
+
+    def resolve():
+        calls.append("resolve")
+
+        if len(calls) == 1:
+            return first
+
+        return second
+
+    monkeypatch.setattr(
+        repository_identity,
+        "_central_root",
+        resolve,
+    )
+
+    identity, directory = (
+        repository_identity.ensure_repository_identity(
+            repo
+        )
+    )
+
+    assert calls == ["resolve"]
+    assert identity == original_identity
+    assert directory == original_directory
+
+
+@_WINDOWS_ONLY
+def test_real_process_owner_protects_provider(
+    monkeypatch,
+    tmp_path,
+):
+    from contextor.core import registry_admission
+
+    admission_directory = tmp_path / "admission"
+    admission_directory.mkdir()
+
+    registry_directory = tmp_path / "registry"
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(registry_directory),
+    )
+
+    monkeypatch.setattr(
+        registry_admission,
+        "provision_registry_admission_directory",
+        lambda: admission_directory,
+    )
+
+    owner = (
+        registry_process_admission
+        ._ProcessRegistryAdmission()
+    )
+
+    monkeypatch.setattr(
+        registry_process_admission,
+        "ensure_process_registry_admission",
+        owner.ensure,
+    )
+
+    try:
+        assert (
+            repository_storage.repository_registry_root()
+            == registry_directory.resolve()
+        )
+
+        with pytest.raises(
+            RegistryAdmissionUnavailableError
+        ):
+            with registry_admission.registry_migration_admission():
+                pytest.fail(
+                    "Migration admitted during runtime"
+                )
+
+        assert (
+            repository_storage.repository_registry_root()
+            == registry_directory.resolve()
+        )
+
+        assert not registry_directory.exists()
+
+    finally:
+        owner._close_at_exit()
+
+    with registry_admission.registry_migration_admission():
+        pass
+
+
+@_WINDOWS_ONLY
+def test_exclusive_blocks_identity_creation(
+    monkeypatch,
+    tmp_path,
+):
+    from contextor.core import registry_admission
+
+    admission_directory = tmp_path / "admission"
+    admission_directory.mkdir()
+
+    registry_directory = tmp_path / "registry"
+
+    repo = tmp_path / "repository"
+    repo.mkdir()
+
+    monkeypatch.setenv(
+        "CONTEXTOR_REGISTRY_DIR",
+        str(registry_directory),
+    )
+
+    monkeypatch.setattr(
+        registry_admission,
+        "provision_registry_admission_directory",
+        lambda: admission_directory,
+    )
+
+    owner = (
+        registry_process_admission
+        ._ProcessRegistryAdmission()
+    )
+
+    monkeypatch.setattr(
+        registry_process_admission,
+        "ensure_process_registry_admission",
+        owner.ensure,
+    )
+
+    try:
+        with registry_admission.registry_migration_admission():
+            with pytest.raises(
+                RegistryAdmissionUnavailableError
+            ):
+                repository_identity.ensure_repository_identity(
+                    repo
+                )
+
+            assert not registry_directory.exists()
+
+        identity, directory = (
+            repository_identity.ensure_repository_identity(
+                repo
+            )
+        )
+
+        assert identity.root_path == str(repo.resolve())
+        assert directory.parent == registry_directory
+        assert (directory / "repo.meta.json").is_file()
+
+    finally:
+        owner._close_at_exit()
```

## VERDICT

**PASS** — zakres I7-I2-R2 zrealizowany i zweryfikowany wskazanymi testami oraz celowaną kontrolą MCP. PASS dotyczy tego patcha, nie restartu ani adopcji kodu przez aktywny backend.
