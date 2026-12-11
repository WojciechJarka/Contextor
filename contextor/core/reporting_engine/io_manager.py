import json
from pathlib import Path
from typing import Any

from .formatting import save_json
from contextor.core.paths import (
    atomic_write,
    current_report_dir,
    report_io_path,
    resolve_report_path,
    snapshot_report_dir,
)


def _automatic_report_diff(current_dir: Path, current_summary: object) -> dict | None:
    """Compare with the canonical summary before the current run overwrites it."""
    if not isinstance(current_summary, dict):
        return None
    previous_path = current_dir / "summary.json"
    try:
        previous_summary = json.loads(previous_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    from contextor.core.git.diff_engine import detect_regression, diff_reports
    report_diff = diff_reports(previous_summary, current_summary)
    return {
        "classification": detect_regression(report_diff),
        "report_diff": report_diff,
        "baseline": previous_summary.get("report_header", {}),
        "current": current_summary.get("report_header", {}),
        "comparison_basis": "consecutive_canonical_runs",
    }


def _summary_markdown(title: str, summary: dict) -> str:
    lines = [f"# {title}", ""]
    for label, key in (("Status", "status"), ("Generated", "generated_at"), ("Modules", "layer_module_count")):
        value = summary.get(key)
        if value is not None:
            lines.append(f"- **{label}:** {value}")
    metrics = summary.get("metrics", {})
    if isinstance(metrics, dict):
        for key in ("nodes", "edges_hard", "edges_soft", "density_hard"):
            if key in metrics:
                lines.append(f"- **{key}:** {metrics[key]}")
    action_items = summary.get("action_items", [])
    if action_items:
        lines.extend(["", "## Action items", ""])
        lines.extend(f"- {item}" for item in action_items)
    return "\n".join(lines) + "\n"


def _save_markdown(content: str, path: str) -> None:
    atomic_write(resolve_report_path(path), content)


def _save_usage_sidecar(usage_sidecar: dict, path: str, log=None) -> None:
    save_json(usage_sidecar, path, log=log, label="artifacts usage sidecar")


def write_layer_reports(
    repo_path: str | Path,
    layer_path: str | Path,
    layer_name: str,
    layer_reports: dict[str, Any],
    *,
    run_id: str,
    log=None,
    automatic: bool = False,
):
    """Write current and historical reports for one layer scope."""
    scope = "automatic_layer" if automatic else "layer"
    current_dir = report_io_path(current_report_dir(repo_path, scope, layer_path))
    snapshot_dir = report_io_path(snapshot_report_dir(repo_path, run_id, scope, layer_path))
    report_files = (
        ("summary", "summary.json", "summary"),
        ("structure", "structure.json", "structure"),
        ("metrics", "metrics.json", "metrics"),
        ("artifacts_compact", "artifacts_compact.json", "artifacts"),
        ("graph_analytics", "graph_analytics.json", "graph analytics"),
    )
    for key, filename, label in report_files:
        if key not in layer_reports:
            continue
        payload = layer_reports[key]
        save_json(payload, str(current_dir / filename), log=log, label=f"layer report [{layer_name}] - {label}")
        if key == "summary":
            markdown = _summary_markdown(f"Layer report: {layer_name}", payload)
            _save_markdown(markdown, str(current_dir / "summary.md"))
        save_json(payload, str(snapshot_dir / filename), log=log, label=f"layer snapshot [{layer_name}] - {label}")
        if key == "summary":
            _save_markdown(markdown, str(snapshot_dir / "summary.md"))


def write_global_reports(
    reports_data: dict[str, Any],
    repo_path: str | Path,
    *,
    run_id: str,
    log=None,
) -> list[str]:
    """Write FULL reports and return successfully written current paths."""
    repo_name = Path(repo_path).expanduser().resolve().name
    logical_current_dir = current_report_dir(repo_path)
    current_dir = report_io_path(logical_current_dir)
    written_files: list[str] = []
    snapshot_dir = report_io_path(snapshot_report_dir(repo_path, run_id))
    if reports_data.get("diff_report") is None:
        reports_data["diff_report"] = _automatic_report_diff(current_dir, reports_data.get("summary"))
    report_files = (
        ("structure", "structure.json", "graph structure"),
        ("collisions", "name_collisions.json", "name collisions"),
        ("artifacts_compact", "artifacts_compact.json", "artifact"),
        ("graph_analytics", "graph_analytics.json", "graph analytics"),
        ("diff_report", "report_diff.json", "report diff"),
        ("summary", "summary.json", "summary"),
    )
    for key, filename, label in report_files:
        if key not in reports_data:
            continue
        payload = reports_data[key]
        if key == "diff_report" and payload is None:
            continue
        if key == "artifacts_compact":
            from contextor.core.reporting_layer.artifact_usage_report_compact import save_compact_artifact_report
            save_compact_artifact_report(payload, str(current_dir / filename))
        else:
            save_json(payload, str(current_dir / filename), log=log, label=f"{label} report")
        written_files.append(str(logical_current_dir / filename))
        if key == "summary":
            markdown = _summary_markdown(f"Project report: {repo_name}", payload)
            _save_markdown(markdown, str(current_dir / "summary.md"))
            written_files.append(str(logical_current_dir / "summary.md"))
        save_json(payload, str(snapshot_dir / filename), log=log, label=f"{label} snapshot")
        if key == "summary":
            _save_markdown(markdown, str(snapshot_dir / "summary.md"))
    if "cycle_semantics" in reports_data:
        try:
            save_json(reports_data["cycle_semantics"], str(current_dir / "cycle_semantics.json"), log=log, label="cycle semantics report")
            written_files.append(str(logical_current_dir / "cycle_semantics.json"))
            save_json(reports_data["cycle_semantics"], str(snapshot_dir / "cycle_semantics.json"), log=log, label="cycle semantics snapshot")
        except Exception as exc:
            if log:
                log("Warning: cycle semantics report " "write failed (" + type(exc).__name__ + ").")
    return written_files
