import json
from pathlib import Path

from contextor.core.api.facade import ContextorFacade
from contextor.core.paths import current_report_dir, report_io_path, report_scope_dir


def _read_report(path):
    return json.loads(report_io_path(path).read_text(encoding="utf-8"))


def _snapshots(root, target):
    directory = report_io_path(report_scope_dir(root, "single_file", target) / "snapshots")
    return {path.name: path for path in directory.iterdir() if path.is_dir()}


def _assert_bundle(directory):
    directory = report_io_path(directory)
    assert {path.name for path in directory.iterdir()} == {"single.json", "graph_analytics.json", "llm_context.md"}
    assert "Refer to `single.json`" in (directory / "llm_context.md").read_text(encoding="utf-8")


def test_single_file_reports_isolate_equal_repository_names(isolated_dirs, monkeypatch):
    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
    first = isolated_dirs / "first" / "same"
    second = isolated_dirs / "second" / "same"
    targets = {}
    for root, value in ((first, 10), (second, 20)):
        root.mkdir(parents=True)
        target = root / "module.py"
        target.write_text(f"def value():\n    return {value}\n", encoding="utf-8")
        targets[root] = target
    outputs = {}
    original_reports = {}
    for root in (first, second):
        target = targets[root]
        output = Path(ContextorFacade.analyze_single_file(str(target), str(root)))
        assert output == current_report_dir(root, "single_file", target) / "single.json"
        report = _read_report(output)
        assert Path(report["file"]).resolve() == target.resolve()
        outputs[root] = output
        original_reports[root] = report
    assert outputs[first] != outputs[second]
    for root in (first, second):
        target = targets[root]
        assert _read_report(outputs[root]) == original_reports[root]
        _assert_bundle(outputs[root].parent)
        snapshots = _snapshots(root, target)
        assert len(snapshots) == 1
        snapshot = next(iter(snapshots.values()))
        _assert_bundle(snapshot)
        assert _read_report(snapshot / "single.json") == original_reports[root]


def test_single_file_scope_and_snapshot_isolation(sample_repo, isolated_dirs, monkeypatch):
    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
    first = sample_repo / "core" / "alpha.py"
    second = sample_repo / "core" / "beta.py"
    first_output = Path(ContextorFacade.analyze_single_file(str(first), str(sample_repo)))
    first_report = _read_report(first_output)
    first_snapshots = _snapshots(sample_repo, first)
    assert len(first_snapshots) == 1
    second_output = Path(ContextorFacade.analyze_single_file(str(second), str(sample_repo)))
    assert first_output != second_output
    assert _read_report(first_output) == first_report
    second_report = _read_report(second_output)
    assert Path(second_report["file"]).resolve() == second.resolve()
    assert _snapshots(sample_repo, first) == first_snapshots
    second_snapshots = _snapshots(sample_repo, second)
    assert len(second_snapshots) == 1
    repeated_output = Path(ContextorFacade.analyze_single_file(str(first), str(sample_repo)))
    assert repeated_output == first_output
    repeated_snapshots = _snapshots(sample_repo, first)
    assert len(repeated_snapshots) == 2
    assert first_snapshots.keys() < repeated_snapshots.keys()
    original_snapshot = next(iter(first_snapshots.values()))
    assert _read_report(original_snapshot / "single.json") == first_report
    assert _read_report(second_output) == second_report
    assert _snapshots(sample_repo, second) == second_snapshots
    for directory in (first_output.parent, second_output.parent, *repeated_snapshots.values(), *second_snapshots.values()):
        _assert_bundle(directory)
