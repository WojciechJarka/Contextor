# MCP-15-I5 — PROTECTED RUNTIME STORAGE

## STORAGE_RESOLUTION

- CODE_PATH_PROVED: `windows_private_storage.private_resource_directory` waliduje istniejący prywatny storage i tworzy albo waliduje wskazany katalog przez dotychczasowe `ensure_private_directory`; nie wprowadza nowej polityki ACL.
- CODE_PATH_PROVED: publiczne `app_cache_dir`, `runtime_logs_dir` i `backend_state_dir` kierują na prywatne zasoby Windows przez wewnętrzne `_resolve_*`; na innych systemach `_legacy_*` zachowują poprzednie ścieżki. `CONTEXTOR_CACHE_DIR` na Windows może wskazywać tylko dokładnie wyznaczony chroniony cache, inaczej wywołanie odmawia. `repo_cache_dir`, `repo_key`, `state_dir` oraz ścieżki plików backendu nie zostały zmienione.
- CONTRACT_PROVED: testy na izolowanym prywatnym katalogu sprawdziły trzy realne katalogi, walidację ich DACL, odmowę override i odmowę zmienionej DACL bez naprawy. Nie utworzono produkcyjnego storage ani nie kopiowano historycznych danych.
- UNKNOWN: produkcyjna gotowość LIVE zależy od wcześniejszego istnienia zgodnego `private_storage_path`; `validate_private_storage()` nie provisionuje go. Nie testowano realnego LIVE/DPAPI w tym zadaniu.

## TEST_ISOLATION

- CODE_PATH_PROVED: autouse fixture podmienia wyłącznie wewnętrzne `_resolve_*` na `_legacy_*`; publiczne funkcje nadal delegują. Testy oznaczone `protected_storage` używają rzeczywistych resolverów z izolowanym fixture prywatnych katalogów. Bootstrap procesów potomnych `isolated_registry_process` i `isolated_python_command` instaluje tę samą izolację.
- CONTRACT_PROVED: test procesu potomnego odczytał override cache, logów i backendu; test repo cache zachował ścieżkę `repositories/<repo_id>`.

## BYPASS_CONSUMERS

- DIRECT_EVIDENCE: celowane `rg` po produkcyjnym `contextor` znalazło publiczne punkty `paths.app_cache_dir`, `paths.runtime_logs_dir`, `mcp_backend_state.backend_state_dir` oraz downstream `repo_cache_dir`. Nie potwierdzono bezpośrednio zakodowanej alternatywnej ścieżki cache/backendu omijającej te resolvery.
- CODE_PATH_PROVED: `runtime_trace.py` przyjmuje opcjonalny `logs_root`; gdy jest przekazany, omija `runtime_logs_dir`. Ten parametr istniał przed I5; nie zmieniano konsumentów ani nie dowodzono, że każdy przekazany root jest prywatny.

## TEST_RESULTS

- Celowany subset pięciu nowych testów: **5 passed**.
- `tests/test_registry_process_isolation.py tests/test_windows_private_storage.py`: **42 passed, 8 failed**. Osiem wcześniejszych testów wymagających systemowego znanego folderu profilu kończy się `pywintypes.com_error` HRESULT `-2147024894` (`0x80070002`, system nie może znaleźć pliku) przy `SHGetKnownFolderPath(..., FOLDERID_RoamingAppData, ..., token)`. Są zależne od środowiska procesu testowego Codexa; nie zmieniano ich dla PASS. Nie jest to dowód poprawnego działania resolvera w normalnym CMD.
- `git diff --check` dla siedmiu zmienionych plików: exit 0. Nie uruchomiono FULL ani regresji DPAPI.

## UNKNOWN

- Wynik pełnego LIVE z istniejącym prywatnym storage i aktywnym backendem.
- Czy wszystkie jawne `logs_root` przekazywane w produkcji są chronione przez nowy resolver.
- Wynik ośmiu testów znanego folderu w zwykłym profilu Windows.

## FILES_CHANGED

- `contextor/core/windows_private_storage.py`
- `contextor/core/paths.py`
- `contextor/mcp_backend_state.py`
- `tests/conftest.py`
- `tests/registry_process_isolation.py`
- `tests/test_windows_private_storage.py`
- `tests/test_registry_process_isolation.py`
- `walkthrough.md` — sam raport, poza diffem source/test.

## EXACT_DIFFS

Pełny bieżący diff siedmiu plików względem HEAD:

```diff
diff --git a/contextor/core/paths.py b/contextor/core/paths.py
index 003fa8a..7894053 100644
--- a/contextor/core/paths.py
+++ b/contextor/core/paths.py
@@ -32,12 +32,27 @@ def package_root() -> Path:
     return Path(__file__).resolve().parents[2]
 
 
-def runtime_logs_dir() -> Path:
+def _legacy_runtime_logs_dir() -> Path:
     """Canonical per-user directory for Contextor runtime diagnostic traces."""
 
     return state_dir() / "logs"
 
 
+def _resolve_runtime_logs_dir() -> Path:
+    if os.name != "nt":
+        return _legacy_runtime_logs_dir()
+
+    from contextor.core.windows_private_storage import (
+        private_resource_directory,
+    )
+
+    return private_resource_directory("logs")
+
+
+def runtime_logs_dir() -> Path:
+    return _resolve_runtime_logs_dir()
+
+
 # ==========================================================
 # RESOLUTION HELPERS
 # ==========================================================
@@ -147,7 +162,7 @@ def atomic_write(path: str | Path, data: bytes | str, encoding: str = "utf-8") -
 # ==========================================================
 
 
-def app_cache_dir() -> Path:
+def _legacy_app_cache_dir() -> Path:
     """
     User-level cache root for Contextor.
 
@@ -168,6 +183,36 @@ def app_cache_dir() -> Path:
     ).resolve()
 
 
+def _resolve_app_cache_dir() -> Path:
+    if os.name != "nt":
+        return _legacy_app_cache_dir()
+
+    from contextor.core.windows_private_storage import (
+        private_resource_directory,
+        PrivateDirectoryError,
+    )
+
+    root = private_resource_directory("cache")
+    configured = os.environ.get("CONTEXTOR_CACHE_DIR")
+
+    if configured:
+        candidate = Path(configured).expanduser()
+        if (
+            not candidate.is_absolute()
+            or ".." in candidate.parts
+            or candidate != root
+        ):
+            raise PrivateDirectoryError(
+                "Cache override conflicts with protected storage"
+            )
+
+    return root
+
+
+def app_cache_dir() -> Path:
+    return _resolve_app_cache_dir()
+
+
 def repo_key(root_path: str | Path) -> str:
     """
     Stable identifier for an analyzed repository.
diff --git a/contextor/core/windows_private_storage.py b/contextor/core/windows_private_storage.py
index 4a2106d..74aa1ca 100644
--- a/contextor/core/windows_private_storage.py
+++ b/contextor/core/windows_private_storage.py
@@ -104,6 +104,13 @@ def validate_private_storage() -> Path:
     )
 
 
+def private_resource_directory(name: str) -> Path:
+    return ensure_private_directory(
+        validate_private_storage(),
+        name,
+    )
+
+
 def _assert_storage_ancestor_chain(base: Path) -> Path:
     """Check existing local storage ancestors.
 
@@ -190,5 +197,6 @@ __all__ = [
     "windows_application_data_directory",
     "private_storage_path",
     "validate_private_storage",
+    "private_resource_directory",
     "provision_private_storage",
 ]
diff --git a/contextor/mcp_backend_state.py b/contextor/mcp_backend_state.py
index 7013654..cb36798 100644
--- a/contextor/mcp_backend_state.py
+++ b/contextor/mcp_backend_state.py
@@ -475,13 +475,28 @@ def classify_backend_owner_process(
     return "match"
 
 
-def backend_state_dir() -> Path:
+def _legacy_backend_state_dir() -> Path:
     return (
         state_dir()
         / "mcp_backend"
     )
 
 
+def _resolve_backend_state_dir() -> Path:
+    if os.name != "nt":
+        return _legacy_backend_state_dir()
+
+    from contextor.core.windows_private_storage import (
+        private_resource_directory,
+    )
+
+    return private_resource_directory("mcp_backend")
+
+
+def backend_state_dir() -> Path:
+    return _resolve_backend_state_dir()
+
+
 def backend_record_path() -> Path:
     return (
         backend_state_dir()
diff --git a/tests/conftest.py b/tests/conftest.py
index 42fc1eb..c4a3673 100644
--- a/tests/conftest.py
+++ b/tests/conftest.py
@@ -14,6 +14,29 @@ from tests.registry_process_isolation import isolated_registry_root
 sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
 
 
+def pytest_configure(config):
+    config.addinivalue_line(
+        "markers", "protected_storage: exercise real protected Windows storage resolvers"
+    )
+
+
+@pytest.fixture(autouse=True)
+def isolate_runtime_storage_resolvers(monkeypatch, request):
+    if request.node.get_closest_marker("protected_storage") is not None:
+        return
+
+    from contextor.core import paths
+    from contextor import mcp_backend_state
+
+    monkeypatch.setattr(paths, "_resolve_app_cache_dir", paths._legacy_app_cache_dir)
+    monkeypatch.setattr(paths, "_resolve_runtime_logs_dir", paths._legacy_runtime_logs_dir)
+    monkeypatch.setattr(
+        mcp_backend_state,
+        "_resolve_backend_state_dir",
+        mcp_backend_state._legacy_backend_state_dir,
+    )
+
+
 @pytest.fixture
 def isolated_dirs(tmp_path, monkeypatch):
     """
diff --git a/tests/registry_process_isolation.py b/tests/registry_process_isolation.py
index 9b7cd1c..93ebcb8 100644
--- a/tests/registry_process_isolation.py
+++ b/tests/registry_process_isolation.py
@@ -39,6 +39,17 @@ def install_child_registry_isolation(
     )
 
 
+def install_child_storage_isolation() -> None:
+    from contextor.core import paths
+    from contextor import mcp_backend_state
+
+    paths._resolve_app_cache_dir = paths._legacy_app_cache_dir
+    paths._resolve_runtime_logs_dir = paths._legacy_runtime_logs_dir
+    mcp_backend_state._resolve_backend_state_dir = (
+        mcp_backend_state._legacy_backend_state_dir
+    )
+
+
 def isolated_spawn_target(
     registry_root,
     target,
@@ -46,6 +57,7 @@ def isolated_spawn_target(
     kwargs,
 ):
     install_child_registry_isolation(registry_root)
+    install_child_storage_isolation()
     return target(*args, **kwargs)
 
 
@@ -73,6 +85,7 @@ def run_isolated_python_child() -> None:
     root, mode, target, *arguments = sys.argv[1:]
 
     install_child_registry_isolation(root)
+    install_child_storage_isolation()
 
     if mode == "-m":
         sys.argv = [target, *arguments]
diff --git a/tests/test_registry_process_isolation.py b/tests/test_registry_process_isolation.py
index 902cf34..93bb261 100644
--- a/tests/test_registry_process_isolation.py
+++ b/tests/test_registry_process_isolation.py
@@ -179,6 +179,33 @@ def test_code_child_exit_code_is_preserved():
     assert child.returncode == 23
 
 
+def test_child_runtime_storage_uses_test_overrides(tmp_path, monkeypatch):
+    cache = tmp_path / "cache"
+    state = tmp_path / "state"
+    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
+    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(state))
+    child = _run_code(
+        "import json; "
+        "from contextor.core.paths import app_cache_dir, runtime_logs_dir; "
+        "from contextor.mcp_backend_state import backend_state_dir; "
+        "print(json.dumps([str(app_cache_dir()), str(runtime_logs_dir()), "
+        "str(backend_state_dir())]))"
+    )
+    assert child.returncode == 0, child.stderr
+    assert json.loads(child.stdout) == [
+        str(cache), str(state / "logs"), str(state / "mcp_backend")
+    ]
+
+
+def test_repo_cache_identity_path_preserved(tmp_path):
+    from contextor.core.paths import app_cache_dir, repo_cache_dir
+
+    repo = tmp_path / "repo"
+    repo.mkdir()
+    identity, _ = ensure_repository_identity(repo)
+    assert repo_cache_dir(repo) == app_cache_dir() / "repositories" / identity.repo_id
+
+
 if __name__ == "__main__":
     print(json.dumps([
         str(repository_storage.repository_registry_root()), sys.argv
diff --git a/tests/test_windows_private_storage.py b/tests/test_windows_private_storage.py
index 635238e..7f550f0 100644
--- a/tests/test_windows_private_storage.py
+++ b/tests/test_windows_private_storage.py
@@ -378,6 +378,70 @@ def test_provision_preserves_existing_trusted_application(
     assert marker.read_text(encoding="utf-8") == "preserved"
 
 
+@_WINDOWS_ONLY
+@pytest.mark.protected_storage
+def test_runtime_resources_use_private_storage(monkeypatch, trusted_base):
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.paths import app_cache_dir, runtime_logs_dir
+    from contextor.mcp_backend_state import backend_state_dir
+    from contextor.core.windows_private_directory import validate_private_directory
+
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+    monkeypatch.delenv("CONTEXTOR_CACHE_DIR", raising=False)
+    private = provision_private_storage()
+    for resolved, name in (
+        (app_cache_dir(), "cache"),
+        (runtime_logs_dir(), "logs"),
+        (backend_state_dir(), "mcp_backend"),
+    ):
+        assert resolved == private / name
+        assert validate_private_directory(resolved) == resolved
+
+
+@_WINDOWS_ONLY
+@pytest.mark.protected_storage
+def test_runtime_cache_override_conflict_has_no_legacy_fallback(
+    monkeypatch, trusted_base, tmp_path
+):
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.paths import app_cache_dir
+
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+    provision_private_storage()
+    legacy = tmp_path / "legacy-cache"
+    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(legacy))
+    with pytest.raises(PrivateDirectoryError, match="override conflicts"):
+        app_cache_dir()
+    assert not legacy.exists()
+
+
+@_WINDOWS_ONLY
+@pytest.mark.protected_storage
+def test_runtime_resource_rejects_bad_dacl_without_fallback(
+    monkeypatch, trusted_base
+):
+    import ntsecuritycon
+    from contextor.core import windows_private_storage as storage
+    from contextor.core.paths import app_cache_dir
+
+    monkeypatch.setattr(
+        storage, "windows_application_data_directory", lambda: trusted_base
+    )
+    monkeypatch.delenv("CONTEXTOR_CACHE_DIR", raising=False)
+    private = provision_private_storage()
+    cache = app_cache_dir()
+    _add_untrusted_ace(cache, ntsecuritycon.FILE_GENERIC_READ)
+    before = _acl_signature(cache)
+    with pytest.raises(PrivateDirectoryError):
+        app_cache_dir()
+    assert _acl_signature(cache) == before
+    assert cache == private / "cache"
+
+
 @_WINDOWS_ONLY
 def test_provision_rejects_untrusted_base(monkeypatch, trusted_base):
     import ntsecuritycon
```
