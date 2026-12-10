# R01-I2-I1A-R1 — test storage isolation

## TEST_ISOLATION

DIRECT_EVIDENCE: `test_every_first_analysis_mode_persists_repo_identity_before_pipeline` używa teraz fixture `isolated_dirs` i tworzy repo w jej katalogu. Pozostała część testu nie została zmieniona. Fixture ustawia oddzielne `CONTEXTOR_CACHE_DIR`, `CONTEXTOR_STATE_DIR`, `CONTEXTOR_OUTPUT_DIR` i `CONTEXTOR_REGISTRY_DIR` (`tests/conftest.py`). Nie zmieniono produkcji, uprawnień Windows ani `full_analysis_lease`.

## TEST_RESULTS

Projektowy CPython 3.15.2: `.venv/Scripts/python.exe -m pytest tests/test_report_paths.py tests/test_paths_and_cache.py tests/test_repository_identity_initialization.py -q` → 51 passed in 6.42 s. Poprzednie dwa `PermissionError` w tym zestawie nie wystąpiły po izolacji fixture. Nie uruchomiono pełnego suite ani produkcyjnego FULL.

## EXACT_DIFFS

FILES_CHANGED:
- tests/test_repository_identity_initialization.py

Pozostałe modyfikacje robocze z wcześniejszych etapów (`contextor/core/paths.py`, `tests/test_report_paths.py`, `refaktoryzacja MCP.md`) nie zostały zmienione w R1.

FULL_DIFF:

```diff
diff --git a/tests/test_repository_identity_initialization.py b/tests/test_repository_identity_initialization.py
index 35ddb06..590410f 100644
--- a/tests/test_repository_identity_initialization.py
+++ b/tests/test_repository_identity_initialization.py
@@ -37,9 +37,9 @@ def _assert_complete_identity(repo):
 
 @pytest.mark.parametrize("entry_point", ["project", "layer", "single_file"])
 def test_every_first_analysis_mode_persists_repo_identity_before_pipeline(
-    tmp_path, monkeypatch, entry_point
+    isolated_dirs, monkeypatch, entry_point
 ):
-    repo = tmp_path / "repo"
+    repo = isolated_dirs / "repo"
     layer = repo / "pkg"
     layer.mkdir(parents=True)
     target = layer / "module.py"
```
