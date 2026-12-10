# R01-I2-I1C — single-file report writer migration

## SINGLE_FILE_WRITER_MIGRATION

CODE_PATH_PROVED: `ContextorFacade._analyze_single_file_uncoordinated` tworzy `run_id`, używa `current_report_dir` i `snapshot_report_dir` dla dokładnej ścieżki targetu, adaptuje je przez `report_io_path` wyłącznie do operacji I/O, zapisuje `single.json`, `graph_analytics.json`, `llm_context.md` w current i snapshot. Zwraca logiczne `current/.../single.json` bez prefiksu extended-length. Kompaktowanie, transakcja registry, progress, cancellation, state-only reuse, hydration i publication_result pozostały w dotychczasowych miejscach.

## MARKDOWN_REFERENCE

CONTRACT_PROVED: `generate_llm_markdown` przyjmuje opcjonalny keyword-only `json_filename`. Facade przekazuje `single.json` przez `current_json.name` i `snapshot_json.name`. Test end-to-end potwierdza odsyłacz `Refer to `single.json`` w obu plikach Markdown. Istniejące dwa testy samodzielnego generatora z nazwami legacy przeszły, co potwierdza zachowanie domyślnego wyprowadzania nazwy JSON.

## REPOSITORY_ISOLATION_WITNESS

CONTRACT_PROVED: dwa repozytoria o basename `same` i takim samym target filename tworzą różne ścieżki current. Rzeczywiste raporty zachowują własne `file`, pełny zestaw bundle i snapshoty, bez nadpisania pierwszego raportu przez drugi.

## SCOPE_AND_SNAPSHOT_ISOLATION

CONTRACT_PROVED: `core/alpha.py` i `core/beta.py` zapisują osobne scope; druga analiza nie zmienia pierwszego current ani historycznego snapshotu. Powtórzenie analizy pierwszego pliku utrzymuje jego current path i dodaje drugi snapshot; snapshoty drugiego pliku pozostają bez zmian. Test end-to-end sprawdza JSON, graph analytics oraz Markdown w obu lokalizacjach.

## PRESERVED_REUSE_AND_CANCELLATION

CODE_PATH_PROVED: testy `test_live_single_file_reuse.py` zachowały asercje dotyczące zakazu zbędnej reanalizy, liczby hydration calls, publication_result, writer lease, LIVE publication i cancellation. Zmieniły się tylko asercje ścieżek/odczytu przez adapter. Grep po starych nazwach w testach pozostawia wyłącznie dwa fixtures `test_reporting_llm.py` dla samodzielnych wywołań generatora. Nie zmieniano testów resolverów MCP.

## TEST_RESULTS

Projektowy CPython 3.15.2: `.venv/Scripts/python.exe -m pytest tests/test_single_file_report_paths.py tests/test_live_single_file_reuse.py tests/test_report_paths.py tests/test_mcp_regressions.py::test_single_file_report_is_written_end_to_end tests/test_reporting_llm.py -q` → 53 passed, 1 skipped (wariant non-Windows), 2 ostrzeżenia zależności w 30.83 s. `git diff --check` dla zmienionych plików: bez błędów. Bez produkcyjnego FULL, restartu, stagingu, commitu i push.

## REMAINING_LIMITATIONS

Runtime MCP nie został przeładowany ani zweryfikowany. Resolverów MCP, GUI i CLI nie migrowano w tym etapie; mogą nadal wybierać stare nazwy/ścieżki. PASS dotyczy single-file writera i wskazanych testów, nie całego R01-I2.

## EXACT_DIFFS

FILES_CHANGED:
- contextor/core/api/facade.py
- contextor/core/reporting_layer/reporting_llm.py
- tests/test_live_single_file_reuse.py
- tests/test_mcp_regressions.py
- tests/test_single_file_report_paths.py

FULL_DIFF:

```diff
diff --git a/contextor/core/api/facade.py b/contextor/core/api/facade.py
index fe704d0..9cccf96 100644
--- a/contextor/core/api/facade.py
+++ b/contextor/core/api/facade.py
@@ -19,7 +19,7 @@ from contextor.core.graph.graph import build_graph
 from contextor.core.graph.incremental import get_cached_graph
 from contextor.core.graph.metrics import compute_graph_metrics
 from contextor.core.hotspots import detect_hotspots
-from contextor.core.paths import DEFAULT_IGNORED_DIRS, current_report_dir, new_report_run_id, output_dir, repo_key, state_dir
+from contextor.core.paths import DEFAULT_IGNORED_DIRS, current_report_dir, new_report_run_id, report_io_path, repo_key, snapshot_report_dir, state_dir
 from contextor.core.reference.engine import reset_caches
 from contextor.core.reference.index import assemble_reference_index_or_fallback
 from contextor.core.runtime_trace import trace_event
@@ -2353,8 +2353,7 @@ class ContextorFacade:
         if log:
             log("Creating report for file...")
 
-        from datetime import datetime
-        datestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
+        run_id = new_report_run_id()
 
         from contextor.core.reporting_engine.dictionary import IndexDictionary
 
@@ -2363,15 +2362,13 @@ class ContextorFacade:
             index_dict = IndexDictionary(registry)
             report = generate_single_file_report(ctx, len(modules), index_dict=index_dict)
 
-        # Named after the module path, not the bare stem: two files called
-        # 'engine.py' in different packages used to overwrite each other.
-        try:
-            relative = file.resolve().relative_to(Path(repo_root).resolve())
-            slug = ".".join(relative.with_suffix("").parts)
-        except ValueError:
-            slug = file.stem
-
-        output = str(output_dir() / f"single_{slug}.json")
+        current_dir = current_report_dir(root_resolved, "single_file", file)
+        snapshot_dir = snapshot_report_dir(root_resolved, run_id, "single_file", file)
+        current_io_dir = report_io_path(current_dir)
+        snapshot_io_dir = report_io_path(snapshot_dir)
+        output = str(current_dir / "single.json")
+        current_json = current_io_dir / "single.json"
+        snapshot_json = snapshot_io_dir / current_json.name
         from contextor.core.reporting_engine.dictionary import compact_recursively
         progress.begin("Writing JSON report snapshots")
         compact_report = compact_recursively(
@@ -2382,9 +2379,7 @@ class ContextorFacade:
         )
         compact_report["module_name"] = report["module_name"]
         progress.enter_non_cancellable_phase()
-        save_single_file_report(compact_report, output)
-        snapshot_dir = output_dir() / f"{Path(repo_root).resolve().name}_{datestamp}"
-        snapshot_json = snapshot_dir / f"single_{slug}.json"
+        save_single_file_report(compact_report, str(current_json))
         save_single_file_report(compact_report, str(snapshot_json))
 
 
@@ -2435,13 +2430,13 @@ class ContextorFacade:
                 scope_modules=scope_mods,
                 progress_callback=progress.items,
             )
-            ga_output = str(output_dir() / f"single_{slug}_graph_analytics.json")
+            ga_output = str(current_io_dir / "graph_analytics.json")
             import json as _json
             with open(ga_output, "w", encoding="utf-8") as f_ga:
                 _json.dump(ga_data, f_ga, indent=2, ensure_ascii=False)
-            snapshot_dir.mkdir(parents=True, exist_ok=True)
+            snapshot_io_dir.mkdir(parents=True, exist_ok=True)
             with open(
-                snapshot_dir / f"single_{slug}_graph_analytics.json",
+                snapshot_io_dir / "graph_analytics.json",
                 "w",
                 encoding="utf-8",
             ) as f_ga:
@@ -2451,11 +2446,11 @@ class ContextorFacade:
                 log(f"[WARNING] graph_analytics skipped for single file: {_ga_err}")
 
         progress.begin("Writing Markdown context")
-        md_output = str(output_dir() / f"single_{slug}_llm_context.md")
-        generate_llm_markdown(report, md_output)
+        generate_llm_markdown(report, str(current_io_dir / "llm_context.md"), json_filename=current_json.name)
         generate_llm_markdown(
             report,
-            str(snapshot_dir / f"single_{slug}_llm_context.md"),
+            str(snapshot_io_dir / "llm_context.md"),
+            json_filename=snapshot_json.name,
         )
 
         progress.begin("Finalizing single-file analysis")
diff --git a/contextor/core/reporting_layer/reporting_llm.py b/contextor/core/reporting_layer/reporting_llm.py
index 238291e..227f72b 100644
--- a/contextor/core/reporting_layer/reporting_llm.py
+++ b/contextor/core/reporting_layer/reporting_llm.py
@@ -51,7 +51,7 @@ def _format_git_context(git_ctx: dict) -> str:
     )
 
 
-def generate_llm_markdown(single_file_report: dict, output_path: str):
+def generate_llm_markdown(single_file_report: dict, output_path: str, *, json_filename: str | None = None):
     """
     Transforms the JSON single file report into a Markdown context bundle.
     """
@@ -65,7 +65,11 @@ def generate_llm_markdown(single_file_report: dict, output_path: str):
     entry_chains = llm_summary.get("entry_chains", [])
     git_ctx = llm_summary.get("git_context", {})
 
-    json_name = Path(output_path).name.replace("_llm_context.md", ".json")
+    json_name = (
+        json_filename
+        if json_filename is not None
+        else Path(output_path).name.replace("_llm_context.md", ".json")
+    )
 
     content = f"""# Module Context Bundle: `{module_name}`
 Generated: {datetime.now().isoformat()}
diff --git a/tests/test_live_single_file_reuse.py b/tests/test_live_single_file_reuse.py
index 93012e1..b8429dd 100644
--- a/tests/test_live_single_file_reuse.py
+++ b/tests/test_live_single_file_reuse.py
@@ -14,6 +14,7 @@ from contextor.core.reporting_engine.canonical_artifacts import (
     canonical_artifact_report,
 )
 from contextor.core.api.facade import ContextorFacade
+from contextor.core.paths import current_report_dir, report_io_path
 
 
 def test_canonical_artifact_report_preserves_consumers_and_usage():
@@ -61,7 +62,7 @@ def test_single_file_reuses_snapshot_without_global_reanalysis(
 
     output = ContextorFacade.analyze_single_file(str(target), str(sample_repo))
 
-    assert output.endswith("single_core.alpha.json")
+    assert Path(output) == current_report_dir(sample_repo, "single_file", target) / "single.json"
 
 
 @pytest.mark.parametrize("cancel_before_commit", [True, False])
@@ -128,7 +129,7 @@ def test_single_file_state_only__cancellation_respects_commit_boundary(
             progress_callback=progress_callback,
         )
         assert len(writes) == 2
-        report = json.loads(Path(output).read_text(encoding="utf-8"))
+        report = json.loads(report_io_path(output).read_text(encoding="utf-8"))
         assert report["module_name"] == "core.alpha"
         assert report["module_id"]
 
@@ -213,7 +214,7 @@ def test_single_file_fallback__cancellation_respects_commit_boundary(
             progress_callback=progress_callback,
         )
         assert len(writes) == 2
-        report = json.loads(Path(output).read_text(encoding="utf-8"))
+        report = json.loads(report_io_path(output).read_text(encoding="utf-8"))
         assert report["module_name"] == "core.alpha"
         assert report["module_id"]
 
@@ -248,7 +249,7 @@ def test_single_file_changed_target_falls_back_to_incremental_engine(
 
     output = ContextorFacade.analyze_single_file(str(target), str(sample_repo))
 
-    assert output.endswith("single_core.alpha.json")
+    assert Path(output) == current_report_dir(sample_repo, "single_file", target) / "single.json"
     assert calls == 1
 
 
@@ -281,7 +282,7 @@ def test_single_file_reports_accepted_recovery_without_changing_string_return(
     )
 
     assert isinstance(output, str)
-    assert output.endswith("single_core.alpha.json")
+    assert Path(output) == current_report_dir(sample_repo, "single_file", target) / "single.json"
     assert published == [True]
     assert publication == {
         "status": "recovery_required", "revision": 17,
@@ -351,7 +352,7 @@ def test_scoped_single_file_publishes_to_real_live_server_under_writer_lease(
             str(target), str(sample_repo), publication_result=publication,
             progress_callback=progress_callback,
         )
-        assert output.endswith("single_core.alpha.json")
+        assert Path(output) == current_report_dir(sample_repo, "single_file", target) / "single.json"
         assert observed == ["publish", "lease_held"]
         assert publication["status"] == "success", publication
         assert publication["revision"] == initial_revision + 1
@@ -359,7 +360,7 @@ def test_scoped_single_file_publishes_to_real_live_server_under_writer_lease(
             assert cancelled_callbacks
         else:
             assert not cancelled_callbacks
-        assert Path(output).is_file()
+        assert report_io_path(output).is_file()
     finally:
         client.request("shutdown")
         server_thread.join(timeout=5)
@@ -445,7 +446,7 @@ def test_scoped_single_file_reports_already_installed_ack_under_writer_lease(
         publication_result=publication,
     )
 
-    assert output.endswith("single_core.alpha.json")
+    assert Path(output) == current_report_dir(sample_repo, "single_file", target) / "single.json"
     assert observed == [
         {
             "origin": "scoped_analysis",
@@ -501,7 +502,7 @@ def test_single_file_resync_state_rejects_state_only_path(
 
     output = ContextorFacade.analyze_single_file(str(target), str(sample_repo))
 
-    assert output.endswith("single_core.alpha.json")
+    assert Path(output) == current_report_dir(sample_repo, "single_file", target) / "single.json"
     assert hydrate_calls == 1
 
 
@@ -523,4 +524,4 @@ def test_layer_reuses_snapshot_without_global_reanalysis(
         str(sample_repo), str(sample_repo / "core")
     )
 
-    assert pattern.endswith(f"{sample_repo.name}_core_*.json")
+    assert Path(pattern) == current_report_dir(sample_repo, "layer", sample_repo / "core") / "*.json"
diff --git a/tests/test_mcp_regressions.py b/tests/test_mcp_regressions.py
index 2ce3287..7d2bb63 100644
--- a/tests/test_mcp_regressions.py
+++ b/tests/test_mcp_regressions.py
@@ -2809,30 +2809,35 @@ def test_mcp_analysis_worker_forwards_per_run_excludes(tmp_path, monkeypatch):
 
 
 def test_single_file_report_is_written_end_to_end(sample_repo, isolated_dirs):
-    target = sample_repo / "core" / "alpha.py"
+    from contextor.core.paths import current_report_dir, report_io_path, report_scope_dir
 
+    target = sample_repo / "core" / "alpha.py"
     output = Path(ContextorFacade.analyze_single_file(str(target), str(sample_repo)))
-
-    assert output.is_file()
-    assert output.name == "single_core.alpha.json"
-    assert output.with_name("single_core.alpha_graph_analytics.json").is_file()
-    assert output.with_name("single_core.alpha_llm_context.md").is_file()
-    report = json.loads(output.read_text(encoding="utf-8"))
+    current = current_report_dir(sample_repo, "single_file", target)
+    assert output == current / "single.json"
+    io_output = report_io_path(output)
+    assert io_output.is_file()
+    assert output.name == "single.json"
+    assert io_output.with_name("graph_analytics.json").is_file()
+    markdown = io_output.with_name("llm_context.md")
+    assert markdown.is_file()
+    assert "Refer to `single.json`" in markdown.read_text(encoding="utf-8")
+    report = json.loads(io_output.read_text(encoding="utf-8"))
     assert Path(report["file"]).resolve() == target.resolve()
     assert report["module_id"]
     assert report["module_name"] == "core.alpha"
     assert report["generated_at"]
     snapshots = [
         path
-        for path in output.parent.glob(f"{sample_repo.name}_*")
+        for path in report_io_path(report_scope_dir(sample_repo, "single_file", target) / "snapshots").iterdir()
         if path.is_dir()
     ]
     assert len(snapshots) == 1
-    assert (snapshots[0] / output.name).is_file()
-    assert (
-        snapshots[0] / "single_core.alpha_graph_analytics.json"
-    ).is_file()
-    assert (snapshots[0] / "single_core.alpha_llm_context.md").is_file()
+    snapshot = snapshots[0]
+    assert {path.name for path in snapshot.iterdir()} == {"single.json", "graph_analytics.json", "llm_context.md"}
+    assert json.loads((snapshot / "single.json").read_text(encoding="utf-8")) == report
+    assert json.loads((snapshot / "graph_analytics.json").read_text(encoding="utf-8")) == json.loads(io_output.with_name("graph_analytics.json").read_text(encoding="utf-8"))
+    assert "Refer to `single.json`" in (snapshot / "llm_context.md").read_text(encoding="utf-8")
 
 
 def test_semantic_artifact_diff_reports_signature_changes():
diff --git a/tests/test_single_file_report_paths.py b/tests/test_single_file_report_paths.py
new file mode 100644
index 0000000..20c0726
--- /dev/null
+++ b/tests/test_single_file_report_paths.py
@@ -0,0 +1,81 @@
+import json
+from pathlib import Path
+
+from contextor.core.api.facade import ContextorFacade
+from contextor.core.paths import current_report_dir, report_io_path, report_scope_dir
+
+
+def _read_report(path):
+    return json.loads(report_io_path(path).read_text(encoding="utf-8"))
+
+
+def _snapshots(root, target):
+    directory = report_io_path(report_scope_dir(root, "single_file", target) / "snapshots")
+    return {path.name: path for path in directory.iterdir() if path.is_dir()}
+
+
+def _assert_bundle(directory):
+    directory = report_io_path(directory)
+    assert {path.name for path in directory.iterdir()} == {"single.json", "graph_analytics.json", "llm_context.md"}
+    assert "Refer to `single.json`" in (directory / "llm_context.md").read_text(encoding="utf-8")
+
+
+def test_single_file_reports_isolate_equal_repository_names(isolated_dirs, monkeypatch):
+    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
+    first = isolated_dirs / "first" / "same"
+    second = isolated_dirs / "second" / "same"
+    targets = {}
+    for root, value in ((first, 10), (second, 20)):
+        root.mkdir(parents=True)
+        target = root / "module.py"
+        target.write_text(f"def value():\n    return {value}\n", encoding="utf-8")
+        targets[root] = target
+    outputs = {}
+    original_reports = {}
+    for root in (first, second):
+        target = targets[root]
+        output = Path(ContextorFacade.analyze_single_file(str(target), str(root)))
+        assert output == current_report_dir(root, "single_file", target) / "single.json"
+        report = _read_report(output)
+        assert Path(report["file"]).resolve() == target.resolve()
+        outputs[root] = output
+        original_reports[root] = report
+    assert outputs[first] != outputs[second]
+    for root in (first, second):
+        target = targets[root]
+        assert _read_report(outputs[root]) == original_reports[root]
+        _assert_bundle(outputs[root].parent)
+        snapshots = _snapshots(root, target)
+        assert len(snapshots) == 1
+        snapshot = next(iter(snapshots.values()))
+        _assert_bundle(snapshot)
+        assert _read_report(snapshot / "single.json") == original_reports[root]
+
+
+def test_single_file_scope_and_snapshot_isolation(sample_repo, isolated_dirs, monkeypatch):
+    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
+    first = sample_repo / "core" / "alpha.py"
+    second = sample_repo / "core" / "beta.py"
+    first_output = Path(ContextorFacade.analyze_single_file(str(first), str(sample_repo)))
+    first_report = _read_report(first_output)
+    first_snapshots = _snapshots(sample_repo, first)
+    assert len(first_snapshots) == 1
+    second_output = Path(ContextorFacade.analyze_single_file(str(second), str(sample_repo)))
+    assert first_output != second_output
+    assert _read_report(first_output) == first_report
+    second_report = _read_report(second_output)
+    assert Path(second_report["file"]).resolve() == second.resolve()
+    assert _snapshots(sample_repo, first) == first_snapshots
+    second_snapshots = _snapshots(sample_repo, second)
+    assert len(second_snapshots) == 1
+    repeated_output = Path(ContextorFacade.analyze_single_file(str(first), str(sample_repo)))
+    assert repeated_output == first_output
+    repeated_snapshots = _snapshots(sample_repo, first)
+    assert len(repeated_snapshots) == 2
+    assert first_snapshots.keys() < repeated_snapshots.keys()
+    original_snapshot = next(iter(first_snapshots.values()))
+    assert _read_report(original_snapshot / "single.json") == first_report
+    assert _read_report(second_output) == second_report
+    assert _snapshots(sample_repo, second) == second_snapshots
+    for directory in (first_output.parent, second_output.parent, *repeated_snapshots.values(), *second_snapshots.values()):
+        _assert_bundle(directory)
```
