import inspect
import json
from pathlib import Path

from contextor import mcp_server
from contextor.mcp import documentation


def _load_doc(tool_name: str) -> dict:
    doc_path = documentation.DOCS_DIR / f"{tool_name}.json"
    return json.loads(doc_path.read_text(encoding="utf-8"))


def test_analysis_trigger_docs__analyze_project_parameters_complete():
    doc = _load_doc("analyze_project")
    params_text = "\n".join(doc.get("parameters", []))
    assert "repo_path (string, required)" in params_text
    assert "exclude_paths (array of strings or null, optional, default null)" in params_text


def test_analysis_trigger_docs__analyze_layer_parameters_complete():
    doc = _load_doc("analyze_layer")
    params_text = "\n".join(doc.get("parameters", []))
    assert "repo_path (string, required)" in params_text
    assert "layer_name (string, required)" in params_text
    assert "exclude_paths (array of strings or null, optional, default null)" in params_text


def test_analysis_trigger_docs__analyze_single_file_parameters_complete():
    doc = _load_doc("analyze_single_file")
    params_text = "\n".join(doc.get("parameters", []))
    assert "repo_path (string, required)" in params_text
    assert "file_path (string, required)" in params_text
    assert "exclude_paths (array of strings or null, optional, default null)" in params_text


def test_analysis_trigger_docs__runtime_signatures_unchanged():
    tools = mcp_server.mcp._tool_manager._tools

    assert str(inspect.signature(tools["analyze_project"].fn)) == (
        "(repo_path: str, exclude_paths: list[str] | None = None) -> str"
    )
    assert str(inspect.signature(tools["analyze_layer"].fn)) == (
        "(repo_path: str, layer_name: str, exclude_paths: list[str] | None = None) -> str"
    )
    assert str(inspect.signature(tools["analyze_single_file"].fn)) == (
        "(repo_path: str, file_path: str, exclude_paths: list[str] | None = None) -> str"
    )


def test_analysis_trigger_docs__job_lifecycle_persistence_semantics_documented():
    analyze_project_doc = _load_doc("analyze_project")
    analyze_behavior = "\n".join(analyze_project_doc.get("behavior", []))
    assert "durably persisted before the worker starts" in analyze_behavior
    assert "best-effort observability updates" in analyze_behavior
    assert "does not abort an otherwise valid repository analysis" in analyze_behavior

    status_doc = _load_doc("get_analysis_status")
    status_errors = "\n".join(status_doc.get("errors", []))
    assert "worker_not_active" in status_errors
    assert "persistence failure" in status_errors
    assert "stale queued/running status" in status_errors


def test_analysis_trigger_docs__admission_and_start_failure_contract():
    for name in ("analyze_project", "analyze_layer", "analyze_single_file"):
        behavior = "\n".join(_load_doc(name).get("behavior", []))
        assert "ordered sequence of additional exclusions" in behavior
        assert "null and an empty exclusion list" in behavior
        assert "another_analysis_active" in behavior
        assert "unreadable or inconsistent active record" in behavior
        assert "best-effort basis" in behavior

    errors = "\n".join(_load_doc("get_analysis_status").get("errors", []))
    assert "another_analysis_active" in errors
    assert "original exception" in errors
