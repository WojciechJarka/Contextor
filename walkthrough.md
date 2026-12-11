# R01-FINAL-F4-I1 — authoritative written report paths

## WRITTEN_FILES_AUTHORITY

CODE_PATH_PROVED: `write_global_reports` returns logical paths for current files immediately after each successful current write. The existing report table remains the only source of JSON filenames; summary Markdown and optional cycle semantics are appended after their own successful current writes. Snapshot paths and files remaining from older runs are not enumerated. The returned list is not a package-atomicity claim.

## PIPELINE_RESULT_CONTRACT

CODE_PATH_PROVED: `execute_global_pipeline` stores the writer return value as `written_files` and returns it in `result["files"]`. Six hardcoded `output/<repo>_*.json` assignments were removed. All other result keys, run ID propagation, publication and binding paths remain unchanged.

CONTRACT_PROVED: the first isolated real FULL test captured the pipeline result and found unique logical current paths whose `report_io_path` set equals the current directory's file set. `summary.md` is present and `report_diff.json` is absent on that first run. Consecutive writes test confirms the second return adds `report_diff.json` while preserving the previous classification, baseline, current, comparison-basis and metric assertions.

## OPTIONAL_REPORT_FAILURE

CONTRACT_PROVED: with a preexisting `cycle_semantics.json`, synthetic failure at its current write excludes it from the returned list despite file existence. Failure at its snapshot write leaves the successful current path in the list. Both cases retain summary JSON and Markdown paths. Existing optional exception handling remains.

## TEST_RESULTS

`.venv/Scripts/python.exe -m pytest tests/test_pipeline.py tests/test_cycle_semantics_full_integration.py tests/test_report_paths.py -q --tb=long`: 83 passed, 1 skipped in 31.27 s. Complete output: `C:\Temp\r01_final_f4_i1_pytest.txt`. `git diff --check` passed for all three changed files; Git emitted only a line-ending notice for `io_manager.py`.

## REMAINING_LIMITATIONS

The returned list represents successful current writes in this invocation. It does not attest snapshot completion, package atomicity, or removal of older optional current files. No production FULL, full pytest, restart, staging, commit or push was performed. `audyt MCP.txt` and `refaktoryzacja MCP.md` were not modified.

## FILES_CHANGED

- `contextor/core/reporting_engine/io_manager.py`
- `contextor/core/reporting_engine/pipeline.py`
- `tests/test_pipeline.py`

## EXACT_DIFFS / FULL_DIFF

```diff
diff --git a/contextor/core/reporting_engine/io_manager.py b/contextor/core/reporting_engine/io_manager.py
index be9dca3..f674a44 100644
--- a/contextor/core/reporting_engine/io_manager.py
+++ b/contextor/core/reporting_engine/io_manager.py
@@ -98,10 +98,12 @@ def write_global_reports(
     *,
     run_id: str,
     log=None,
-):
-    """Write current and historical FULL reports for one repository."""
+) -> list[str]:
+    """Write FULL reports and return successfully written current paths."""
     repo_name = Path(repo_path).expanduser().resolve().name
-    current_dir = report_io_path(current_report_dir(repo_path))
+    logical_current_dir = current_report_dir(repo_path)
+    current_dir = report_io_path(logical_current_dir)
+    written_files: list[str] = []
     snapshot_dir = report_io_path(snapshot_report_dir(repo_path, run_id))
     if reports_data.get("diff_report") is None:
         reports_data["diff_report"] = _automatic_report_diff(current_dir, reports_data.get("summary"))
@@ -124,16 +126,20 @@ def write_global_reports(
             save_compact_artifact_report(payload, str(current_dir / filename))
         else:
             save_json(payload, str(current_dir / filename), log=log, label=f"{label} report")
+        written_files.append(str(logical_current_dir / filename))
         if key == "summary":
             markdown = _summary_markdown(f"Project report: {repo_name}", payload)
             _save_markdown(markdown, str(current_dir / "summary.md"))
+            written_files.append(str(logical_current_dir / "summary.md"))
         save_json(payload, str(snapshot_dir / filename), log=log, label=f"{label} snapshot")
         if key == "summary":
             _save_markdown(markdown, str(snapshot_dir / "summary.md"))
     if "cycle_semantics" in reports_data:
         try:
             save_json(reports_data["cycle_semantics"], str(current_dir / "cycle_semantics.json"), log=log, label="cycle semantics report")
+            written_files.append(str(logical_current_dir / "cycle_semantics.json"))
             save_json(reports_data["cycle_semantics"], str(snapshot_dir / "cycle_semantics.json"), log=log, label="cycle semantics snapshot")
         except Exception as exc:
             if log:
                 log("Warning: cycle semantics report " "write failed (" + type(exc).__name__ + ").")
+    return written_files
diff --git a/contextor/core/reporting_engine/pipeline.py b/contextor/core/reporting_engine/pipeline.py
index 9ff87c6..bed11fa 100644
--- a/contextor/core/reporting_engine/pipeline.py
+++ b/contextor/core/reporting_engine/pipeline.py
@@ -548,7 +548,7 @@ def execute_global_pipeline(
     # ------------------------------------------------------
 
     checkpoint(progress_callback, "Writing global reports")
-    write_global_reports(
+    written_files = write_global_reports(
         reports_data,
         repo_path=root_path,
         run_id=run_id,
@@ -636,30 +636,6 @@ def execute_global_pipeline(
         else []
     )
 
-    summary_path = (
-        f"output/{repo_name}_summary.json"
-    )
-
-    structure_path = (
-        f"output/{repo_name}_structure.json"
-    )
-
-    collisions_path = (
-        f"output/{repo_name}_name_collisions.json"
-    )
-
-    artifacts_path = (
-        f"output/{repo_name}_artifacts.json"
-    )
-
-    artifacts_compact_path = (
-        f"output/{repo_name}_artifacts_compact.json"
-    )
-
-    artifacts_usage_path = (
-        f"output/{repo_name}_artifacts_usage.json"
-    )
-
     # ------------------------------------------------------
     # ANALYSIS RESULT
     # ------------------------------------------------------
@@ -715,14 +691,7 @@ def execute_global_pipeline(
         "high_risk_layers": (
             high_risk_layers
         ),
-        "files": [
-            summary_path,
-            structure_path,
-            collisions_path,
-            artifacts_path,
-            artifacts_compact_path,
-            artifacts_usage_path,
-        ],
+        "files": written_files,
         "reports": [
             "summary",
             "structure",
diff --git a/tests/test_pipeline.py b/tests/test_pipeline.py
index 17911e1..c5ce84a 100644
--- a/tests/test_pipeline.py
+++ b/tests/test_pipeline.py
@@ -130,6 +130,15 @@ def test_first_global_run_writes_current_and_identified_snapshot(
     sample_repo, isolated_dirs, monkeypatch
 ):
     monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
+    pipeline_results = []
+    original_pipeline = facade.execute_global_pipeline
+
+    def capture_pipeline(*args, **kwargs):
+        result = original_pipeline(*args, **kwargs)
+        pipeline_results.append(result)
+        return result
+
+    monkeypatch.setattr(facade, "execute_global_pipeline", capture_pipeline)
 
     ContextorFacade.analyze_project(str(sample_repo))
 
@@ -146,6 +155,17 @@ def test_first_global_run_writes_current_and_identified_snapshot(
     assert current_compact["_format_version"] == "4"
     assert current_compact["report_identity"]["report_id"]
     assert current_compact["report_digest"]
+    assert len(pipeline_results) == 1
+    logical_current = current_report_dir(sample_repo)
+    files = pipeline_results[0]["files"]
+    assert files
+    assert len(files) == len(set(files))
+    assert all(Path(path).parent == logical_current for path in files)
+    assert {report_io_path(path) for path in files} == {
+        path for path in current.iterdir() if path.is_file()
+    }
+    assert str(logical_current / "summary.md") in files
+    assert not any(Path(path).name == "report_diff.json" for path in files)
 
 
 def test_automatic_high_risk_layer_has_bound_reports(isolated_dirs, monkeypatch):
@@ -476,8 +496,12 @@ def test_consecutive_global_writes_diff_same_commit_worktree_states(
         }
     }
 
-    io_manager.write_global_reports(first, root, run_id=new_report_run_id())
-    io_manager.write_global_reports(second, root, run_id=new_report_run_id())
+    first_files = io_manager.write_global_reports(first, root, run_id=new_report_run_id())
+    second_files = io_manager.write_global_reports(second, root, run_id=new_report_run_id())
+    current = current_report_dir(root)
+    assert set(first_files) == {str(current / "summary.json"), str(current / "summary.md")}
+    assert set(second_files) == {*first_files, str(current / "report_diff.json")}
+    assert all(report_io_path(path).is_file() for path in second_files)
 
     diff = json.loads((output / "report_diff.json").read_text(encoding="utf-8"))
     assert diff["classification"] == "IMPROVED"
@@ -486,3 +510,37 @@ def test_consecutive_global_writes_diff_same_commit_worktree_states(
     assert diff["current"]["commit_sha"] == "same"
     assert diff["report_diff"]["metrics"]["nodes"]["delta"] == 1
     assert diff["report_diff"]["debt"]["hotspot_count"]["delta"] == -1
+
+
+@pytest.mark.parametrize("failure_location", ["current", "snapshot"])
+def test_global_writer_lists_only_successful_current_writes(isolated_dirs, monkeypatch, failure_location):
+    root = isolated_dirs / "repo"
+    root.mkdir()
+    ensure_repository_identity(root)
+    payload = {"summary": {"metrics": {}}, "cycle_semantics": {"status": "unavailable"}}
+    current = current_report_dir(root)
+    semantic_path = current / "cycle_semantics.json"
+    io_manager.write_global_reports(payload.copy(), root, run_id=new_report_run_id())
+    assert report_io_path(semantic_path).is_file()
+    original_save = io_manager.save_json
+    run_id = new_report_run_id()
+    failed_path = (
+        semantic_path if failure_location == "current"
+        else snapshot_report_dir(root, run_id) / "cycle_semantics.json"
+    )
+    failures = []
+
+    def fail_selected(report, path, **kwargs):
+        if Path(path) == report_io_path(failed_path):
+            failures.append(Path(path))
+            raise OSError("synthetic optional write failure")
+        return original_save(report, path, **kwargs)
+
+    monkeypatch.setattr(io_manager, "save_json", fail_selected)
+    files = io_manager.write_global_reports(payload.copy(), root, run_id=run_id)
+    assert failures == [report_io_path(failed_path)]
+    assert str(current / "summary.json") in files
+    assert str(current / "summary.md") in files
+    assert (str(semantic_path) in files) == (failure_location == "snapshot")
+    assert report_io_path(semantic_path).is_file()
+    assert all(Path(path).parent == current for path in files)
```
