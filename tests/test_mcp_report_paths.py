import json
from pathlib import Path

import pytest

from contextor.core.paths import atomic_write, current_report_dir, new_report_run_id, output_dir, report_io_path, snapshot_report_dir
from contextor.core.repository_identity import ensure_repository_identity, registry_meta_path
from contextor.mcp.report_helpers import get_canonical_report
from contextor.mcp.tools.get_project_architecture import _load_report
from contextor.mcp.tools.get_report_diff import get_report_diff
from contextor.mcp.tools.extract_indexed_report_context import extract_indexed_report_context
from tests.test_report_identity import bound_report


def _registered_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    ensure_repository_identity(path)
    return path.resolve()


def _write_json(path, payload):
    atomic_write(report_io_path(path), json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def test_current_lookup_is_repository_scoped(isolated_dirs):
    first = _registered_repo(isolated_dirs / "first" / "same")
    second = _registered_repo(isolated_dirs / "second" / "same")
    first_report = current_report_dir(first) / "summary.json"
    second_report = current_report_dir(second) / "summary.json"
    _write_json(first_report, {"marker": "first"})
    _write_json(second_report, {"marker": "second"})
    assert first_report != second_report
    for root, expected_path, marker in ((first, first_report, "first"), (second, second_report, "second")):
        assert get_canonical_report(root, "summary.json") == expected_path
        payload, metadata = _load_report(root, "summary", "summary.json")
        assert payload["marker"] == marker
        assert metadata["available"] is True
        assert Path(metadata["report_path"]) == expected_path


def test_lookup_does_not_fallback_to_snapshots_or_legacy(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    for marker in ("first", "second"):
        _write_json(snapshot_report_dir(root, new_report_run_id()) / "summary.json", {"marker": marker})
    _write_json(output_dir() / f"{root.name}_summary.json", {"marker": "legacy-current"})
    _write_json(output_dir() / f"{root.name}_20260101_120000" / f"{root.name}_summary.json", {"marker": "legacy-snapshot"})
    assert get_canonical_report(root, "summary.json") is None
    payload, metadata = _load_report(root, "summary", "summary.json")
    assert payload["available"] is False
    assert metadata["available"] is False
    assert metadata["state"] == "unavailable"


def test_unregistered_lookup_has_no_identity_side_effect(isolated_dirs):
    root = isolated_dirs / "unregistered"
    root.mkdir()
    assert registry_meta_path(root) is None
    assert get_canonical_report(root, "summary.json") is None
    assert registry_meta_path(root) is None
    assert not output_dir().exists()


@pytest.mark.parametrize("filename", ["", ".", "..", "../summary.json", "nested/summary.json", "nested\\summary.json", "/summary.json", "\\summary.json"])
def test_lookup_rejects_non_filename_input(isolated_dirs, filename):
    root = _registered_repo(isolated_dirs / "repo")
    with pytest.raises(ValueError, match="Invalid report filename"):
        get_canonical_report(root, filename)


def test_lookup_isolates_layer_scopes(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    first, second = root / "pkg" / "a" / "core", root / "pkg" / "b" / "core"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    for scope, target, marker in (("layer", first, "first"), ("layer", second, "second"), ("automatic_layer", first, "automatic")):
        _write_json(current_report_dir(root, scope, target) / "graph_analytics.json", {"marker": marker})
    for scope, target, marker in (("layer", first, "first"), ("layer", second, "second"), ("automatic_layer", first, "automatic")):
        selected = get_canonical_report(root, "graph_analytics.json", scope=scope, target=target)
        assert selected == current_report_dir(root, scope, target) / "graph_analytics.json"
        assert json.loads(report_io_path(selected).read_text(encoding="utf-8")) == {"marker": marker}


def test_report_diff_reads_only_selected_repository(isolated_dirs):
    for name in ("first", "second"):
        root = _registered_repo(isolated_dirs / name / "same")
        _write_json(current_report_dir(root) / "report_diff.json", {"marker": name, "report_diff": {"layers": {}}})
    for name in ("first", "second"):
        root = isolated_dirs / name / "same"
        assert json.loads(get_report_diff(str(root)))["marker"] == name


def test_indexed_report_default_lookup_and_explicit_history(isolated_dirs):
    first, second = isolated_dirs / "first" / "same", isolated_dirs / "second" / "same"
    first_report, _, _, _, _ = bound_report(first)
    second_report, _, _, _, _ = bound_report(second, symbol="other", module_name="other_module")
    for root, report in ((first, first_report), (second, second_report)):
        _write_json(current_report_dir(root) / "artifacts_compact.json", report)
    result = json.loads(extract_indexed_report_context(str(first), "pkg.py", representation="named"))
    assert result["report_identity"] == first_report["report_identity"]
    assert result["source_report_digest"] == first_report["report_digest"]
    assert "pkg::run" in result["artifacts"]
    second_result = json.loads(extract_indexed_report_context(str(second), "pkg.py", representation="named"))
    assert second_result["report_identity"] == second_report["report_identity"]
    current = current_report_dir(first) / "artifacts_compact.json"
    snapshot = snapshot_report_dir(first, new_report_run_id()) / current.name
    _write_json(snapshot, first_report)
    report_io_path(current).unlink()
    missing = extract_indexed_report_context(str(first), "pkg.py")
    assert missing.startswith("Error: No indexed artifact report found.")
    historical = json.loads(extract_indexed_report_context(str(first), "pkg.py", report_path=str(snapshot), representation="named"))
    assert historical["report_identity"] == first_report["report_identity"]
    assert historical["source_report_digest"] == first_report["report_digest"]
    assert "pkg::run" in historical["artifacts"]
    foreign = json.loads(extract_indexed_report_context(str(second), "pkg.py", report_path=str(snapshot), representation="named"))
    assert foreign["status"] == "report_identity_unavailable"
    assert foreign["reason"] == "report_repository_mismatch"


def test_full_report_lookup_supports_long_output_path(isolated_dirs, monkeypatch):
    root = _registered_repo(isolated_dirs / "repo")
    long_base = isolated_dirs / ("a" * 100) / ("b" * 100) / ("c" * 100)
    monkeypatch.setenv("CONTEXTOR_OUTPUT_DIR", str(long_base))
    path = current_report_dir(root) / "summary.json"
    assert len(str(path)) > 260
    _write_json(path, {"marker": "long-path"})
    assert get_canonical_report(root, "summary.json") == path
    payload, metadata = _load_report(root, "summary", "summary.json")
    assert payload == {"marker": "long-path"}
    assert metadata["available"] is True
    assert Path(metadata["report_path"]) == path
