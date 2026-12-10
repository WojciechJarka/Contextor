# R01-I2-I1A — shared report path authority

## SHARED_PATH_AUTHORITY

DIRECT_EVIDENCE: `contextor/core/paths.py` udostępnia pięć nowych resolverów: `repository_output_dir`, `report_scope_dir`, `current_report_dir`, `new_report_run_id`, `snapshot_report_dir`. Pierwszy bierze istniejący `registry_meta_path` i nazwę jego katalogu; funkcje nie tworzą output ani nowej tożsamości repozytorium. Pozostałe funkcje `paths.py` pozostają bez zmian. Producenci i konsumenci raportów nie zostali zmienieni, więc nowe ścieżki są na tym etapie tylko API, nie aktywną migracją zapisów.

## REPOSITORY_NAMESPACE_ISOLATION

CONTRACT_PROVED przez nowe testy: dwa zarejestrowane repozytoria z tym samym basename mają różne namespace output; dwa repozytoria z tym samym tekstowym repo_id, ale różnymi nazwami katalogów registry, także mają różne namespace. Nie zarejestrowany root wywołuje `RepositoryIdentityError` bez utworzenia identity lub output. Jawny `base` oraz `CONTEXTOR_OUTPUT_DIR` są respektowane bez tworzenia katalogów.

## SCOPE_COLLISION_TESTS

CONTRACT_PROVED przez nowe testy: identyczne basename zagnieżdżonych layer daje różne digesty ścieżki względnej; single-file z tym samym dawnym dotted slug daje różne scope; rozszerzenie `.py`/`.pyi` jest częścią klucza. Scope `layer` i `automatic_layer`, FULL i root-layer są rozdzielone. Target spoza repo i niepoprawne argumenty scope są odrzucane.

## SNAPSHOT_IDENTITY_TESTS

CONTRACT_PROVED: dwa `new_report_run_id()` są różne w przebiegu testowym; katalogi snapshot są oddzielone od current. `snapshot_report_dir` odrzuca puste, nie-hex, wielkie litery, nieprawidłową długość i próbę traversal w run_id.

## READ_ONLY_LOOKUP_TESTS

CONTRACT_PROVED: resolver repozytorium odczytuje istniejącą identity i zwraca ścieżkę bez mkdir. Test unregistered potwierdza brak nowego output i identity. Test explicit base sprawdza brak utworzenia obu katalogów output. To nie jest gwarancja bezwyjątkowego odczytu przy uszkodzonym registry; istniejąca walidacja identity nadal decyduje o odmowie.

## TEST_RESULTS

Uruchomiono wskazany projektowy CPython 3.15.2: `.venv/Scripts/python.exe -m pytest tests/test_report_paths.py tests/test_paths_and_cache.py tests/test_repository_identity_initialization.py -q` → 49 passed, 2 failed. Obie porażki dotyczą istniejącego parametryzowanego testu `test_every_first_analysis_mode_persists_repo_identity_before_pipeline` dla `layer` i `single_file`: `full_analysis_lease._resolve_lock_path` próbował utworzyć `C:\Users\DafoO\AppData\Local\Contextor\cache\repo-...\runtime` i dostał `PermissionError [WinError 5]` przed testowaną granicą pipeline. Przyczyna uprawnień tego katalogu pozostaje UNKNOWN; nie przypisuję winy nowemu API. Nowe testy `test_report_paths.py` przeszły w tym przebiegu. `git diff --check -- contextor/core/paths.py tests/test_report_paths.py` bez błędów. Nie uruchomiono produkcyjnego FULL ani restartu.

## EXACT_DIFFS

FILES_CHANGED:
- contextor/core/paths.py
- tests/test_report_paths.py

FULL_DIFF:

```diff
diff --git a/contextor/core/paths.py b/contextor/core/paths.py
index 7894053..587c855 100644
--- a/contextor/core/paths.py
+++ b/contextor/core/paths.py
@@ -15,6 +15,7 @@ Rules enforced here:
 
 import hashlib
 import os
+import uuid
 from pathlib import Path
 
 # ==========================================================
@@ -104,6 +105,140 @@ def output_dir() -> Path:
     return _env_dir("CONTEXTOR_OUTPUT_DIR") or package_root() / "output"
 
 
+def repository_output_dir(
+    repo_path: str | Path,
+    *,
+    base: str | Path | None = None,
+) -> Path:
+    """Resolve the output namespace of a registered repository."""
+    from contextor.core.repository_identity import (
+        RepositoryIdentityError,
+        registry_meta_path,
+    )
+
+    meta_path = registry_meta_path(repo_path)
+
+    if meta_path is None:
+        raise RepositoryIdentityError(
+            f"Repository is not registered: "
+            f"{Path(repo_path).expanduser().resolve()}"
+        )
+
+    output_root = (
+        output_dir()
+        if base is None
+        else Path(base).expanduser().resolve()
+    )
+
+    return (
+        output_root
+        / "repositories"
+        / meta_path.parent.name
+    )
+
+
+def report_scope_dir(
+    repo_path: str | Path,
+    scope: str = "full",
+    target: str | Path | None = None,
+) -> Path:
+    """Resolve a report namespace without creating directories."""
+    root = Path(repo_path).expanduser().resolve()
+
+    if scope == "full":
+        if target is not None:
+            raise ValueError(
+                "FULL report scope cannot have a target"
+            )
+
+        return repository_output_dir(root) / "full"
+
+    scope_dirs = {
+        "layer": "layers",
+        "automatic_layer": "automatic_layers",
+        "single_file": "files",
+    }
+
+    if scope not in scope_dirs:
+        raise ValueError(f"Unknown report scope: {scope}")
+
+    if target is None:
+        raise ValueError(
+            f"Report scope {scope!r} requires a target"
+        )
+
+    candidate = Path(target).expanduser()
+
+    if not candidate.is_absolute():
+        candidate = root / candidate
+
+    candidate = candidate.resolve()
+
+    try:
+        relative = candidate.relative_to(root)
+    except ValueError as exc:
+        raise ValueError(
+            "Report target is outside the repository"
+        ) from exc
+
+    if scope == "single_file" and relative == Path("."):
+        raise ValueError(
+            "Single-file report target cannot be the repository root"
+        )
+
+    scope_key = relative.as_posix()
+
+    digest = hashlib.sha256(
+        scope_key.encode("utf-8")
+    ).hexdigest()
+
+    return (
+        repository_output_dir(root)
+        / scope_dirs[scope]
+        / digest
+    )
+
+
+def current_report_dir(
+    repo_path: str | Path,
+    scope: str = "full",
+    target: str | Path | None = None,
+) -> Path:
+    """Resolve the current report directory for one scope."""
+    return report_scope_dir(
+        repo_path, scope, target
+    ) / "current"
+
+
+def new_report_run_id() -> str:
+    """Create an analysis report run identity."""
+    return uuid.uuid4().hex
+
+
+def snapshot_report_dir(
+    repo_path: str | Path,
+    run_id: str,
+    scope: str = "full",
+    target: str | Path | None = None,
+) -> Path:
+    """Resolve one explicitly identified report snapshot."""
+    if (
+        not isinstance(run_id, str)
+        or len(run_id) != 32
+        or any(
+            character not in "0123456789abcdef"
+            for character in run_id
+        )
+    ):
+        raise ValueError("Invalid report run identity")
+
+    return (
+        report_scope_dir(repo_path, scope, target)
+        / "snapshots"
+        / run_id
+    )
+
+
 def resolve_report_path(path: str | Path) -> Path:
     """
     Anchors a report path to the output directory.
diff --git a/tests/test_report_paths.py b/tests/test_report_paths.py
new file mode 100644
index 0000000..ebbfeaf
--- /dev/null
+++ b/tests/test_report_paths.py
@@ -0,0 +1,181 @@
+import hashlib
+from pathlib import Path
+from types import SimpleNamespace
+
+import pytest
+
+from contextor.core import repository_identity
+from contextor.core.paths import (
+    current_report_dir,
+    new_report_run_id,
+    output_dir,
+    report_scope_dir,
+    repository_output_dir,
+    snapshot_report_dir,
+)
+from contextor.core.repository_identity import (
+    RepositoryIdentityError,
+    ensure_repository_identity,
+    registry_meta_path,
+)
+
+
+def _registered_repo(path: Path) -> Path:
+    path.mkdir(parents=True, exist_ok=True)
+    ensure_repository_identity(path)
+    return path.resolve()
+
+
+def test_repository_output_uses_existing_identity_namespace(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    meta = registry_meta_path(root)
+    assert meta is not None
+    actual = repository_output_dir(root)
+    assert actual == output_dir() / "repositories" / meta.parent.name
+    assert not actual.exists()
+
+
+def test_same_basename_repositories_are_isolated(isolated_dirs):
+    first = _registered_repo(isolated_dirs / "first" / "same")
+    second = _registered_repo(isolated_dirs / "second" / "same")
+    assert first.name == second.name
+    assert repository_output_dir(first) != repository_output_dir(second)
+    assert current_report_dir(first) != current_report_dir(second)
+    run_id = new_report_run_id()
+    assert snapshot_report_dir(first, run_id) != snapshot_report_dir(second, run_id)
+
+
+def test_equal_repo_ids_with_different_registry_names(isolated_dirs, monkeypatch):
+    monkeypatch.setattr(
+        repository_identity,
+        "uuid",
+        SimpleNamespace(uuid4=lambda: SimpleNamespace(hex="12345678123456781234567812345678")),
+    )
+    first = _registered_repo(isolated_dirs / "first")
+    second = _registered_repo(isolated_dirs / "second")
+    first_identity = repository_identity.require_repository_identity(first)
+    second_identity = repository_identity.require_repository_identity(second)
+    assert first_identity.repo_id == second_identity.repo_id
+    assert repository_output_dir(first) != repository_output_dir(second)
+
+
+def test_layer_basename_collision_isolated(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    first = root / "pkg" / "a" / "core"
+    second = root / "pkg" / "b" / "core"
+    first.mkdir(parents=True)
+    second.mkdir(parents=True)
+    assert first.name == second.name
+    first_scope = report_scope_dir(root, "layer", first)
+    second_scope = report_scope_dir(root, "layer", second)
+    assert first_scope != second_scope
+    assert first_scope == report_scope_dir(root, "layer", "pkg/a/core")
+    expected_digest = hashlib.sha256(b"pkg/a/core").hexdigest()
+    assert first_scope.name == expected_digest
+
+
+def test_single_file_dotted_slug_collision_isolated(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    first = root / "a.b" / "c.py"
+    second = root / "a" / "b.c.py"
+    for target in (first, second):
+        target.parent.mkdir(parents=True, exist_ok=True)
+        target.write_text("value = 1\n", encoding="utf-8")
+    assert ".".join(first.relative_to(root).with_suffix("").parts) == ".".join(
+        second.relative_to(root).with_suffix("").parts
+    )
+    assert report_scope_dir(root, "single_file", first) != report_scope_dir(root, "single_file", second)
+
+
+def test_file_extension_is_part_of_scope_identity(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    assert report_scope_dir(root, "single_file", "module.py") != report_scope_dir(
+        root, "single_file", "module.pyi"
+    )
+
+
+def test_manual_and_automatic_layers_are_isolated(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    target = root / "core"
+    target.mkdir()
+    assert report_scope_dir(root, "layer", target) != report_scope_dir(root, "automatic_layer", target)
+
+
+def test_full_and_root_layer_are_isolated(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    assert report_scope_dir(root) != report_scope_dir(root, "layer", root)
+
+
+def test_distinct_snapshot_run_ids(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    first = new_report_run_id()
+    second = new_report_run_id()
+    assert first != second
+    first_path = snapshot_report_dir(root, first)
+    second_path = snapshot_report_dir(root, second)
+    assert first_path != second_path
+    assert first_path == report_scope_dir(root) / "snapshots" / first
+    assert second_path == report_scope_dir(root) / "snapshots" / second
+    assert current_report_dir(root) not in (first_path, second_path)
+
+
+def test_unregistered_lookup_does_not_create_identity(isolated_dirs):
+    root = isolated_dirs / "unregistered"
+    root.mkdir()
+    assert registry_meta_path(root) is None
+    with pytest.raises(RepositoryIdentityError):
+        repository_output_dir(root)
+    with pytest.raises(RepositoryIdentityError):
+        current_report_dir(root)
+    assert registry_meta_path(root) is None
+    assert not output_dir().exists()
+
+
+@pytest.mark.parametrize("scope", ["layer", "automatic_layer", "single_file"])
+def test_scope_rejects_external_target(isolated_dirs, scope):
+    root = _registered_repo(isolated_dirs / "repo")
+    outside = isolated_dirs / "outside"
+    outside.mkdir()
+    with pytest.raises(ValueError, match="outside the repository"):
+        report_scope_dir(root, scope, outside)
+    with pytest.raises(ValueError, match="outside the repository"):
+        report_scope_dir(root, scope, "../outside")
+
+
+@pytest.mark.parametrize(
+    "scope,target",
+    [
+        ("full", "core"),
+        ("layer", None),
+        ("automatic_layer", None),
+        ("single_file", None),
+        ("single_file", "."),
+        ("unknown", "core"),
+    ],
+)
+def test_invalid_scope_arguments(isolated_dirs, scope, target):
+    root = _registered_repo(isolated_dirs / "repo")
+    with pytest.raises(ValueError):
+        report_scope_dir(root, scope, target)
+
+
+@pytest.mark.parametrize(
+    "run_id",
+    ["", ".", "..", "../snapshot", "a" * 31, "a" * 33, "g" * 32, "A" * 32, None],
+)
+def test_invalid_snapshot_run_id(isolated_dirs, run_id):
+    root = _registered_repo(isolated_dirs / "repo")
+    with pytest.raises(ValueError, match="Invalid report run identity"):
+        snapshot_report_dir(root, run_id)
+
+
+def test_explicit_output_base_and_default_override(isolated_dirs, monkeypatch):
+    root = _registered_repo(isolated_dirs / "repo")
+    default_base = isolated_dirs / "custom_reports"
+    explicit_base = isolated_dirs / "explicit_reports"
+    monkeypatch.setenv("CONTEXTOR_OUTPUT_DIR", str(default_base))
+    namespace = registry_meta_path(root).parent.name
+    assert repository_output_dir(root) == default_base / "repositories" / namespace
+    assert repository_output_dir(root, base=explicit_base) == explicit_base / "repositories" / namespace
+    assert not default_base.exists()
+    assert not explicit_base.exists()
```
