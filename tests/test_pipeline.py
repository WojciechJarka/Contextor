"""
End-to-end checks over a small synthetic repository.
"""

import ast
import json
from pathlib import Path

import pytest

from contextor.core.api import facade
from contextor.core.api.facade import ContextorFacade
from contextor.core.paths import current_report_dir, new_report_run_id, report_io_path, report_scope_dir, snapshot_report_dir
from contextor.core.repository_identity import ensure_repository_identity
from contextor.core.graph.cycles import detect_cycles
from contextor.core.graph.graph import build_graph
from contextor.core import reporting_engine
from contextor.core.reporting_engine import artifact_pipeline, layer_pipeline
from contextor.core.reporting_engine import io_manager
from contextor.core.symbol_engine.indexer import build_index
from contextor.core.validator.collisions import validate_name_collisions


def test_index_finds_every_source_file(sample_repo, isolated_dirs):
    modules = build_index(str(sample_repo))

    assert set(modules) == {
        "core.__init__",
        "core.alpha",
        "core.beta",
        "core.gamma",
        "ui.__init__",
        "ui.app",
    }


def test_index_excludes_selected_python_subtree(sample_repo, isolated_dirs):
    modules = build_index(str(sample_repo), excludes=["core"])

    assert modules
    assert all(not module_name.startswith("core.") for module_name in modules)
    assert "ui.app" in modules


def test_index_never_writes_into_the_analyzed_repository(sample_repo, isolated_dirs):
    """
    Contextor advertises read-only analysis; the per-file cache used to
    create '.contextor_cache' inside the inspected project.
    """

    before = {p.relative_to(sample_repo) for p in sample_repo.rglob("*")}

    build_index(str(sample_repo))

    after = {p.relative_to(sample_repo) for p in sample_repo.rglob("*")}

    assert after == before


def test_graph_records_hard_dependencies(sample_repo, isolated_dirs):
    graph = build_graph(build_index(str(sample_repo)))

    assert "core.beta" in graph.hard_edges["core.alpha"]
    assert "core.alpha" in graph.hard_edges["ui.app"]


def test_graph_is_deterministic(sample_repo, isolated_dirs):
    modules = build_index(str(sample_repo))

    assert build_graph(modules).hard_edges == build_graph(modules).hard_edges


def test_import_cycle_is_detected(sample_repo, isolated_dirs):
    graph = build_graph(build_index(str(sample_repo)))

    cycles = detect_cycles(graph.hard_edges)

    assert any({"core.alpha", "core.beta"} <= set(c) for c in cycles)


def test_conflicting_definitions_are_reported_as_collisions(sample_repo, isolated_dirs):
    modules = build_index(str(sample_repo))

    collisions = validate_name_collisions(modules)

    helper = [c for c in collisions if "'helper'" in c.message]

    assert helper, "differing helper() implementations must collide"
    assert helper[0].is_identical is False
    assert set(helper[0].nodes) == {"core.beta", "core.gamma"}


def test_constant_collision_is_detected(sample_repo, isolated_dirs):
    collisions = validate_name_collisions(build_index(str(sample_repo)))

    assert any("'MAX_ITEMS'" in c.message for c in collisions)


def test_global_pipeline_forwards_run_identity_to_report_writer():
    pipeline_path = (
        Path(__file__).parents[1]
        / "contextor"
        / "core"
        / "reporting_engine"
        / "pipeline.py"
    )
    tree = ast.parse(pipeline_path.read_text(encoding="utf-8"))
    pipeline = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "execute_global_pipeline"
    )
    write_call = next(
        node
        for node in ast.walk(pipeline)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "write_global_reports"
    )

    forwarded = {keyword.arg: keyword.value for keyword in write_call.keywords}
    assert isinstance(forwarded["run_id"], ast.Name)
    assert forwarded["run_id"].id == "run_id"
    assert isinstance(forwarded["repo_path"], ast.Name)
    assert forwarded["repo_path"].id == "root_path"


def test_first_global_run_writes_current_and_identified_snapshot(
    sample_repo, isolated_dirs, monkeypatch
):
    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
    pipeline_results = []
    original_pipeline = facade.execute_global_pipeline

    def capture_pipeline(*args, **kwargs):
        result = original_pipeline(*args, **kwargs)
        pipeline_results.append(result)
        return result

    monkeypatch.setattr(facade, "execute_global_pipeline", capture_pipeline)

    ContextorFacade.analyze_project(str(sample_repo))

    current = report_io_path(current_report_dir(sample_repo))
    snapshots = [path for path in report_io_path(report_scope_dir(sample_repo) / "snapshots").iterdir() if path.is_dir()]
    assert len(snapshots) == 1
    assert (current / "summary.json").is_file()
    assert (snapshots[0] / "summary.json").is_file()
    assert (snapshots[0] / "summary.md").is_file()
    from contextor.core.report_identity import read_bound_report
    current_compact, _ = read_bound_report(current / "artifacts_compact.json", sample_repo)
    snapshot_compact, _ = read_bound_report(snapshots[0] / "artifacts_compact.json", sample_repo)
    assert current_compact == snapshot_compact
    assert current_compact["_format_version"] == "4"
    assert current_compact["report_identity"]["report_id"]
    assert current_compact["report_digest"]
    assert len(pipeline_results) == 1
    logical_current = current_report_dir(sample_repo)
    files = pipeline_results[0]["files"]
    assert files
    assert len(files) == len(set(files))
    assert all(Path(path).parent == logical_current for path in files)
    assert {report_io_path(path) for path in files} == {
        path for path in current.iterdir() if path.is_file()
    }
    assert str(logical_current / "summary.md") in files
    assert not any(Path(path).name == "report_diff.json" for path in files)


def test_automatic_high_risk_layer_has_bound_reports(isolated_dirs, monkeypatch):
    from contextor.core.report_identity import read_bound_report

    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
    root = isolated_dirs / "repo"
    layer = root / "dense"
    layer.mkdir(parents=True)
    (layer / "__init__.py").write_text("", encoding="utf-8")
    (layer / "a.py").write_text("from dense.b import value\ndef run():\n    return value()\n", encoding="utf-8")
    (layer / "b.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    for number in range(12):
        (root / f"isolated_{number}.py").write_text(f"value_{number} = {number}\n", encoding="utf-8")
    ContextorFacade.analyze_project(str(root))
    full_snapshots = list(report_io_path(report_scope_dir(root) / "snapshots").iterdir())
    assert len(full_snapshots) == 1
    run_id = full_snapshots[0].name
    current = report_io_path(current_report_dir(root, "automatic_layer", layer))
    snapshot = report_io_path(snapshot_report_dir(root, run_id, "automatic_layer", layer))
    summary = json.loads((current / "summary.json").read_text(encoding="utf-8"))
    assert summary["computation_mode"] == "full"
    current_report, _ = read_bound_report(current / "artifacts_compact.json", root)
    snapshot_report, _ = read_bound_report(snapshot / "artifacts_compact.json", root)
    assert current_report == snapshot_report
    assert current_report["_format_version"] == "4"
    assert current_report["artifacts"]
    assert not report_io_path(current_report_dir(root, "layer", layer)).exists()


def test_per_analysis_excludes_merge_with_gui_state_without_persisting(
    tmp_path, monkeypatch
):
    repo = tmp_path / "repo"
    repo.mkdir()
    saved = ["generated", "pkg/ignored.py"]
    monkeypatch.setattr(
        facade,
        "_load_excludes_for_repo",
        lambda _repo: (saved.copy(), {".git", ".venv"}),
    )

    excludes, ignored_dirs = facade._analysis_filters(
        str(repo), ["tests", "pkg\\ignored.py", str(repo / "legacy")]
    )

    assert excludes == ["generated", "pkg/ignored.py", "tests", "legacy"]
    assert ignored_dirs == {".git", ".venv"}
    assert saved == ["generated", "pkg/ignored.py"]


def test_per_analysis_excludes_reject_paths_outside_repository(
    tmp_path, monkeypatch
):
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setattr(
        facade, "_load_excludes_for_repo", lambda _repo: ([], set())
    )

    with pytest.raises(ValueError, match="outside the repository"):
        facade._analysis_filters(str(repo), [str(tmp_path / "other")])


def test_layer_report_writers_receive_scope_and_run_identity():
    root = Path(__file__).parents[1]
    targets = {
        root / "contextor" / "core" / "api" / "facade.py": "_analyze_layer_uncoordinated",
        root / "contextor" / "core" / "reporting_engine" / "pipeline.py": (
            "execute_global_pipeline"
        ),
    }

    for path, function_name in targets.items():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        function = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == function_name
        )
        calls = [
            node
            for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "write_layer_reports"
        ]
        assert calls
        for call in calls:
            forwarded = {keyword.arg: keyword.value for keyword in call.keywords}
            assert isinstance(forwarded["run_id"], ast.Name)
            assert forwarded["run_id"].id == "run_id"
            assert "datestamp" not in forwarded
            assert "layer_output_dir" not in forwarded
            assert isinstance(forwarded["repo_path"], ast.Name)
            if function_name == "_analyze_layer_uncoordinated":
                assert forwarded["repo_path"].id == "root_resolved"
                assert isinstance(forwarded["layer_path"], ast.Name)
                assert forwarded["layer_path"].id == "layer_resolved"
            else:
                assert forwarded["repo_path"].id == "root_path"
                target = forwarded["layer_path"]
                assert isinstance(target, ast.BinOp)
                assert isinstance(target.op, ast.Div)
                assert isinstance(target.left, ast.Call)
                assert isinstance(target.left.func, ast.Name)
                assert target.left.func.id == "Path"
                assert len(target.left.args) == 1
                assert isinstance(target.left.args[0], ast.Name)
                assert target.left.args[0].id == "root_path"
                assert isinstance(target.right, ast.Name)
                assert target.right.id == "layer"
                assert isinstance(forwarded["automatic"], ast.Constant)
                assert forwarded["automatic"].value is True

    facade_tree = ast.parse(
        (root / "contextor" / "core" / "api" / "facade.py").read_text(encoding="utf-8")
    )
    wrapper = next(
        node for node in ast.walk(facade_tree)
        if isinstance(node, ast.FunctionDef) and node.name == "analyze_layer"
    )
    coordinated_try = next(node for node in wrapper.body if isinstance(node, ast.Try))
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "acquire_full_analysis"
        for statement in wrapper.body
        for node in ast.walk(statement)
        if statement is not coordinated_try
    )
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "ContextorFacade"
        and node.func.attr == "_analyze_layer_uncoordinated"
        for statement in coordinated_try.body
        for node in ast.walk(statement)
    )
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "release_full_analysis"
        for statement in coordinated_try.finalbody
        for node in ast.walk(statement)
    )


def test_extracted_layer_pipeline_builds_analytics_and_status(monkeypatch):
    captured = {}

    def fake_graph_analytics(**kwargs):
        captured.update(kwargs)
        return {"scope": kwargs["scope"]}

    monkeypatch.setattr(
        layer_pipeline,
        "generate_graph_analytics_report",
        fake_graph_analytics,
    )
    reports = {
        "artifacts": {"artifacts": {}},
        "structure_raw": {
            "hard_edges": {"pkg.one": ["pkg.two"]},
            "soft_edges": {},
        },
        "summary": {
            "layer_modules": ["pkg.one", "pkg.two", 123],
            "layer_module_count": 2,
            "layer_cycles_count": 0,
            "hotspots": ["pkg.one"],
            "status": "WARNING",
            "computation_mode": "full",
        },
        "_index_dict": object(),
        "_global_artifact_data": {"artifacts": {"global": {}}},
    }

    status = layer_pipeline.execute_layer_pipeline("repo", "pkg", reports)

    assert reports["graph_analytics"] == {"scope": "layer"}
    assert captured["scope_modules"] == {"pkg.one", "pkg.two"}
    assert captured["hard_edges"] == {"pkg.one": ["pkg.two"]}
    assert captured["global_artifact_data"] is reports["_global_artifact_data"]
    assert status == {
        "layer": "pkg",
        "module_count": 2,
        "status": "WARNING",
        "cycles_count": 0,
        "hotspot_count": 1,
        "computation_mode": "full",
    }


def test_reporting_engine_keeps_layer_pipeline_as_public_package_api():
    assert reporting_engine.execute_layer_pipeline is (
        layer_pipeline.execute_layer_pipeline
    )


def test_artifact_pipeline_builds_all_views_from_one_full_report(monkeypatch):
    calls = {}
    full_report = {
        "artifacts": {"raw": {}},
        "_module_artifacts": {"pkg.one": {"run"}},
        "_usage_sidecar": {"run": ["pkg.two"]},
    }

    class Transaction:
        def __enter__(self):
            calls["in_registry_transaction"] = True
            return self

        def __exit__(self, *_args):
            calls["in_registry_transaction"] = False
            return False

    class FakeArtifactRegistry:
        def __init__(self, root_path):
            calls["registry_root"] = root_path

        def transaction(self):
            return Transaction()

        def sync_with_workspace(self, modules, artifacts):
            calls["sync"] = (modules, artifacts)

        def run_garbage_collector(self):
            calls["garbage_collected"] = True

    index = object()
    monkeypatch.setattr(
        artifact_pipeline,
        "generate_artifact_usage_report",
        lambda *args, **kwargs: full_report,
    )
    monkeypatch.setattr(
        artifact_pipeline,
        "collect_qualified_artifact_identities",
        lambda value: {"pkg.one::run"} if value else set(),
    )
    monkeypatch.setattr(
        artifact_pipeline,
        "PersistentIdentityRegistry",
        FakeArtifactRegistry,
    )
    monkeypatch.setattr(artifact_pipeline, "IndexDictionary", lambda _registry: index)
    monkeypatch.setattr(
        artifact_pipeline,
        "compact_artifact_report",
        lambda artifact_data, index_dict: {
            "same_source": artifact_data is full_report,
            "same_index": index_dict is index,
        },
    )
    monkeypatch.setattr(
        artifact_pipeline,
        "compact_structure_report",
        lambda structure, index_dict: {
            "structure": structure,
            "same_index": index_dict is index,
        },
    )
    def fake_bind(report, registry, modules):
        assert calls["in_registry_transaction"] is True
        assert isinstance(registry, FakeArtifactRegistry)
        assert set(modules) == {"pkg.one"}
        calls["bound"] = True
        return report

    monkeypatch.setattr(artifact_pipeline, "bind_compact_artifact_report", fake_bind)

    def fake_analytics(**kwargs):
        calls["analytics"] = kwargs
        return {"scope": kwargs["scope"]}

    monkeypatch.setattr(
        artifact_pipeline, "generate_graph_analytics_report", fake_analytics
    )

    result = artifact_pipeline.build_artifact_pipeline(
        modules={"pkg.one": object()},
        root_path="repo-root",
        runtime={"mode": "test"},
        report_header={"branch": "main"},
        structure_data={"hard_edges": {}},
        hard_edges={"pkg.one": {"pkg.two"}},
        soft_edges={},
    )

    assert result.artifact_data is full_report
    assert result.usage_sidecar == {"run": ["pkg.two"]}
    assert result.compact_artifact_data == {
        "same_source": True,
        "same_index": True,
    }
    assert result.compact_structure_data["same_index"] is True
    assert result.graph_analytics_data == {"scope": "global"}
    assert full_report["report_header"]["data_source"] == "artifacts"
    assert calls["sync"] == ({"pkg.one"}, {"pkg.one::run"})
    assert calls["garbage_collected"] is True
    assert calls["bound"] is True
    assert calls["analytics"]["artifact_data"] is full_report
    assert calls["analytics"]["index_dict"] is index


def test_consecutive_global_writes_diff_same_commit_worktree_states(
    isolated_dirs
):
    root = isolated_dirs / "repo"
    root.mkdir()
    ensure_repository_identity(root)
    output = report_io_path(current_report_dir(root))
    first = {
        "summary": {
            "report_header": {"commit_sha": "same"},
            "metrics": {"nodes": 10, "edges_total": 12},
            "debt_summary": {"hotspot_count": 2, "total_score": 3.0},
        }
    }
    second = {
        "summary": {
            "report_header": {"commit_sha": "same"},
            "metrics": {"nodes": 11, "edges_total": 14},
            "debt_summary": {"hotspot_count": 1, "total_score": 2.0},
        }
    }

    first_files = io_manager.write_global_reports(first, root, run_id=new_report_run_id())
    second_files = io_manager.write_global_reports(second, root, run_id=new_report_run_id())
    current = current_report_dir(root)
    assert set(first_files) == {str(current / "summary.json"), str(current / "summary.md")}
    assert set(second_files) == {*first_files, str(current / "report_diff.json")}
    assert all(report_io_path(path).is_file() for path in second_files)

    diff = json.loads((output / "report_diff.json").read_text(encoding="utf-8"))
    assert diff["classification"] == "IMPROVED"
    assert diff["comparison_basis"] == "consecutive_canonical_runs"
    assert diff["baseline"]["commit_sha"] == "same"
    assert diff["current"]["commit_sha"] == "same"
    assert diff["report_diff"]["metrics"]["nodes"]["delta"] == 1
    assert diff["report_diff"]["debt"]["hotspot_count"]["delta"] == -1


@pytest.mark.parametrize("failure_location", ["current", "snapshot"])
def test_global_writer_lists_only_successful_current_writes(isolated_dirs, monkeypatch, failure_location):
    root = isolated_dirs / "repo"
    root.mkdir()
    ensure_repository_identity(root)
    payload = {"summary": {"metrics": {}}, "cycle_semantics": {"status": "unavailable"}}
    current = current_report_dir(root)
    semantic_path = current / "cycle_semantics.json"
    io_manager.write_global_reports(payload.copy(), root, run_id=new_report_run_id())
    assert report_io_path(semantic_path).is_file()
    original_save = io_manager.save_json
    run_id = new_report_run_id()
    failed_path = (
        semantic_path if failure_location == "current"
        else snapshot_report_dir(root, run_id) / "cycle_semantics.json"
    )
    failures = []

    def fail_selected(report, path, **kwargs):
        if Path(path) == report_io_path(failed_path):
            failures.append(Path(path))
            raise OSError("synthetic optional write failure")
        return original_save(report, path, **kwargs)

    monkeypatch.setattr(io_manager, "save_json", fail_selected)
    files = io_manager.write_global_reports(payload.copy(), root, run_id=run_id)
    assert failures == [report_io_path(failed_path)]
    assert str(current / "summary.json") in files
    assert str(current / "summary.md") in files
    assert (str(semantic_path) in files) == (failure_location == "snapshot")
    assert report_io_path(semantic_path).is_file()
    assert all(Path(path).parent == current for path in files)
