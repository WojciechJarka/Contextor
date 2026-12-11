"""Historical summary-report read probe."""

import json
from pathlib import Path

from contextor.core.paths import current_report_dir, report_io_path
from contextor.core.repository_identity import RepositoryIdentityError

PRESETS = ("resolve_path", "read_bytes", "json_decode")


def run_scope(root: Path, recorder) -> dict[str, object]:
    with recorder.span("resolve_path"):
        try:
            directory = current_report_dir(root)
            path = report_io_path(directory / "summary.json")
            if (
                not path.is_file()
                or path.resolve().parent != report_io_path(directory).resolve()
            ):
                return {"status": "unavailable", "reason": "summary_report_unavailable"}
        except (RepositoryIdentityError, OSError, RuntimeError):
            return {"status": "unavailable", "reason": "summary_report_unavailable"}
    try:
        with recorder.span("read_bytes"):
            content = path.read_bytes()
    except OSError:
        return {"status": "unavailable", "reason": "summary_report_unavailable"}
    try:
        with recorder.span("json_decode"):
            parsed = json.loads(content.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return {"status": "invalid_data", "reason": "invalid_summary_json"}
    return {
        "status": "ok",
        "bytes_read": len(content),
        "json_root_type": type(parsed).__name__,
        "data_source": "historical_report",
        "live_binding_verified": False,
    }
