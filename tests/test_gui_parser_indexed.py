import hashlib
import json
from pathlib import Path

import pytest

from contextor.core.report_identity import ReportIdentityError
from contextor.core.paths import output_dir, report_io_path, repository_output_dir
from contextor.ui import gui_parser
from tests.test_report_identity import bound_report
from tests.mcp.tools.test_extract_indexed_report_context import _bound_selection


def test_gui_consumers_use_the_historical_report_and_preserve_source_identity(tmp_path):
    report, path, registry, _, artifact_id = bound_report(tmp_path / "repo")
    with registry.transaction():
        registry.sync_with_workspace(set(), set())
    rewritten_path = gui_parser.rewrite_index_to_text(
        str(path), str(tmp_path / "repo"), output_dir=str(tmp_path / "output")
    )
    filtered_path = gui_parser.parse_and_filter_json(
        str(path), "pkg.py", str(tmp_path / "repo"), output_dir=str(tmp_path / "output")
    )
    rewritten = _read_projection(rewritten_path)
    filtered = _read_projection(filtered_path)
    for result in (rewritten, filtered):
        assert result["_format_version"] == "4_text"
        assert result["report_identity"] == report["report_identity"]
        assert result["source_report_digest"] == report["report_digest"]
        assert "pkg::run" in result["artifacts"]
        assert result["artifacts"]["pkg::run"]["artifact_id"] == artifact_id
    assert rewritten["_format_note"] == "Named projection of a verified schema-v4 compact artifact report using its historical index."
    assert filtered["_format_note"] == "Filtered named projection of a verified schema-v4 compact artifact report using its historical index."


@pytest.mark.parametrize("consumer", ["rewrite", "filter"])
def test_gui_consumers_reject_raw_duplicate_keys(tmp_path, consumer):
    _, path, _, _, _ = bound_report(tmp_path / "repo")
    raw = path.read_bytes()
    path.write_bytes(raw[:-1] + b',"artifact_count":1}')
    with pytest.raises(ReportIdentityError, match="duplicate_json_key"):
        if consumer == "rewrite":
            gui_parser.rewrite_index_to_text(str(path), str(tmp_path / "repo"))
        else:
            gui_parser.parse_and_filter_json(str(path), "pkg.py", str(tmp_path / "repo"))


def test_gui_public_selection_matches_core_and_preserves_complete_blocks(tmp_path):
    report, path, _, _ = _bound_selection(tmp_path)
    saved_path = gui_parser.parse_and_filter_json(
        str(path), "pkg.py", str(path.parent), output_dir=str(tmp_path / "output"), public_api_only=True,
    )
    saved = _read_projection(saved_path)
    assert set(saved["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::__enter__"}
    assert saved["artifacts"]["pkg::alpha"]["consumer_modules"] == []
    assert saved["artifacts"]["pkg::zeta"]["nested"]["text"] == "complete }, block"
    assert saved["query_resolution"]["status"] == "matched"
    rewritten_path = gui_parser.rewrite_index_to_text(str(path), str(path.parent), output_dir=str(tmp_path / "output"))
    rewritten = _read_projection(rewritten_path)
    assert set(rewritten["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::_helper", "pkg::__enter__"}
    assert rewritten["report_identity"] == report["report_identity"]


def _read_projection(path):
    return json.loads(report_io_path(path).read_text(encoding="utf-8"))


def _projection_directory(root, report, *, base=None):
    return repository_output_dir(root, base=base) / "projections" / report["report_digest"]


def test_gui_projection_default_output_namespace(isolated_dirs):
    root = isolated_dirs / "repo"
    report, path, _, _, _ = bound_report(root)
    expected = _projection_directory(root, report)
    rewritten = Path(gui_parser.rewrite_index_to_text(str(path), str(root)))
    filtered = Path(gui_parser.parse_and_filter_json(str(path), "pkg.py", str(root)))
    digest = hashlib.sha256(b'["pkg.py",false]').hexdigest()
    assert rewritten == expected / "rewrite.json"
    assert filtered == expected / f"filter_{digest}.json"
    for projection in (rewritten, filtered):
        saved = _read_projection(projection)
        assert saved["report_identity"] == report["report_identity"]
        assert saved["source_report_digest"] == report["report_digest"]
        assert "pkg::run" in saved["artifacts"]
    assert expected.is_relative_to(output_dir())


def test_gui_projections_isolate_equal_repository_names(isolated_dirs):
    first = isolated_dirs / "first" / "same"
    second = isolated_dirs / "second" / "same"
    first_report, first_path, _, _, _ = bound_report(first)
    second_report, second_path, _, _, _ = bound_report(second, symbol="other", module_name="other_module")
    assert first_path.name == second_path.name
    first_output = Path(gui_parser.rewrite_index_to_text(str(first_path), str(first)))
    first_saved = _read_projection(first_output)
    second_output = Path(gui_parser.rewrite_index_to_text(str(second_path), str(second)))
    assert first_output != second_output
    assert first_output.parent == _projection_directory(first, first_report)
    assert second_output.parent == _projection_directory(second, second_report)
    assert _read_projection(first_output) == first_saved
    assert set(first_saved["artifacts"]) == {"pkg::run"}
    assert set(_read_projection(second_output)["artifacts"]) == {"other_module::other"}


def test_gui_projections_isolate_report_generations(isolated_dirs):
    root = isolated_dirs / "repo"
    first_report, first_path, _, _, _ = bound_report(root)
    first_rewrite = Path(gui_parser.rewrite_index_to_text(str(first_path), str(root)))
    first_filtered = Path(gui_parser.parse_and_filter_json(str(first_path), "pkg.py", str(root)))
    saved_rewrite = _read_projection(first_rewrite)
    saved_filtered = _read_projection(first_filtered)
    second_report, second_path, _, _, _ = bound_report(root, symbol="other")
    assert first_path == second_path
    assert first_report["report_digest"] != second_report["report_digest"]
    second_rewrite = Path(gui_parser.rewrite_index_to_text(str(second_path), str(root)))
    second_filtered = Path(gui_parser.parse_and_filter_json(str(second_path), "pkg.py", str(root)))
    assert first_rewrite != second_rewrite
    assert first_filtered != second_filtered
    assert first_rewrite.parent == first_filtered.parent
    assert second_rewrite.parent == second_filtered.parent
    assert _read_projection(first_rewrite) == saved_rewrite
    assert _read_projection(first_filtered) == saved_filtered
    assert set(_read_projection(second_rewrite)["artifacts"]) == {"pkg::other"}
    assert set(_read_projection(second_filtered)["artifacts"]) == {"pkg::other"}


def test_gui_filter_query_collision_isolated(isolated_dirs):
    root = isolated_dirs / "repo"
    report, path, _, _, _ = bound_report(root)
    queries = ("pkg.py", "pkg/py")
    assert queries[0].replace(".", "_").replace("/", "_") == queries[1].replace(".", "_").replace("/", "_")
    outputs = {}
    saved = {}
    for query in queries:
        output = Path(gui_parser.parse_and_filter_json(str(path), query, str(root)))
        outputs[query] = output
        saved[query] = _read_projection(output)
        assert output.parent == _projection_directory(root, report)
    assert outputs[queries[0]] != outputs[queries[1]]
    for query in queries:
        repeated = Path(gui_parser.parse_and_filter_json(str(path), query, str(root)))
        assert repeated == outputs[query]
        assert _read_projection(repeated) == saved[query]


def test_gui_public_api_filter_has_distinct_identity(isolated_dirs):
    report, path, _, _ = _bound_selection(isolated_dirs)
    root = path.parent
    complete = Path(gui_parser.parse_and_filter_json(str(path), "pkg.py", str(root), public_api_only=False))
    public = Path(gui_parser.parse_and_filter_json(str(path), "pkg.py", str(root), public_api_only=True))
    assert complete != public
    assert complete.parent == public.parent == _projection_directory(root, report)
    assert set(_read_projection(complete)["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::_helper", "pkg::__enter__"}
    assert set(_read_projection(public)["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::__enter__"}


def test_gui_projection_explicit_output_base(isolated_dirs):
    root = isolated_dirs / "repo"
    report, path, _, _, _ = bound_report(root)
    base = isolated_dirs / "custom_reports"
    rewritten = Path(gui_parser.rewrite_index_to_text(str(path), str(root), output_dir=str(base)))
    filtered = Path(gui_parser.parse_and_filter_json(str(path), "pkg.py", str(root), output_dir=str(base)))
    expected = _projection_directory(root, report, base=base)
    assert rewritten.parent == expected
    assert filtered.parent == expected
    assert rewritten.is_relative_to(base)
    assert filtered.is_relative_to(base)
    assert not report_io_path(_projection_directory(root, report)).exists()


@pytest.mark.parametrize("consumer", ["rewrite", "filter"])
def test_gui_projection_admission_precedes_output_creation(isolated_dirs, consumer):
    first = isolated_dirs / "first"
    second = isolated_dirs / "second"
    _, path, _, _, _ = bound_report(first)
    bound_report(second)
    destination = repository_output_dir(second) / "projections"
    with pytest.raises(ReportIdentityError, match="report_repository_mismatch"):
        if consumer == "rewrite":
            gui_parser.rewrite_index_to_text(str(path), str(second))
        else:
            gui_parser.parse_and_filter_json(str(path), "pkg.py", str(second))
    assert not report_io_path(destination).exists()


def test_gui_projection_long_source_and_output_paths(isolated_dirs):
    root = isolated_dirs / "repo"
    report, path, _, _, _ = bound_report(root)
    long_base = isolated_dirs / ("a" * 100) / ("b" * 100) / ("c" * 100)
    source = long_base / "source.json"
    io_source = report_io_path(source)
    io_source.parent.mkdir(parents=True, exist_ok=True)
    io_source.write_bytes(path.read_bytes())
    assert len(str(source)) > 260
    destination = Path(gui_parser.rewrite_index_to_text(str(source), str(root), output_dir=str(long_base / "output")))
    assert len(str(destination)) > 260
    assert destination.parent == _projection_directory(root, report, base=long_base / "output")
    saved = _read_projection(destination)
    assert saved["report_identity"] == report["report_identity"]
    assert saved["source_report_digest"] == report["report_digest"]
    assert set(saved["artifacts"]) == {"pkg::run"}
