import json

import pytest

from contextor.core.report_identity import ReportIdentityError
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
    rewritten = json.loads(open(rewritten_path, encoding="utf-8").read())
    filtered = json.loads(open(filtered_path, encoding="utf-8").read())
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
    saved = json.loads(open(saved_path, encoding="utf-8").read())
    assert set(saved["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::__enter__"}
    assert saved["artifacts"]["pkg::alpha"]["consumer_modules"] == []
    assert saved["artifacts"]["pkg::zeta"]["nested"]["text"] == "complete }, block"
    assert saved["query_resolution"]["status"] == "matched"
    rewritten_path = gui_parser.rewrite_index_to_text(str(path), str(path.parent), output_dir=str(tmp_path / "output"))
    rewritten = json.loads(open(rewritten_path, encoding="utf-8").read())
    assert set(rewritten["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::_helper", "pkg::__enter__"}
    assert rewritten["report_identity"] == report["report_identity"]
