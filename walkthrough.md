# R01-I2-I1D — repository-scoped MCP report lookup

## SHARED_MCP_RESOLVER

CODE_PATH_PROVED: `get_canonical_report` waliduje samą nazwę pliku, wyznacza wyłącznie `current_report_dir(repo_path, scope, target)`, używa `report_io_path` tylko do `is_file()` i zwraca ścieżkę logiczną. Brak rejestracji repozytorium, tworzenia katalogów, szukania snapshotów lub legacy. Nieznane repozytorium zwraca None, niepoprawna nazwa ValueError.

## FULL_CONSUMER_MIGRATION

CODE_PATH_PROVED: `get_project_architecture._load_report` używa suffix jako nazwy i adaptuje ścieżkę przy read_text; `get_report_diff` wybiera `report_diff.json` w current FULL i adaptuje odczyt. `extract_indexed_report_context` domyślnie wybiera `artifacts_compact.json` w current FULL; explicit report_path pozostaje absolutne lub zakotwiczone w repo root, a read_bound_report zachowuje admission v4. Named/indexed/auto, retry, fields i digesty nie zostały zmienione. Dokumentacja trzech publicznych narzędzi opisuje nowy lookup; JSON dokumentów zweryfikowany.

## REPOSITORY_ISOLATION_WITNESS

CONTRACT_PROVED: dwa zarejestrowane repozytoria z basename `same` mają różne `summary.json` i `report_diff.json`; odczyty MCP i metadane `report_path` wskazują właściwe repozytorium. Test scoped layer rozróżnia dwie warstwy o tej samej nazwie oraz `layer` i `automatic_layer`.

## LEGACY_AND_SNAPSHOT_REFUSAL

CONTRACT_PROVED: przy braku current `summary.json` resolver nie wybiera dwóch istniejących snapshotów ani legacy current/snapshot. `_load_report` zwraca unavailable. Niezarejestrowany root nie tworzy identity ani output. Walidacja odrzuca puste nazwy, traversal, separators i ścieżki zamiast pojedynczej nazwy.

## EXPLICIT_HISTORY_ADMISSION

CONTRACT_PROVED: domyślny indexed lookup odczytuje wyłącznie current wybranego repozytorium; po jego usunięciu nie wraca do snapshotu. Jawny `report_path` do snapshotu przechodzi v4 admission, a użycie tego samego snapshotu z innym repozytorium zwraca `report_repository_mismatch`. Obowiązkowe `report_identity` i `source_report_digest` pozostają w wyniku.

## LONG_PATH_LOOKUP

CONTRACT_PROVED: test tworzy current FULL pod ścieżką wyraźnie dłuższą niż 260 znaków. Rzeczywisty `atomic_write`, resolver i `_load_report` zapisują i odczytują payload, a metadane zachowują logiczny `report_path`.

## TEST_RESULTS

Pierwszy przebieg wskazanego zestawu: 183 passed, 1 failed, 1 skipped. Fail dotyczył wcześniejszej niedeterministycznej fixture w `test_restored_representation_selection_and_auto_candidates`: `PersistentIdentityRegistry._sync_kind` iteruje po `set`, więc założenie o przeciwnej kolejności nazw i ID nie było gwarantowane. Fixture przydziela teraz ID `pkg::zeta` jawnie przed synchronizacją, zachowując asercję różnej kolejności i produkcyjny kontrakt. Powtórny pełny wskazany zestaw: 184 passed, 1 skipped, 2 ostrzeżenia zależności w 13.69 s. `git diff --check` dla zmienionych plików bez błędów. Bez produkcyjnego FULL, restartu, stagingu, commitu i push.

## REMAINING_LIMITATIONS

`get_layer_isolation` nadal przekazuje stare prefiksowane nazwy do nowego resolvera; jego migracja jest odłożona do I1E zgodnie z promptem. GUI, CLI i profiler `reports.summary` nie były migrowane. Runtime MCP nie został przeładowany ani zweryfikowany.

## EXACT_DIFFS

FILES_CHANGED:
- contextor/mcp/docs/extract_indexed_report_context.json
- contextor/mcp/docs/get_project_architecture.json
- contextor/mcp/docs/get_report_diff.json
- contextor/mcp/report_helpers.py
- contextor/mcp/tools/extract_indexed_report_context.py
- contextor/mcp/tools/get_project_architecture.py
- contextor/mcp/tools/get_report_diff.py
- tests/mcp/tools/test_extract_indexed_report_context.py
- tests/mcp/tools/test_get_project_architecture_full_reports.py
- tests/test_mcp_regressions.py
- tests/test_mcp_report_paths.py

FULL_DIFF:

```diff
diff --git a/contextor/mcp/docs/extract_indexed_report_context.json b/contextor/mcp/docs/extract_indexed_report_context.json
index 493be7e..33223a6 100644
--- a/contextor/mcp/docs/extract_indexed_report_context.json
+++ b/contextor/mcp/docs/extract_indexed_report_context.json
@@ -7,7 +7,7 @@
   "parameters": [
     "repo_path (string, required): canonical repository root.",
     "query (string, required): indexed report query or resolution input (accepts artifact ID, module ID, file path, full module::symbol key, or explicit prefix).",
-    "report_path (string, optional, default \"\"): explicit report selection path; empty string uses the canonical default report.",
+    "report_path (string, optional, default \"\"): explicit report selection path, absolute or relative to the repository root. Empty string selects only the current FULL compact artifact report in the selected repository's output namespace. Historical snapshots require explicit selection. Every selected report must pass repository-bound v4 admission.",
     "resolve_indices (boolean, default true): preserves index resolution behavior when representation is None.",
     "public_api_only (boolean, default false): filters out private symbols when true (private names excluded, zero detected consumers do not make an artifact private).",
     "max_items (integer or null, default 20): maximum number of matching artifact blocks to return; pass null for all matches.",
diff --git a/contextor/mcp/docs/get_project_architecture.json b/contextor/mcp/docs/get_project_architecture.json
index 84c6ca3..a50c0ed 100644
--- a/contextor/mcp/docs/get_project_architecture.json
+++ b/contextor/mcp/docs/get_project_architecture.json
@@ -12,7 +12,7 @@
     "cycle_semantics_component (string or null, default null): optional canonical module identity selecting exactly one visible SCC in overview or diagnostic view. It is invalid with full view or when cycle_semantics is not selected."
   ],
   "behavior": [
-    "1. Reads persisted reports without rerunning report producers or scanning source files. report_catalog always lists summary, structure, name_collisions, artifacts_compact, graph_analytics, report_diff, and cycle_semantics.",
+    "1. Reads persisted reports without rerunning report producers or scanning source files. report_catalog always lists summary, structure, name_collisions, artifacts_compact, graph_analytics, report_diff, and cycle_semantics. Default report lookup reads only current FULL reports in the selected repository's output namespace. Legacy shared-output reports and historical snapshots are not automatically substituted for missing current reports.",
     "2. fields=null preserves the original six-report selection. fields=[] returns selected_fields=[] and reports={} plus all catalog metadata and the current LIVE overlay. Explicit selections are deduplicated while preserving caller order.",
     "3. The six original required reports alone determine report_bundle_state. Missing or invalid optional cycle_semantics never makes the default six-report bundle incomplete; selecting an unavailable optional report makes the selected response partial.",
     "4. Catalog serialized_bytes and serialized_kib describe the complete persisted report, even when a reduced view is returned. They use exact serialized JSON accounting. They do not describe filesystem size or LIVE freshness.",
diff --git a/contextor/mcp/docs/get_report_diff.json b/contextor/mcp/docs/get_report_diff.json
index bbc8298..9ef1f8f 100644
--- a/contextor/mcp/docs/get_report_diff.json
+++ b/contextor/mcp/docs/get_report_diff.json
@@ -11,7 +11,7 @@
     "fields (array of strings or null, default null): optional projection list of top-level keys to return; null returns the full response."
   ],
   "behavior": [
-    "1. Compares the last two consecutive canonical analysis runs before the canonical summary is overwritten.\n2. Compares consecutive runs regardless of Git commit (different working-tree states on the same commit are compared).\n3. An empty tracked diff indicates that no tracked architectural metrics changed, not that the underlying source text was identical.\n4. Changed collections are bounded by max_items.\n5. Read-only query tool; does not execute a new analysis run."
+    "1. Compares the last two consecutive canonical analysis runs before the canonical summary is overwritten.\n2. Compares consecutive runs regardless of Git commit (different working-tree states on the same commit are compared).\n3. An empty tracked diff indicates that no tracked architectural metrics changed, not that the underlying source text was identical.\n4. Changed collections are bounded by max_items.\n5. Read-only query tool; does not execute a new analysis run. The default lookup reads only the current diff report in the selected repository's FULL output namespace. It does not search historical snapshots or legacy shared-output reports."
   ],
   "freshness": [],
   "errors": [],
diff --git a/contextor/mcp/report_helpers.py b/contextor/mcp/report_helpers.py
index 34a0389..9c9d8c9 100644
--- a/contextor/mcp/report_helpers.py
+++ b/contextor/mcp/report_helpers.py
@@ -1,20 +1,28 @@
 from pathlib import Path
 
-from contextor.core.paths import output_dir as resolve_output_dir
+from contextor.core.paths import current_report_dir, report_io_path
+from contextor.core.repository_identity import RepositoryIdentityError
 
 
-def get_canonical_report(repo_path: Path, filename: str) -> Path | None:
-    """Return a report from the shared GUI/CLI/MCP output directory."""
-    del repo_path
-    out_dir = resolve_output_dir()
-    if not out_dir.is_dir():
+def get_canonical_report(
+    repo_path: str | Path,
+    filename: str,
+    *,
+    scope: str = "full",
+    target: str | Path | None = None,
+) -> Path | None:
+    """Resolve a current report within one repository scope."""
+    if (
+        not isinstance(filename, str)
+        or filename in {"", ".", ".."}
+        or "/" in filename
+        or "\\" in filename
+        or Path(filename).anchor
+    ):
+        raise ValueError("Invalid report filename")
+    try:
+        directory = current_report_dir(repo_path, scope, target)
+    except RepositoryIdentityError:
         return None
-    target = out_dir / filename
-    if target.is_file():
-        return target
-    for sub in out_dir.iterdir():
-        if sub.is_dir():
-            sub_target = sub / filename
-            if sub_target.is_file():
-                return sub_target
-    return None
+    path = directory / filename
+    return path if report_io_path(path).is_file() else None
diff --git a/contextor/mcp/tools/extract_indexed_report_context.py b/contextor/mcp/tools/extract_indexed_report_context.py
index 7f4d221..75e468a 100644
--- a/contextor/mcp/tools/extract_indexed_report_context.py
+++ b/contextor/mcp/tools/extract_indexed_report_context.py
@@ -1,5 +1,6 @@
 import json
 from pathlib import Path
+from contextor.core.paths import report_io_path
 
 from contextor.core import report_query
 from contextor.core.report_identity import ReportIdentityError, read_bound_report
@@ -21,6 +22,7 @@ def extract_indexed_report_context(
     representation: str | None = None,
 ) -> str:
     root = Path(repo_path).expanduser().resolve()
+    selected_path = None
     try:
         if representation is not None and not mcp_rep.is_supported_representation(representation):
             return json.dumps(
@@ -36,12 +38,11 @@ def extract_indexed_report_context(
             selected_path = Path(report_path).expanduser()
             if not selected_path.is_absolute():
                 selected_path = root / selected_path
-            selected_path = selected_path.resolve()
         else:
             selected_path = report_helpers.get_canonical_report(
-                root, f"{root.name}_artifacts_compact.json"
+                root, "artifacts_compact.json"
             )
-        if not selected_path or not selected_path.is_file():
+        if selected_path is None or not report_io_path(selected_path).is_file():
             return "Error: No indexed artifact report found. Run analysis or pass report_path."
 
         report, catalog = read_bound_report(selected_path, root)
diff --git a/contextor/mcp/tools/get_project_architecture.py b/contextor/mcp/tools/get_project_architecture.py
index dec261c..1db6183 100644
--- a/contextor/mcp/tools/get_project_architecture.py
+++ b/contextor/mcp/tools/get_project_architecture.py
@@ -1,6 +1,7 @@
 import json
 import re
 from pathlib import Path
+from contextor.core.paths import report_io_path
 from typing import Any
 
 from contextor.core.analysis.state_manager import module_current_truth
@@ -89,7 +90,7 @@ def _load_report(
     field: str,
     suffix: str,
 ) -> tuple[Any, dict[str, Any]]:
-    filename = f"{root.name}_{suffix}"
+    filename = suffix
     try:
         path = report_helpers.get_canonical_report(root, filename)
     except Exception as exc:
@@ -125,7 +126,7 @@ def _load_report(
         }
 
     try:
-        payload = json.loads(path.read_text(encoding="utf-8"))
+        payload = json.loads(report_io_path(path).read_text(encoding="utf-8"))
     except (OSError, json.JSONDecodeError) as exc:
         unavailable = {
             "available": False,
diff --git a/contextor/mcp/tools/get_report_diff.py b/contextor/mcp/tools/get_report_diff.py
index d6227b5..6b9aef1 100644
--- a/contextor/mcp/tools/get_report_diff.py
+++ b/contextor/mcp/tools/get_report_diff.py
@@ -1,5 +1,6 @@
 import json
 from pathlib import Path
+from contextor.core.paths import report_io_path
 
 from contextor.mcp import query_helpers
 from contextor.mcp import report_helpers
@@ -13,7 +14,7 @@ def get_report_diff(
 ) -> str:
     root = Path(repo_path).expanduser().resolve()
     repo_name = root.name
-    diff_path = report_helpers.get_canonical_report(root, f"{repo_name}_report_diff.json")
+    diff_path = report_helpers.get_canonical_report(root, "report_diff.json")
     if not diff_path:
         return (
             f"No diff report found for '{repo_name}'. "
@@ -21,7 +22,7 @@ def get_report_diff(
             "to generate a regression diff."
         )
     try:
-        diff_data = json.loads(diff_path.read_text(encoding="utf-8"))
+        diff_data = json.loads(report_io_path(diff_path).read_text(encoding="utf-8"))
         report_diff = diff_data.get("report_diff", {})
         layers = report_diff.get("layers", {})
         layer_items, layer_total, layer_truncated = query_helpers.bounded_items(
diff --git a/tests/mcp/tools/test_extract_indexed_report_context.py b/tests/mcp/tools/test_extract_indexed_report_context.py
index be0aa8c..77db2cc 100644
--- a/tests/mcp/tools/test_extract_indexed_report_context.py
+++ b/tests/mcp/tools/test_extract_indexed_report_context.py
@@ -26,6 +26,7 @@ def _bound_selection(tmp_path, *, large=False):
     names = [f"consumer.module_{i:03d}" for i in range(60 if large else 5)]
     artifacts = ["pkg::zeta", "pkg::alpha", "pkg::_helper", "pkg::__enter__"]
     with registry.transaction():
+        registry.get_artifact_id("pkg::zeta")
         registry.sync_with_workspace({"pkg", *names}, set(artifacts))
         ids = [registry.get_module_id(name) for name in names]
         blocks = {}
diff --git a/tests/mcp/tools/test_get_project_architecture_full_reports.py b/tests/mcp/tools/test_get_project_architecture_full_reports.py
index 38472e2..02c63ff 100644
--- a/tests/mcp/tools/test_get_project_architecture_full_reports.py
+++ b/tests/mcp/tools/test_get_project_architecture_full_reports.py
@@ -42,7 +42,7 @@ def _install_runtime(tmp_path, monkeypatch, reports):
             encoding="utf-8",
         )
         suffix = "cycle_semantics.json" if field == "cycle_semantics" else _REPORT_SUFFIXES[field]
-        paths[f"{tmp_path.name}_{suffix}"] = path
+        paths[suffix] = path
 
     monkeypatch.setattr(
         architecture_tool.report_helpers,
@@ -712,7 +712,7 @@ def test_cycle_semantics_invalid_json_fails_closed(tmp_path, monkeypatch):
     original = architecture_tool.report_helpers.get_canonical_report
     monkeypatch.setattr(
         architecture_tool.report_helpers, "get_canonical_report",
-        lambda root, filename: path if filename.endswith("_cycle_semantics.json") else original(root, filename),
+        lambda root, filename: path if filename == "cycle_semantics.json" else original(root, filename),
     )
     result = _read_architecture(tmp_path, fields=["cycle_semantics"])
     assert result["status"] == "partial"
diff --git a/tests/test_mcp_regressions.py b/tests/test_mcp_regressions.py
index 7d2bb63..49e853b 100644
--- a/tests/test_mcp_regressions.py
+++ b/tests/test_mcp_regressions.py
@@ -3897,9 +3897,9 @@ def test_project_architecture_and_report_diff_offer_optional_bounds(
     }), encoding="utf-8")
 
     def canonical(_root, filename):
-        if filename.endswith("_summary.json"):
+        if filename == "summary.json":
             return summary_path
-        if filename.endswith("_report_diff.json"):
+        if filename == "report_diff.json":
             return diff_path
         return None
 
diff --git a/tests/test_mcp_report_paths.py b/tests/test_mcp_report_paths.py
new file mode 100644
index 0000000..0b10cda
--- /dev/null
+++ b/tests/test_mcp_report_paths.py
@@ -0,0 +1,130 @@
+import json
+from pathlib import Path
+
+import pytest
+
+from contextor.core.paths import atomic_write, current_report_dir, new_report_run_id, output_dir, report_io_path, snapshot_report_dir
+from contextor.core.repository_identity import ensure_repository_identity, registry_meta_path
+from contextor.mcp.report_helpers import get_canonical_report
+from contextor.mcp.tools.get_project_architecture import _load_report
+from contextor.mcp.tools.get_report_diff import get_report_diff
+from contextor.mcp.tools.extract_indexed_report_context import extract_indexed_report_context
+from tests.test_report_identity import bound_report
+
+
+def _registered_repo(path):
+    path.mkdir(parents=True, exist_ok=True)
+    ensure_repository_identity(path)
+    return path.resolve()
+
+
+def _write_json(path, payload):
+    atomic_write(report_io_path(path), json.dumps(payload, ensure_ascii=False).encode("utf-8"))
+
+
+def test_current_lookup_is_repository_scoped(isolated_dirs):
+    first = _registered_repo(isolated_dirs / "first" / "same")
+    second = _registered_repo(isolated_dirs / "second" / "same")
+    first_report = current_report_dir(first) / "summary.json"
+    second_report = current_report_dir(second) / "summary.json"
+    _write_json(first_report, {"marker": "first"})
+    _write_json(second_report, {"marker": "second"})
+    assert first_report != second_report
+    for root, expected_path, marker in ((first, first_report, "first"), (second, second_report, "second")):
+        assert get_canonical_report(root, "summary.json") == expected_path
+        payload, metadata = _load_report(root, "summary", "summary.json")
+        assert payload["marker"] == marker
+        assert metadata["available"] is True
+        assert Path(metadata["report_path"]) == expected_path
+
+
+def test_lookup_does_not_fallback_to_snapshots_or_legacy(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    for marker in ("first", "second"):
+        _write_json(snapshot_report_dir(root, new_report_run_id()) / "summary.json", {"marker": marker})
+    _write_json(output_dir() / f"{root.name}_summary.json", {"marker": "legacy-current"})
+    _write_json(output_dir() / f"{root.name}_20260101_120000" / f"{root.name}_summary.json", {"marker": "legacy-snapshot"})
+    assert get_canonical_report(root, "summary.json") is None
+    payload, metadata = _load_report(root, "summary", "summary.json")
+    assert payload["available"] is False
+    assert metadata["available"] is False
+    assert metadata["state"] == "unavailable"
+
+
+def test_unregistered_lookup_has_no_identity_side_effect(isolated_dirs):
+    root = isolated_dirs / "unregistered"
+    root.mkdir()
+    assert registry_meta_path(root) is None
+    assert get_canonical_report(root, "summary.json") is None
+    assert registry_meta_path(root) is None
+    assert not output_dir().exists()
+
+
+@pytest.mark.parametrize("filename", ["", ".", "..", "../summary.json", "nested/summary.json", "nested\\summary.json", "/summary.json", "\\summary.json"])
+def test_lookup_rejects_non_filename_input(isolated_dirs, filename):
+    root = _registered_repo(isolated_dirs / "repo")
+    with pytest.raises(ValueError, match="Invalid report filename"):
+        get_canonical_report(root, filename)
+
+
+def test_lookup_isolates_layer_scopes(isolated_dirs):
+    root = _registered_repo(isolated_dirs / "repo")
+    first, second = root / "pkg" / "a" / "core", root / "pkg" / "b" / "core"
+    first.mkdir(parents=True)
+    second.mkdir(parents=True)
+    for scope, target, marker in (("layer", first, "first"), ("layer", second, "second"), ("automatic_layer", first, "automatic")):
+        _write_json(current_report_dir(root, scope, target) / "graph_analytics.json", {"marker": marker})
+    for scope, target, marker in (("layer", first, "first"), ("layer", second, "second"), ("automatic_layer", first, "automatic")):
+        selected = get_canonical_report(root, "graph_analytics.json", scope=scope, target=target)
+        assert selected == current_report_dir(root, scope, target) / "graph_analytics.json"
+        assert json.loads(report_io_path(selected).read_text(encoding="utf-8")) == {"marker": marker}
+
+
+def test_report_diff_reads_only_selected_repository(isolated_dirs):
+    for name in ("first", "second"):
+        root = _registered_repo(isolated_dirs / name / "same")
+        _write_json(current_report_dir(root) / "report_diff.json", {"marker": name, "report_diff": {"layers": {}}})
+    for name in ("first", "second"):
+        root = isolated_dirs / name / "same"
+        assert json.loads(get_report_diff(str(root)))["marker"] == name
+
+
+def test_indexed_report_default_lookup_and_explicit_history(isolated_dirs):
+    first, second = isolated_dirs / "first" / "same", isolated_dirs / "second" / "same"
+    first_report, _, _, _, _ = bound_report(first)
+    second_report, _, _, _, _ = bound_report(second, symbol="other", module_name="other_module")
+    for root, report in ((first, first_report), (second, second_report)):
+        _write_json(current_report_dir(root) / "artifacts_compact.json", report)
+    result = json.loads(extract_indexed_report_context(str(first), "pkg.py", representation="named"))
+    assert result["report_identity"] == first_report["report_identity"]
+    assert result["source_report_digest"] == first_report["report_digest"]
+    assert "pkg::run" in result["artifacts"]
+    second_result = json.loads(extract_indexed_report_context(str(second), "pkg.py", representation="named"))
+    assert second_result["report_identity"] == second_report["report_identity"]
+    current = current_report_dir(first) / "artifacts_compact.json"
+    snapshot = snapshot_report_dir(first, new_report_run_id()) / current.name
+    _write_json(snapshot, first_report)
+    report_io_path(current).unlink()
+    missing = extract_indexed_report_context(str(first), "pkg.py")
+    assert missing.startswith("Error: No indexed artifact report found.")
+    historical = json.loads(extract_indexed_report_context(str(first), "pkg.py", report_path=str(snapshot), representation="named"))
+    assert historical["report_identity"] == first_report["report_identity"]
+    assert historical["source_report_digest"] == first_report["report_digest"]
+    assert "pkg::run" in historical["artifacts"]
+    foreign = json.loads(extract_indexed_report_context(str(second), "pkg.py", report_path=str(snapshot), representation="named"))
+    assert foreign["status"] == "report_identity_unavailable"
+    assert foreign["reason"] == "report_repository_mismatch"
+
+
+def test_full_report_lookup_supports_long_output_path(isolated_dirs, monkeypatch):
+    root = _registered_repo(isolated_dirs / "repo")
+    long_base = isolated_dirs / ("a" * 100) / ("b" * 100) / ("c" * 100)
+    monkeypatch.setenv("CONTEXTOR_OUTPUT_DIR", str(long_base))
+    path = current_report_dir(root) / "summary.json"
+    assert len(str(path)) > 260
+    _write_json(path, {"marker": "long-path"})
+    assert get_canonical_report(root, "summary.json") == path
+    payload, metadata = _load_report(root, "summary", "summary.json")
+    assert payload == {"marker": "long-path"}
+    assert metadata["available"] is True
+    assert Path(metadata["report_path"]) == path
```
