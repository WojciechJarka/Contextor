# R01-I2-I1F1 — repository-bound GUI report projections

## PROJECTION_PATH_AUTHORITY

CODE_PATH_PROVED: `_save_projection` uses `repository_output_dir(repo_path, base=output_dir) / "projections" / source_report_digest / filename`. `output_dir=None` delegates to central `CONTEXTOR_OUTPUT_DIR`. Storage uses `report_io_path` and `atomic_write`; returned paths remain logical paths.

## SOURCE_REPORT_ISOLATION

CODE_PATH_PROVED: both projections retain `report_identity` and `source_report_digest` from `read_bound_report`. Full source digest is the directory segment. Historical generation test confirms the earlier projection remains intact after the current report changes.

## QUERY_IDENTITY_ISOLATION

CODE_PATH_PROVED: the filter filename uses full SHA-256 of JSON serialization of `[search_term, public_api_only]`. Tests cover formerly colliding `pkg.py` / `pkg/py`, repeatability, and public API flag separation.

## REPOSITORY_ISOLATION

CONTRACT_PROVED: equal repository basenames with different roots produce different projection paths and contents.

## EXPLICIT_OUTPUT_BASE

CONTRACT_PROVED: explicit base is retained as output root, followed by repository and source namespaces. No default namespace projection directory was created in that test.

## ADMISSION_BEFORE_WRITE

CODE_PATH_PROVED: `read_bound_report` runs before `_save_projection`. Repository mismatch raises before the destination projection directory is created.

## LONG_PATH_ROUNDTRIP

CONTRACT_PROVED: test reads a source and writes a projection through paths longer than 260 characters using `report_io_path`.

## REMAINING_GUI_CALL_SITES

DIRECT_EVIDENCE: `contextor/ui/gui.py:512` calls `rewrite_index_to_text(json_path, self.repo_path_var.get())`; `contextor/ui/gui_parser.py:256` calls `parse_and_filter_json(json_path, term, repo_path, public_api_only=public_api)`. Neither supplies literal `"output"` as `output_dir`. GUI windows and file pickers were not changed.

## TEST_RESULTS

`.venv/Scripts/python.exe -m pytest tests/test_gui_parser_indexed.py tests/test_report_identity.py tests/mcp/tools/test_extract_indexed_report_context.py -q`: 78 passed, 2 third-party deprecation warnings. `git diff --check -- contextor/ui/gui_parser.py tests/test_gui_parser_indexed.py`: passed (Git emitted line-ending conversion notices).

## REMAINING_LIMITATIONS

GUI file selection and folder actions still use their existing paths. No production FULL or runtime reload was run. No claim of LIVE runtime adoption is made.

## FILES_CHANGED

- `contextor/ui/gui_parser.py`
- `tests/test_gui_parser_indexed.py`

## EXACT_DIFFS / FULL_DIFF

```diff
diff --git a/contextor/ui/gui_parser.py b/contextor/ui/gui_parser.py
index 2432ece..2b5f452 100644
--- a/contextor/ui/gui_parser.py
+++ b/contextor/ui/gui_parser.py
@@ -5,12 +5,14 @@ Search tool GUI for filtering JSON output matrices,
 exploring semantic linkages and public API intersections.
 """
 
+import hashlib
 import json
 import os
 import re
 import tkinter as tk
 from tkinter import filedialog, messagebox, ttk
 
+from contextor.core.paths import atomic_write, report_io_path, repository_output_dir
 from contextor.core.report_query import (
     filter_public_artifact_report,
     query_indexed_report,
@@ -37,14 +39,26 @@ def find_contextor_registry(repo_path):
     raise Exception(f"Could not find central Contextor registries for {repo_path}")
 
 
-def rewrite_index_to_text(json_path, repo_path, output_dir="output"):
+def _save_projection(projection: dict, repo_path, output_dir, filename: str) -> str:
+    """Persist a projection in its source report namespace."""
+    directory = (repository_output_dir(repo_path, base=output_dir) / "projections" / projection["source_report_digest"])
+    output_path = directory / filename
+    atomic_write(report_io_path(output_path), json.dumps(projection, indent=2, ensure_ascii=False))
+    return str(output_path)
+
+
+def _filtered_projection_filename(search_term: str, public_api_only: bool) -> str:
+    """Derive a stable identity from complete filter inputs."""
+    serialized = json.dumps([search_term, public_api_only], ensure_ascii=True, separators=(",", ":")).encode("utf-8")
+    return f"filter_{hashlib.sha256(serialized).hexdigest()}.json"
+
+
+def rewrite_index_to_text(json_path, repo_path, output_dir=None):
     """Rewrite a verified compact report with its historical index."""
 
-    if not os.path.exists(json_path):
+    if not report_io_path(json_path).exists():
         raise FileNotFoundError(f"File {json_path} does not exist.")
 
-    base_name = os.path.basename(json_path)
-
     data, catalog = read_bound_report(json_path, repo_path)
 
     artifacts = data.get("artifacts", {})
@@ -85,29 +99,15 @@ def rewrite_index_to_text(json_path, repo_path, output_dir="output"):
                 )
         rewritten_data["shared_artifacts"] = shared_artifacts
 
-    text_dir = os.path.join(output_dir, "text")
-    os.makedirs(text_dir, exist_ok=True)
-
-    new_name = base_name.replace(".json", "_text.json")
-    output_path = os.path.join(text_dir, new_name)
-
-    with open(output_path, "w", encoding="utf-8") as f:
-        json.dump(
-            rewritten_data,
-            f,
-            indent=2,
-            ensure_ascii=False,
-        )
-
-    return output_path
+    return _save_projection(rewritten_data, repo_path, output_dir, "rewrite.json")
 
 # ==========================================================
 # This parser requires a verified schema-v4 compact report and its historical index.
 # ==========================================================
-def parse_and_filter_json(json_path, search_term, repo_path, output_dir="output", public_api_only=False):
+def parse_and_filter_json(json_path, search_term, repo_path, output_dir=None, public_api_only=False):
     """Select complete indexed artifact blocks and save their resolved text form."""
 
-    if not os.path.exists(json_path):
+    if not report_io_path(json_path).exists():
         raise FileNotFoundError(f"File {json_path} does not exist.")
 
     data, catalog = read_bound_report(json_path, repo_path)
@@ -143,17 +143,7 @@ def parse_and_filter_json(json_path, search_term, repo_path, output_dir="output"
         "source_report_digest": data["report_digest"],
     }
 
-    sanitized_name = search_term.replace(".", "_").replace("/", "_")
-    prefix = "parsed_api_compact" if public_api_only else "parsed_compact"
-    
-    output_filename = f"{prefix}_{sanitized_name}.json"
-    os.makedirs(output_dir, exist_ok=True)
-    output_path = os.path.join(output_dir, output_filename)
-
-    with open(output_path, "w", encoding="utf-8") as f:
-        json.dump(parsed_data, f, indent=2, ensure_ascii=False)
-
-    return output_path
+    return _save_projection(parsed_data, repo_path, output_dir, _filtered_projection_filename(search_term, public_api_only))
 
 
 def run_parser_window(repo_path=None, parent=None):
diff --git a/tests/test_gui_parser_indexed.py b/tests/test_gui_parser_indexed.py
index f312168..194aca5 100644
--- a/tests/test_gui_parser_indexed.py
+++ b/tests/test_gui_parser_indexed.py
@@ -1,8 +1,11 @@
+import hashlib
 import json
+from pathlib import Path
 
 import pytest
 
 from contextor.core.report_identity import ReportIdentityError
+from contextor.core.paths import output_dir, report_io_path, repository_output_dir
 from contextor.ui import gui_parser
 from tests.test_report_identity import bound_report
 from tests.mcp.tools.test_extract_indexed_report_context import _bound_selection
@@ -18,8 +21,8 @@ def test_gui_consumers_use_the_historical_report_and_preserve_source_identity(tm
     filtered_path = gui_parser.parse_and_filter_json(
         str(path), "pkg.py", str(tmp_path / "repo"), output_dir=str(tmp_path / "output")
     )
-    rewritten = json.loads(open(rewritten_path, encoding="utf-8").read())
-    filtered = json.loads(open(filtered_path, encoding="utf-8").read())
+    rewritten = _read_projection(rewritten_path)
+    filtered = _read_projection(filtered_path)
     for result in (rewritten, filtered):
         assert result["_format_version"] == "4_text"
         assert result["report_identity"] == report["report_identity"]
@@ -47,12 +50,153 @@ def test_gui_public_selection_matches_core_and_preserves_complete_blocks(tmp_pat
     saved_path = gui_parser.parse_and_filter_json(
         str(path), "pkg.py", str(path.parent), output_dir=str(tmp_path / "output"), public_api_only=True,
     )
-    saved = json.loads(open(saved_path, encoding="utf-8").read())
+    saved = _read_projection(saved_path)
     assert set(saved["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::__enter__"}
     assert saved["artifacts"]["pkg::alpha"]["consumer_modules"] == []
     assert saved["artifacts"]["pkg::zeta"]["nested"]["text"] == "complete }, block"
     assert saved["query_resolution"]["status"] == "matched"
     rewritten_path = gui_parser.rewrite_index_to_text(str(path), str(path.parent), output_dir=str(tmp_path / "output"))
-    rewritten = json.loads(open(rewritten_path, encoding="utf-8").read())
+    rewritten = _read_projection(rewritten_path)
     assert set(rewritten["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::_helper", "pkg::__enter__"}
     assert rewritten["report_identity"] == report["report_identity"]
+
+
+def _read_projection(path):
+    return json.loads(report_io_path(path).read_text(encoding="utf-8"))
+
+
+def _projection_directory(root, report, *, base=None):
+    return repository_output_dir(root, base=base) / "projections" / report["report_digest"]
+
+
+def test_gui_projection_default_output_namespace(isolated_dirs):
+    root = isolated_dirs / "repo"
+    report, path, _, _, _ = bound_report(root)
+    expected = _projection_directory(root, report)
+    rewritten = Path(gui_parser.rewrite_index_to_text(str(path), str(root)))
+    filtered = Path(gui_parser.parse_and_filter_json(str(path), "pkg.py", str(root)))
+    digest = hashlib.sha256(b'["pkg.py",false]').hexdigest()
+    assert rewritten == expected / "rewrite.json"
+    assert filtered == expected / f"filter_{digest}.json"
+    for projection in (rewritten, filtered):
+        saved = _read_projection(projection)
+        assert saved["report_identity"] == report["report_identity"]
+        assert saved["source_report_digest"] == report["report_digest"]
+        assert "pkg::run" in saved["artifacts"]
+    assert expected.is_relative_to(output_dir())
+
+
+def test_gui_projections_isolate_equal_repository_names(isolated_dirs):
+    first = isolated_dirs / "first" / "same"
+    second = isolated_dirs / "second" / "same"
+    first_report, first_path, _, _, _ = bound_report(first)
+    second_report, second_path, _, _, _ = bound_report(second, symbol="other", module_name="other_module")
+    assert first_path.name == second_path.name
+    first_output = Path(gui_parser.rewrite_index_to_text(str(first_path), str(first)))
+    first_saved = _read_projection(first_output)
+    second_output = Path(gui_parser.rewrite_index_to_text(str(second_path), str(second)))
+    assert first_output != second_output
+    assert first_output.parent == _projection_directory(first, first_report)
+    assert second_output.parent == _projection_directory(second, second_report)
+    assert _read_projection(first_output) == first_saved
+    assert set(first_saved["artifacts"]) == {"pkg::run"}
+    assert set(_read_projection(second_output)["artifacts"]) == {"other_module::other"}
+
+
+def test_gui_projections_isolate_report_generations(isolated_dirs):
+    root = isolated_dirs / "repo"
+    first_report, first_path, _, _, _ = bound_report(root)
+    first_rewrite = Path(gui_parser.rewrite_index_to_text(str(first_path), str(root)))
+    first_filtered = Path(gui_parser.parse_and_filter_json(str(first_path), "pkg.py", str(root)))
+    saved_rewrite = _read_projection(first_rewrite)
+    saved_filtered = _read_projection(first_filtered)
+    second_report, second_path, _, _, _ = bound_report(root, symbol="other")
+    assert first_path == second_path
+    assert first_report["report_digest"] != second_report["report_digest"]
+    second_rewrite = Path(gui_parser.rewrite_index_to_text(str(second_path), str(root)))
+    second_filtered = Path(gui_parser.parse_and_filter_json(str(second_path), "pkg.py", str(root)))
+    assert first_rewrite != second_rewrite
+    assert first_filtered != second_filtered
+    assert first_rewrite.parent == first_filtered.parent
+    assert second_rewrite.parent == second_filtered.parent
+    assert _read_projection(first_rewrite) == saved_rewrite
+    assert _read_projection(first_filtered) == saved_filtered
+    assert set(_read_projection(second_rewrite)["artifacts"]) == {"pkg::other"}
+    assert set(_read_projection(second_filtered)["artifacts"]) == {"pkg::other"}
+
+
+def test_gui_filter_query_collision_isolated(isolated_dirs):
+    root = isolated_dirs / "repo"
+    report, path, _, _, _ = bound_report(root)
+    queries = ("pkg.py", "pkg/py")
+    assert queries[0].replace(".", "_").replace("/", "_") == queries[1].replace(".", "_").replace("/", "_")
+    outputs = {}
+    saved = {}
+    for query in queries:
+        output = Path(gui_parser.parse_and_filter_json(str(path), query, str(root)))
+        outputs[query] = output
+        saved[query] = _read_projection(output)
+        assert output.parent == _projection_directory(root, report)
+    assert outputs[queries[0]] != outputs[queries[1]]
+    for query in queries:
+        repeated = Path(gui_parser.parse_and_filter_json(str(path), query, str(root)))
+        assert repeated == outputs[query]
+        assert _read_projection(repeated) == saved[query]
+
+
+def test_gui_public_api_filter_has_distinct_identity(isolated_dirs):
+    report, path, _, _ = _bound_selection(isolated_dirs)
+    root = path.parent
+    complete = Path(gui_parser.parse_and_filter_json(str(path), "pkg.py", str(root), public_api_only=False))
+    public = Path(gui_parser.parse_and_filter_json(str(path), "pkg.py", str(root), public_api_only=True))
+    assert complete != public
+    assert complete.parent == public.parent == _projection_directory(root, report)
+    assert set(_read_projection(complete)["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::_helper", "pkg::__enter__"}
+    assert set(_read_projection(public)["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::__enter__"}
+
+
+def test_gui_projection_explicit_output_base(isolated_dirs):
+    root = isolated_dirs / "repo"
+    report, path, _, _, _ = bound_report(root)
+    base = isolated_dirs / "custom_reports"
+    rewritten = Path(gui_parser.rewrite_index_to_text(str(path), str(root), output_dir=str(base)))
+    filtered = Path(gui_parser.parse_and_filter_json(str(path), "pkg.py", str(root), output_dir=str(base)))
+    expected = _projection_directory(root, report, base=base)
+    assert rewritten.parent == expected
+    assert filtered.parent == expected
+    assert rewritten.is_relative_to(base)
+    assert filtered.is_relative_to(base)
+    assert not report_io_path(_projection_directory(root, report)).exists()
+
+
+@pytest.mark.parametrize("consumer", ["rewrite", "filter"])
+def test_gui_projection_admission_precedes_output_creation(isolated_dirs, consumer):
+    first = isolated_dirs / "first"
+    second = isolated_dirs / "second"
+    _, path, _, _, _ = bound_report(first)
+    bound_report(second)
+    destination = repository_output_dir(second) / "projections"
+    with pytest.raises(ReportIdentityError, match="report_repository_mismatch"):
+        if consumer == "rewrite":
+            gui_parser.rewrite_index_to_text(str(path), str(second))
+        else:
+            gui_parser.parse_and_filter_json(str(path), "pkg.py", str(second))
+    assert not report_io_path(destination).exists()
+
+
+def test_gui_projection_long_source_and_output_paths(isolated_dirs):
+    root = isolated_dirs / "repo"
+    report, path, _, _, _ = bound_report(root)
+    long_base = isolated_dirs / ("a" * 100) / ("b" * 100) / ("c" * 100)
+    source = long_base / "source.json"
+    io_source = report_io_path(source)
+    io_source.parent.mkdir(parents=True, exist_ok=True)
+    io_source.write_bytes(path.read_bytes())
+    assert len(str(source)) > 260
+    destination = Path(gui_parser.rewrite_index_to_text(str(source), str(root), output_dir=str(long_base / "output")))
+    assert len(str(destination)) > 260
+    assert destination.parent == _projection_directory(root, report, base=long_base / "output")
+    saved = _read_projection(destination)
+    assert saved["report_identity"] == report["report_identity"]
+    assert saved["source_report_digest"] == report["report_digest"]
+    assert set(saved["artifacts"]) == {"pkg::run"}
```
