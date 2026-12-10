import json

from contextor.core.paths import current_report_dir, new_report_run_id, report_io_path, snapshot_report_dir
from contextor.core.repository_identity import ensure_repository_identity
from contextor.core.reporting_engine.header import build_report_header
from contextor.core.reporting_engine.io_manager import write_layer_reports, write_global_reports


def test_build_report_header_fallback(tmp_path):
    header = build_report_header(str(tmp_path), "global")
    assert header["schema_version"] == "1.0"
    assert "generated_at" in header
    assert header["data_source"] == "global"
    assert header["commit_sha"] is None
    assert header["branch"] is None


def _registered_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    ensure_repository_identity(path)
    return path


def _read(directory, filename):
    return json.loads((report_io_path(directory) / filename).read_text(encoding="utf-8"))


def test_write_layer_reports(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    layer = root / "test_layer"
    layer.mkdir()
    run_id = new_report_run_id()
    reports = {"summary": {"status": "ok", "layer_module_count": 5}, "structure": {"hard_edges": []}, "metrics": {"density": 0.5}, "artifacts_compact": {"artifact_count": 10}, "graph_analytics": {"fan_in": 1}}
    write_layer_reports(root, layer, layer.name, reports, run_id=run_id)
    current = report_io_path(current_report_dir(root, "layer", layer))
    snapshot = report_io_path(snapshot_report_dir(root, run_id, "layer", layer))
    for key, payload in reports.items():
        for directory in (current, snapshot):
            assert _read(directory, f"{key}.json") == payload
    assert (current / "summary.md").is_file()
    assert (snapshot / "summary.md").is_file()


def test_write_layer_reports_has_stable_filenames(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    layer = root / "ui"
    layer.mkdir()
    first, second = new_report_run_id(), new_report_run_id()
    for run_id, status in ((first, "OK"), (second, "WARNING")):
        write_layer_reports(root, layer, layer.name, {"summary": {"status": status}}, run_id=run_id)
    current = report_io_path(current_report_dir(root, "layer", layer))
    first_snapshot = report_io_path(snapshot_report_dir(root, first, "layer", layer))
    second_snapshot = report_io_path(snapshot_report_dir(root, second, "layer", layer))
    assert {path.name for path in current.iterdir()} == {"summary.json", "summary.md"}
    assert _read(current, "summary.json")["status"] == "WARNING"
    assert _read(first_snapshot, "summary.json")["status"] == "OK"
    assert _read(second_snapshot, "summary.json")["status"] == "WARNING"


def test_layer_snapshot_namespace_isolated(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    first, second = root / "pkg" / "a" / "core", root / "pkg" / "b" / "core"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    run_id = new_report_run_id()
    for layer in (first, second):
        write_layer_reports(root, layer, layer.name, {"summary": {"path": layer.relative_to(root).as_posix()}}, run_id=run_id)
    for layer in (first, second):
        expected = layer.relative_to(root).as_posix()
        for directory in (current_report_dir(root, "layer", layer), snapshot_report_dir(root, run_id, "layer", layer)):
            assert _read(directory, "summary.json")["path"] == expected


def test_write_layer_reports_emits_markdown_summary(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    layer = root / "ui"
    layer.mkdir()
    run_id = new_report_run_id()
    write_layer_reports(root, layer, layer.name, {"summary": {"status": "OK", "layer_module_count": 3}}, run_id=run_id)
    for directory in (current_report_dir(root, "layer", layer), snapshot_report_dir(root, run_id, "layer", layer)):
        assert "# Layer report: ui" in (report_io_path(directory) / "summary.md").read_text(encoding="utf-8")


def test_write_global_reports_uses_canonical_names(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    run_id = new_report_run_id()
    reports = {"summary": {"status": "ok"}, "structure": {"hard_edges": []}, "collisions": [], "graph_analytics": {"nodes": 1}, "diff_report": {"changed": True}, "cycle_semantics": {"status": "available"}}
    write_global_reports(reports, root, run_id=run_id)
    expected = {"summary.json": reports["summary"], "structure.json": reports["structure"], "name_collisions.json": reports["collisions"], "graph_analytics.json": reports["graph_analytics"], "report_diff.json": reports["diff_report"], "cycle_semantics.json": reports["cycle_semantics"]}
    for directory in (current_report_dir(root), snapshot_report_dir(root, run_id)):
        directory = report_io_path(directory)
        assert {path.name for path in directory.iterdir()} == set(expected) | {"summary.md"}
        for filename, payload in expected.items():
            assert _read(directory, filename) == payload


def test_write_global_reports_emits_markdown_summary(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    run_id = new_report_run_id()
    write_global_reports({"summary": {"status": "OK", "metrics": {"nodes": 4}}}, root, run_id=run_id)
    for directory in (current_report_dir(root), snapshot_report_dir(root, run_id)):
        content = (report_io_path(directory) / "summary.md").read_text(encoding="utf-8")
        assert "# Project report: repo" in content
        assert "**nodes:** 4" in content


def test_repository_isolated_diff_baseline(isolated_dirs):
    first = _registered_repo(isolated_dirs / "first" / "same")
    second = _registered_repo(isolated_dirs / "second" / "same")
    def summary(marker, nodes):
        return {"summary": {"report_header": {"commit_sha": marker}, "metrics": {"nodes": nodes}}}
    first_run = new_report_run_id()
    write_global_reports(summary("first-baseline", 10), first, run_id=first_run)
    write_global_reports(summary("second-baseline", 100), second, run_id=first_run)
    assert not (report_io_path(current_report_dir(first)) / "report_diff.json").exists()
    assert not (report_io_path(current_report_dir(second)) / "report_diff.json").exists()
    second_run = new_report_run_id()
    write_global_reports(summary("first-current", 11), first, run_id=second_run)
    write_global_reports(summary("second-current", 102), second, run_id=second_run)
    for root, marker, delta in ((first, "first", 1), (second, "second", 2)):
        diff = _read(current_report_dir(root), "report_diff.json")
        assert diff["baseline"]["commit_sha"] == f"{marker}-baseline"
        assert diff["current"]["commit_sha"] == f"{marker}-current"
        assert diff["report_diff"]["metrics"]["nodes"]["delta"] == delta
        assert (report_io_path(snapshot_report_dir(root, first_run)) / "summary.json").is_file()
        assert (report_io_path(snapshot_report_dir(root, second_run)) / "report_diff.json").is_file()


def test_manual_and_automatic_layer_writes_are_isolated(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    layer = root / "core"
    layer.mkdir()
    run_id = new_report_run_id()
    for automatic in (False, True):
        write_layer_reports(root, layer, layer.name, {"summary": {"automatic": automatic}}, run_id=run_id, automatic=automatic)
    for scope, automatic in (("layer", False), ("automatic_layer", True)):
        for directory in (current_report_dir(root, scope, layer), snapshot_report_dir(root, run_id, scope, layer)):
            assert _read(directory, "summary.json")["automatic"] is automatic
