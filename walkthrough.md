# R01-I2-I1F3-I1 — CLI and profiler report path migration

## CLI_OUTPUT_AUTHORITY

CODE_PATH_PROVED: `cli.main` prints `repository_output_dir(root)` after `run_full_analysis_exclusive`, preserving the existing `--quiet`, return codes, cancellation, facade calls, and `owner="cli_analysis"`. The status line names the selected repository namespace.

## CLI_EXPLICIT_OUTPUT_BASE

CODE_PATH_PROVED: `--output` still sets `CONTEXTOR_OUTPUT_DIR`; `repository_output_dir(root)` resolves below that base. A real isolated `sample_repo` analysis verifies the printed namespace and current FULL summary location. `--quiet` still writes the report while suppressing the status line.

## PROFILER_REPORT_LOOKUP

CODE_PATH_PROVED: `reports.summary` resolves only `current_report_dir(root) / "summary.json"`, adapts it with `report_io_path`, checks containment after resolution, then reads bytes and decodes JSON. No basename lookup, glob, legacy path, or snapshot fallback remains.

## PROFILER_REPOSITORY_ISOLATION

CONTRACT_PROVED: equal repository basenames with distinct identities return distinct summary byte counts and JSON root types from their respective current FULL paths.

## LEGACY_AND_SNAPSHOT_REFUSAL

CONTRACT_PROVED: with only a legacy global summary and a snapshot present, the probe returns `summary_report_unavailable` and does not create current FULL.

## READ_ONLY_IDENTITY_LOOKUP

CONTRACT_PROVED: probing an unregistered repository returns unavailable; repository identity metadata and output root remain absent. The probe does not register a repository.

## LONG_PATH_LOOKUP

CONTRACT_PROVED: an isolated output base producing a logical summary path longer than 260 characters is written and read through `report_io_path`.

## PRESERVED_PROFILER_CONTRACT

CONTRACT_PROVED: preset names remain `resolve_path`, `read_bytes`, `json_decode`; successful output remains byte count, JSON root type, `data_source="historical_report"`, and `live_binding_verified=False`. Missing and invalid JSON statuses remain. No report payload appears in the probe response. Existing atomic recorder, runner, registry, and other scope tests passed.

DIRECT_EVIDENCE: `contextor/mcp/docs/contextor_profile_analysis.json` calls the source an existing historical report and states that this does not prove current canonical identity; it does not prescribe basename lookup or the global output directory.

## TEST_RESULTS

`.venv/Scripts/python.exe -m pytest tests/test_cli_report_paths.py tests/test_atomic_profiler_scopes.py tests/test_atomic_profiler.py tests/test_profile_worker.py tests/test_report_paths.py -q`: 74 passed, 1 skipped in 6.31 s. The existing skip is the non-Windows path syntax test in `tests/test_report_paths.py`. `git diff --check` on tracked changes and `git diff --no-index --check` on the new test file passed; Git emitted only line-ending conversion notices.

## REMAINING_LIMITATIONS

The profiler reports historical data and does not attest a live canonical state. The CLI tests permit analysis exit status 0 or 1 but require actual current FULL summary files. No production FULL, backend restart, staging, commit, or push was performed.

## FILES_CHANGED

- `contextor/cli.py`
- `contextor/core/profiling/scopes/reports.py`
- `tests/test_atomic_profiler_scopes.py`
- `tests/test_cli_report_paths.py`

## EXACT_DIFFS / FULL_DIFF

```diff
diff --git a/contextor/cli.py b/contextor/cli.py
index 7a9a8fe..25f33cc 100644
--- a/contextor/cli.py
+++ b/contextor/cli.py
@@ -15,7 +15,7 @@ from pathlib import Path
 from contextor.core.analysis.full_analysis_coordinator import run_full_analysis_exclusive
 from contextor.core.api.facade import ContextorFacade
 from contextor.core.errors import AnalysisCancelled
-from contextor.core.paths import output_dir
+from contextor.core.paths import repository_output_dir
 
 __version__ = "1.0.4"
 
@@ -51,7 +51,10 @@ def _build_parser() -> argparse.ArgumentParser:
     parser.add_argument(
         "--output",
         metavar="DIR",
-        help="Directory to write reports into (default: the Contextor output directory).",
+        help=(
+            "Base directory for repository-scoped reports "
+            "(default: the Contextor output directory)."
+        ),
     )
 
     parser.add_argument(
@@ -117,7 +120,7 @@ def main(argv: list[str] | None = None) -> int:
         return 130
 
     if not args.quiet:
-        print(f"[INFO] Reports written to: {output_dir()}")
+        print(f"[INFO] Reports written to: {repository_output_dir(root)}")
 
     for error in errors:
         print(f"[{error.kind}] {error.message}")
diff --git a/contextor/core/profiling/scopes/reports.py b/contextor/core/profiling/scopes/reports.py
index 5a81e57..fab1a36 100644
--- a/contextor/core/profiling/scopes/reports.py
+++ b/contextor/core/profiling/scopes/reports.py
@@ -3,16 +3,23 @@
 import json
 from pathlib import Path
 
-from contextor.core.paths import output_dir
+from contextor.core.paths import current_report_dir, report_io_path
+from contextor.core.repository_identity import RepositoryIdentityError
 
 PRESETS = ("resolve_path", "read_bytes", "json_decode")
 
 
 def run_scope(root: Path, recorder) -> dict[str, object]:
     with recorder.span("resolve_path"):
-        base = output_dir().resolve()
-        path = base / f"{root.name}_summary.json"
-        if path.name != f"{root.name}_summary.json" or path.resolve().parent != base or not path.is_file():
+        try:
+            directory = current_report_dir(root)
+            path = report_io_path(directory / "summary.json")
+            if (
+                not path.is_file()
+                or path.resolve().parent != report_io_path(directory).resolve()
+            ):
+                return {"status": "unavailable", "reason": "summary_report_unavailable"}
+        except (RepositoryIdentityError, OSError, RuntimeError):
             return {"status": "unavailable", "reason": "summary_report_unavailable"}
     try:
         with recorder.span("read_bytes"):
diff --git a/tests/test_atomic_profiler_scopes.py b/tests/test_atomic_profiler_scopes.py
index 916a0c1..8f4d18c 100644
--- a/tests/test_atomic_profiler_scopes.py
+++ b/tests/test_atomic_profiler_scopes.py
@@ -7,6 +7,15 @@ import pytest
 from contextor.core.profiling.atomic import AtomicRecorder
 from contextor.core.profiling.scopes import reports, live_ipc, snapshot_metadata
 from contextor.core.live_state.store import LiveStateMetadata
+from contextor.core.paths import (
+    atomic_write,
+    current_report_dir,
+    new_report_run_id,
+    output_dir,
+    report_io_path,
+    snapshot_report_dir,
+)
+from contextor.core.repository_identity import ensure_repository_identity, registry_meta_path
 
 
 def _recorder(scope):
@@ -66,20 +75,85 @@ def test_metadata_mismatch_and_replacement(tmp_path, monkeypatch):
     assert snapshot_metadata.run_scope(root, _recorder("snapshot.metadata"))["status"] == "changed_during_read"
 
 
-def test_reports_missing_and_invalid(tmp_path, monkeypatch):
-    root = tmp_path / "repo"
+def test_reports_missing_and_invalid(isolated_dirs):
+    root = isolated_dirs / "repo"
     root.mkdir()
-    out = tmp_path / "output"
-    out.mkdir()
-    monkeypatch.setattr(reports, "output_dir", lambda: out)
-    assert reports.run_scope(root, _recorder("reports.summary"))["status"] == "unavailable"
-    report = out / "repo_summary.json"
-    report.write_text("{invalid")
-    assert reports.run_scope(root, _recorder("reports.summary"))["status"] == "invalid_data"
-    report.write_text('{"secret": "must-not-return"}')
+    ensure_repository_identity(root)
+    recorder = _recorder("reports.summary")
+    assert reports.run_scope(root, recorder)["status"] == "unavailable"
+    report = report_io_path(current_report_dir(root) / "summary.json")
+    atomic_write(report, "{invalid")
+    assert reports.run_scope(root, recorder)["status"] == "invalid_data"
+    content = b'{"secret": "must-not-return"}'
+    atomic_write(report, content)
+    result = reports.run_scope(root, recorder)
+    assert result == {
+        "status": "ok",
+        "bytes_read": len(content),
+        "json_root_type": "dict",
+        "data_source": "historical_report",
+        "live_binding_verified": False,
+    }
+    assert "secret" not in str(result)
+
+
+def test_reports_probe_isolates_equal_repository_names(isolated_dirs):
+    first = isolated_dirs / "first" / "same"
+    second = isolated_dirs / "second" / "same"
+    for root in (first, second):
+        root.mkdir(parents=True)
+        ensure_repository_identity(root)
+    contents = {first: b'{"value":1}', second: b'["second repository", 2, 3]'}
+    for root, content in contents.items():
+        atomic_write(report_io_path(current_report_dir(root) / "summary.json"), content)
+    for root, expected_type in ((first, "dict"), (second, "list")):
+        result = reports.run_scope(root, _recorder("reports.summary"))
+        assert result["status"] == "ok"
+        assert result["bytes_read"] == len(contents[root])
+        assert result["json_root_type"] == expected_type
+        assert result["data_source"] == "historical_report"
+        assert result["live_binding_verified"] is False
+
+
+def test_reports_probe_does_not_read_legacy_or_snapshots(isolated_dirs):
+    root = isolated_dirs / "repo"
+    root.mkdir()
+    ensure_repository_identity(root)
+    content = b'{"marker":"historical"}'
+    for path in (
+        output_dir() / f"{root.name}_summary.json",
+        snapshot_report_dir(root, new_report_run_id()) / "summary.json",
+    ):
+        atomic_write(report_io_path(path), content)
+    result = reports.run_scope(root, _recorder("reports.summary"))
+    assert result == {"status": "unavailable", "reason": "summary_report_unavailable"}
+    assert not report_io_path(current_report_dir(root)).exists()
+
+
+def test_reports_probe_does_not_register_repository(isolated_dirs):
+    root = isolated_dirs / "repo"
+    root.mkdir()
+    assert registry_meta_path(root) is None
+    result = reports.run_scope(root, _recorder("reports.summary"))
+    assert result == {"status": "unavailable", "reason": "summary_report_unavailable"}
+    assert registry_meta_path(root) is None
+    assert not output_dir().exists()
+
+
+def test_reports_probe_supports_long_output_path(isolated_dirs, monkeypatch):
+    root = isolated_dirs / "repo"
+    root.mkdir()
+    ensure_repository_identity(root)
+    base = isolated_dirs / ("a" * 100) / ("b" * 100) / ("c" * 100)
+    monkeypatch.setenv("CONTEXTOR_OUTPUT_DIR", str(base))
+    path = current_report_dir(root) / "summary.json"
+    assert len(str(path)) > 260
+    content = b'{"marker":"long-path"}'
+    atomic_write(report_io_path(path), content)
     result = reports.run_scope(root, _recorder("reports.summary"))
     assert result["status"] == "ok"
-    assert "secret" not in str(result)
+    assert result["bytes_read"] == len(content)
+    assert result["json_root_type"] == "dict"
 
 
 def test_live_uses_existing_connect_and_only_ping(tmp_path, monkeypatch):
diff --git a/tests/test_cli_report_paths.py b/tests/test_cli_report_paths.py
new file mode 100644
index 0000000..c6d13c6
--- /dev/null
+++ b/tests/test_cli_report_paths.py
@@ -0,0 +1,26 @@
+from contextor import cli
+from contextor.core.paths import current_report_dir, output_dir, report_io_path, repository_output_dir
+from contextor.core.repository_identity import registry_meta_path
+
+
+def test_cli_reports_repository_output_namespace(sample_repo, isolated_dirs, monkeypatch, capsys):
+    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
+    base = isolated_dirs / "cli_output"
+    result = cli.main([str(sample_repo), "--output", str(base)])
+    assert result in {0, 1}
+    assert registry_meta_path(sample_repo) is not None
+    expected = repository_output_dir(sample_repo)
+    assert output_dir() == base.resolve()
+    assert expected.is_relative_to(base.resolve())
+    assert report_io_path(current_report_dir(sample_repo) / "summary.json").is_file()
+    stdout = capsys.readouterr().out
+    assert f"[INFO] Reports written to: {expected}" in stdout.splitlines()
+    assert f"[INFO] Reports written to: {base.resolve()}" not in stdout.splitlines()
+
+
+def test_cli_quiet_preserves_repository_report_writes(sample_repo, isolated_dirs, monkeypatch, capsys):
+    monkeypatch.setenv("CONTEXTOR_DISABLE_PROCESS_POOL", "1")
+    result = cli.main([str(sample_repo), "--quiet"])
+    assert result in {0, 1}
+    assert report_io_path(current_report_dir(sample_repo) / "summary.json").is_file()
+    assert "Reports written to:" not in capsys.readouterr().out
```
