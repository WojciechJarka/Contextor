# R01-FINAL-F1 — test contract and fixture corrections

## FIXTURE_CONTRACT_CORRECTIONS

- DIRECT_EVIDENCE: `test_get_layer_isolation_registry_reuse.py` now creates the requested layer directory and all three `get_canonical_report` mocks accept keyword arguments. Existing exact payload parity, engine and registry call assertions remain.
- DIRECT_EVIDENCE: cycle FULL integration tests now locate current and snapshot reports through `current_report_dir`, `report_scope_dir`, and `report_io_path`. Their report-name expectations match the repository-scoped layout. The synthetic semantic-report write failure targets `cycle_semantics.json` and records the intercepted path.
- DIRECT_EVIDENCE: layer state-only test registers an isolated repository and supplies compact and bound report objects to the mocked binding boundary. Full engine hydration remains prohibited by its existing assertion.

## PRESERVED_SEMANTIC_ASSERTIONS

- CODE_PATH_PROVED: cycle semantics, freshness, source fingerprint, publication binding, and materialization assertions were not edited. The layer test now asserts one binding invocation with the compact object and verifies the bound object reaches the layer pipeline.
- CODE_PATH_PROVED: the module-scope package reference parity fixture retains its FULL, incremental, and parity operations. Process pool configuration was not changed.

## MODULE_SCOPE_STORAGE_ISOLATION

- DIRECT_EVIDENCE: the module-scope fixture now sets cache, state, output, and registry roots inside its `tmp_path_factory` parent and patches registry/private-storage resolver hooks only within `pytest.MonkeyPatch.context()`. Global autouse fixtures and production storage routing remain unchanged.

## TEST_RESULTS

- `.venv/Scripts/python.exe -m pytest tests/mcp/tools/test_get_layer_isolation_registry_reuse.py tests/test_cycle_semantics_full_integration.py tests/test_layer_state_only_hydration.py tests/test_package_reference_detail_parity.py -q --tb=long`: **46 passed in 24.33s**.
- `git diff --check` on all four changed test files: passed. Git emitted line-ending conversion notices only.

## REMAINING_FAILURES

NONE in the requested focused set. The full pytest suite was not run.

## FILES_CHANGED

- `tests/mcp/tools/test_get_layer_isolation_registry_reuse.py`
- `tests/test_cycle_semantics_full_integration.py`
- `tests/test_layer_state_only_hydration.py`
- `tests/test_package_reference_detail_parity.py`

## EXACT_DIFFS / FULL_DIFF

```diff
diff --git a/tests/mcp/tools/test_get_layer_isolation_registry_reuse.py b/tests/mcp/tools/test_get_layer_isolation_registry_reuse.py
index 19818c9..63cb74f 100644
--- a/tests/mcp/tools/test_get_layer_isolation_registry_reuse.py
+++ b/tests/mcp/tools/test_get_layer_isolation_registry_reuse.py
@@ -31,6 +31,7 @@ class _Registry:
 
 
 def _report(tmp_path):
+    (tmp_path / "layer").mkdir()
     report = tmp_path / "repo_layer_graph_analytics.json"
     report.write_text(
         json.dumps(
@@ -80,7 +81,7 @@ def test_dedicated_report_reuses_fresh_live_registry_with_exact_payload_parity(
     monkeypatch.setattr(
         layer_isolation_module.report_helpers,
         "get_canonical_report",
-        lambda _root, _filename: report,
+        lambda _root, _filename, **kwargs: report,
     )
     monkeypatch.setattr(layer_isolation_module.query_helpers, "read_registries", read_registries)
     monkeypatch.setattr(layer_isolation_module.mcp_runtime, "get_or_init_engine", lambda _root: None)
@@ -141,7 +142,7 @@ def test_dedicated_report_falls_back_when_live_registry_is_not_usable(
         calls["registries"] += 1
         return fallback
 
-    monkeypatch.setattr(layer_isolation_module.report_helpers, "get_canonical_report", lambda _root, _filename: report)
+    monkeypatch.setattr(layer_isolation_module.report_helpers, "get_canonical_report", lambda _root, _filename, **kwargs: report)
     monkeypatch.setattr(layer_isolation_module.mcp_runtime, "get_or_init_engine", get_engine)
     monkeypatch.setattr(layer_isolation_module.query_helpers, "read_registries", read_registries)
 
@@ -167,7 +168,7 @@ def test_dedicated_report_falls_back_when_live_acquisition_is_unavailable(
         calls["registries"] += 1
         return fallback
 
-    monkeypatch.setattr(layer_isolation_module.report_helpers, "get_canonical_report", lambda _root, _filename: report)
+    monkeypatch.setattr(layer_isolation_module.report_helpers, "get_canonical_report", lambda _root, _filename, **kwargs: report)
     monkeypatch.setattr(layer_isolation_module.mcp_runtime, "get_or_init_engine", get_engine)
     monkeypatch.setattr(layer_isolation_module.query_helpers, "read_registries", read_registries)
 
diff --git a/tests/test_cycle_semantics_full_integration.py b/tests/test_cycle_semantics_full_integration.py
index 035ad1b..39763c1 100644
--- a/tests/test_cycle_semantics_full_integration.py
+++ b/tests/test_cycle_semantics_full_integration.py
@@ -20,7 +20,7 @@ from contextor.core.cycle_semantics.materialization import materialize_cycle_sem
 from contextor.core.errors import AnalysisCancelled
 from contextor.core.live_state.hydration import hydrate_repository_engine
 from contextor.core.live_state.store import read_metadata
-from contextor.core.paths import repo_cache_dir
+from contextor.core.paths import current_report_dir, repo_cache_dir, report_io_path, report_scope_dir
 from contextor.core.symbol_engine.indexer import index_repository
 
 
@@ -291,30 +291,30 @@ def test_d3_full_cancellation_not_swallowed(pair_repo, monkeypatch) -> None:
 
 def test_d3_report_contract_unchanged(pair_repo) -> None:
     state, result = _run_full(pair_repo)
-    output = pair_repo.parent / "output"
-    reports = sorted(output.rglob("*.json"))
+    output = report_io_path(current_report_dir(pair_repo))
+    reports = sorted(report_io_path(report_scope_dir(pair_repo)).rglob("*.json"))
     assert reports
     assert state.cycles_state == "fresh" and state.cycles
     assert result.cycles == state.cycles
     legacy_reports = [
         report for report in reports
-        if not report.name.endswith("_cycle_semantics.json")
+        if report.name != "cycle_semantics.json"
     ]
     assert legacy_reports
     assert all(
         "cycle_semantics" not in report.read_text(encoding="utf-8")
         for report in legacy_reports
     )
-    assert (output / "repo_cycle_semantics.json").is_file()
-    assert (output / "repo_structure.json").is_file()
-    assert (output / "repo_name_collisions.json").is_file()
-    assert (output / "repo_summary.json").is_file()
+    assert (output / "cycle_semantics.json").is_file()
+    assert (output / "structure.json").is_file()
+    assert (output / "name_collisions.json").is_file()
+    assert (output / "summary.json").is_file()
 
 
 def _semantic_report_paths(root: Path) -> tuple[Path, Path]:
-    output = root.parent / "output"
-    canonical = output / "repo_cycle_semantics.json"
-    dated = list(output.glob("repo_*/repo_cycle_semantics.json"))
+    canonical = report_io_path(current_report_dir(root) / "cycle_semantics.json")
+    snapshots = report_io_path(report_scope_dir(root) / "snapshots")
+    dated = sorted(snapshots.glob("*/cycle_semantics.json"))
     assert len(dated) == 1
     return canonical, dated[0]
 
@@ -412,7 +412,7 @@ def test_d4a_optional_report_projection_failure(pair_repo, monkeypatch) -> None:
     assert report["status"] == "projection_unavailable"
     assert report["projection"] is None
     assert report["semantic_evidence"]["available"] is True
-    assert (pair_repo.parent / "output" / "repo_structure.json").is_file()
+    assert report_io_path(current_report_dir(pair_repo) / "structure.json").is_file()
 
 
 def test_d4a_optional_report_write_failure_preserves_legacy_reports(
@@ -421,18 +421,22 @@ def test_d4a_optional_report_write_failure_preserves_legacy_reports(
     import contextor.core.reporting_engine.io_manager as io_manager
 
     original = io_manager.save_json
+    failed_paths = []
 
     def fail_semantic_only(data, path, **kwargs):
-        if str(path).endswith("_cycle_semantics.json"):
+        if Path(path).name == "cycle_semantics.json":
+            failed_paths.append(Path(path))
             raise OSError("synthetic semantic report write failure")
         return original(data, path, **kwargs)
 
     monkeypatch.setattr(io_manager, "save_json", fail_semantic_only)
     state, result = _run_full(pair_repo)
-    output = pair_repo.parent / "output"
+    output = report_io_path(current_report_dir(pair_repo))
     assert state.cycles_state == "fresh" and state.cycles
     assert state.cycle_semantics_state == "fresh"
     assert result.cycles == state.cycles
-    assert (output / "repo_structure.json").is_file()
-    assert (output / "repo_summary.json").is_file()
-    assert not (output / "repo_cycle_semantics.json").exists()
+    assert (output / "structure.json").is_file()
+    assert (output / "summary.json").is_file()
+    assert not (output / "cycle_semantics.json").exists()
+    assert failed_paths
+    assert failed_paths[0].name == "cycle_semantics.json"
diff --git a/tests/test_layer_state_only_hydration.py b/tests/test_layer_state_only_hydration.py
index 6196b07..0f12ddf 100644
--- a/tests/test_layer_state_only_hydration.py
+++ b/tests/test_layer_state_only_hydration.py
@@ -7,6 +7,7 @@ import contextor.core.live_state.hydration as hydration
 from contextor.core.analysis.state_manager import RepositoryAnalysisState
 from contextor.core.domain.module import Module
 from contextor.core.repository_identity import RepositoryIdentity
+from contextor.core.repository_identity import ensure_repository_identity
 
 
 def _state(tmp_path):
@@ -84,9 +85,10 @@ def test_full_hydrator_still_constructs_an_incremental_engine(tmp_path, monkeypa
     assert len(calls) == 1
 
 
-def test_layer_uses_state_directly_without_full_engine_hydration(tmp_path, monkeypatch):
+def test_layer_uses_state_directly_without_full_engine_hydration(tmp_path, monkeypatch, isolated_dirs):
     layer = tmp_path / "layer"
     layer.mkdir()
+    ensure_repository_identity(tmp_path)
     state = _state(layer)
     resolved = hydration.AuthoritativeRepositoryState(
         state=state, client=None, revision=3, source="snapshot", cache_dir=tmp_path / "cache"
@@ -103,9 +105,28 @@ def test_layer_uses_state_directly_without_full_engine_hydration(tmp_path, monke
     monkeypatch.setattr(facade, "canonical_artifact_report", lambda artifacts: {"artifacts": artifacts})
     monkeypatch.setattr(facade, "compact_artifact_report", lambda *args: {})
     monkeypatch.setattr(facade, "build_report_header", lambda *args: {})
-    monkeypatch.setattr(facade, "slice_report_for_layer", lambda **kwargs: {"summary": kwargs["global_summary"]})
+    compact = {"artifacts": {}}
+    bound = {"artifacts": {}, "_format_version": "4"}
+    binding_calls = []
+    monkeypatch.setattr(
+        facade,
+        "slice_report_for_layer",
+        lambda **kwargs: {"summary": kwargs["global_summary"], "artifacts_compact": compact},
+    )
+
+    def bind(report, registry, modules):
+        binding_calls.append(report)
+        assert report is compact
+        assert modules is state.modules
+        return bound
+
+    monkeypatch.setattr(facade, "bind_compact_artifact_report", bind)
     monkeypatch.setattr("contextor.core.reporting_engine.dictionary.IndexDictionary", lambda _: object())
-    monkeypatch.setattr("contextor.core.reporting_engine.layer_pipeline.execute_layer_pipeline", lambda *args, **kwargs: None)
+    def layer_pipeline(repo_name, layer_name, reports, **kwargs):
+        assert reports["artifacts_compact"] is bound
+
+    monkeypatch.setattr("contextor.core.reporting_engine.layer_pipeline.execute_layer_pipeline", layer_pipeline)
     monkeypatch.setattr("contextor.core.reporting_engine.io_manager.write_layer_reports", lambda **kwargs: None)
 
     facade.ContextorFacade.analyze_layer(str(tmp_path), str(layer))
+    assert binding_calls == [compact]
diff --git a/tests/test_package_reference_detail_parity.py b/tests/test_package_reference_detail_parity.py
index 21db0c0..4fc45ae 100644
--- a/tests/test_package_reference_detail_parity.py
+++ b/tests/test_package_reference_detail_parity.py
@@ -68,7 +68,26 @@ def retargeted_states(tmp_path_factory):
         path.write_bytes(content)
 
     with pytest.MonkeyPatch.context() as patch:
-        patch.setenv("CONTEXTOR_CACHE_DIR", str(parent / "cache"))
+        from contextor.core import paths, repository_storage
+        from contextor import mcp_backend_state
+        from tests.registry_process_isolation import isolated_registry_root
+
+        for variable, name in (
+            ("CONTEXTOR_CACHE_DIR", "cache"),
+            ("CONTEXTOR_STATE_DIR", "state"),
+            ("CONTEXTOR_OUTPUT_DIR", "output"),
+            ("CONTEXTOR_REGISTRY_DIR", "registries"),
+        ):
+            patch.setenv(variable, str(parent / name))
+
+        patch.setattr(repository_storage, "_resolve_repository_registry_root", isolated_registry_root)
+        patch.setattr(paths, "_resolve_app_cache_dir", paths._legacy_app_cache_dir)
+        patch.setattr(paths, "_resolve_runtime_logs_dir", paths._legacy_runtime_logs_dir)
+        patch.setattr(
+            mcp_backend_state,
+            "_resolve_backend_state_dir",
+            mcp_backend_state._legacy_backend_state_dir,
+        )
         baseline_state = _run_full(root)
         hydrated = hydrate_repository_engine(root)
         assert hydrated is not None
```
