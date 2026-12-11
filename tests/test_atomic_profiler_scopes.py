import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from contextor.core.profiling.atomic import AtomicRecorder
from contextor.core.profiling.scopes import reports, live_ipc, snapshot_metadata
from contextor.core.live_state.store import LiveStateMetadata
from contextor.core.paths import (
    atomic_write,
    current_report_dir,
    new_report_run_id,
    output_dir,
    report_io_path,
    snapshot_report_dir,
)
from contextor.core.repository_identity import ensure_repository_identity, registry_meta_path


def _recorder(scope):
    return AtomicRecorder(scope, frozenset(), 0)


@pytest.mark.parametrize("raw_revision,valid", [
    (True, False), (False, False), ("1", False), (1.0, False),
    (None, False), (0, False), (-1, False), (1, True), (2, True),
])
def test_raw_revision_validation(tmp_path, monkeypatch, raw_revision, valid):
    root = tmp_path / "repo"
    root.mkdir()
    cache = tmp_path / "cache"
    cache.mkdir()
    metadata = {
        "state_id": "state-1", "revision": raw_revision, "repo_id": "ctx_test",
        "root_path": str(root), "schema_version": "1.4",
    }
    (cache / "engine_state.meta.json").write_text(json.dumps(metadata))
    monkeypatch.setattr(snapshot_metadata, "read_repository_identity", lambda _: SimpleNamespace(repo_id="ctx_test"))
    monkeypatch.setattr(snapshot_metadata, "repo_cache_dir", lambda _: cache)
    monkeypatch.setattr(snapshot_metadata, "read_metadata", lambda _: LiveStateMetadata(
        state_id="state-1", revision=int(raw_revision or 0) if raw_revision is not None else 0,
        repo_id="ctx_test", root_path=str(root), schema_version="1.4", writer="legacy"))
    result = snapshot_metadata.run_scope(root, _recorder("snapshot.metadata"))
    assert (result["status"] == "ok") is valid
    assert not (cache / "lineage_validation_cache.json").exists()
    assert sorted(path.name for path in cache.iterdir()) == ["engine_state.meta.json"]


def test_metadata_mismatch_and_replacement(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    cache = tmp_path / "cache"
    cache.mkdir()
    path = cache / "engine_state.meta.json"
    raw = {"state_id": "a", "revision": 1, "repo_id": "ctx_test",
           "root_path": str(root), "schema_version": "1.4"}
    path.write_text(json.dumps(raw))
    monkeypatch.setattr(snapshot_metadata, "read_repository_identity", lambda _: SimpleNamespace(repo_id="ctx_test"))
    monkeypatch.setattr(snapshot_metadata, "repo_cache_dir", lambda _: cache)
    monkeypatch.setattr(snapshot_metadata, "read_metadata", lambda _: LiveStateMetadata(
        state_id="different", revision=1, repo_id="ctx_test", root_path=str(root), schema_version="1.4", writer="legacy"))
    assert snapshot_metadata.run_scope(root, _recorder("snapshot.metadata"))["status"] == "invalid_identity"
    monkeypatch.setattr(snapshot_metadata, "read_metadata", lambda _: LiveStateMetadata(
        state_id="a", revision=1, repo_id="ctx_test", root_path=str(root), schema_version="1.4", writer="legacy"))
    original = Path.read_bytes
    reads = [0]
    def changing(self):
        if self == path:
            reads[0] += 1
            if reads[0] == 2:
                return b'{"changed":true}'
        return original(self)
    monkeypatch.setattr(Path, "read_bytes", changing)
    assert snapshot_metadata.run_scope(root, _recorder("snapshot.metadata"))["status"] == "changed_during_read"


def test_reports_missing_and_invalid(isolated_dirs):
    root = isolated_dirs / "repo"
    root.mkdir()
    ensure_repository_identity(root)
    recorder = _recorder("reports.summary")
    assert reports.run_scope(root, recorder)["status"] == "unavailable"
    report = report_io_path(current_report_dir(root) / "summary.json")
    atomic_write(report, "{invalid")
    assert reports.run_scope(root, recorder)["status"] == "invalid_data"
    content = b'{"secret": "must-not-return"}'
    atomic_write(report, content)
    result = reports.run_scope(root, recorder)
    assert result == {
        "status": "ok",
        "bytes_read": len(content),
        "json_root_type": "dict",
        "data_source": "historical_report",
        "live_binding_verified": False,
    }
    assert "secret" not in str(result)


def test_reports_probe_isolates_equal_repository_names(isolated_dirs):
    first = isolated_dirs / "first" / "same"
    second = isolated_dirs / "second" / "same"
    for root in (first, second):
        root.mkdir(parents=True)
        ensure_repository_identity(root)
    contents = {first: b'{"value":1}', second: b'["second repository", 2, 3]'}
    for root, content in contents.items():
        atomic_write(report_io_path(current_report_dir(root) / "summary.json"), content)
    for root, expected_type in ((first, "dict"), (second, "list")):
        result = reports.run_scope(root, _recorder("reports.summary"))
        assert result["status"] == "ok"
        assert result["bytes_read"] == len(contents[root])
        assert result["json_root_type"] == expected_type
        assert result["data_source"] == "historical_report"
        assert result["live_binding_verified"] is False


def test_reports_probe_does_not_read_legacy_or_snapshots(isolated_dirs):
    root = isolated_dirs / "repo"
    root.mkdir()
    ensure_repository_identity(root)
    content = b'{"marker":"historical"}'
    for path in (
        output_dir() / f"{root.name}_summary.json",
        snapshot_report_dir(root, new_report_run_id()) / "summary.json",
    ):
        atomic_write(report_io_path(path), content)
    result = reports.run_scope(root, _recorder("reports.summary"))
    assert result == {"status": "unavailable", "reason": "summary_report_unavailable"}
    assert not report_io_path(current_report_dir(root)).exists()


def test_reports_probe_does_not_register_repository(isolated_dirs):
    root = isolated_dirs / "repo"
    root.mkdir()
    assert registry_meta_path(root) is None
    result = reports.run_scope(root, _recorder("reports.summary"))
    assert result == {"status": "unavailable", "reason": "summary_report_unavailable"}
    assert registry_meta_path(root) is None
    assert not output_dir().exists()


def test_reports_probe_supports_long_output_path(isolated_dirs, monkeypatch):
    root = isolated_dirs / "repo"
    root.mkdir()
    ensure_repository_identity(root)
    base = isolated_dirs / ("a" * 100) / ("b" * 100) / ("c" * 100)
    monkeypatch.setenv("CONTEXTOR_OUTPUT_DIR", str(base))
    path = current_report_dir(root) / "summary.json"
    assert len(str(path)) > 260
    content = b'{"marker":"long-path"}'
    atomic_write(report_io_path(path), content)
    result = reports.run_scope(root, _recorder("reports.summary"))
    assert result["status"] == "ok"
    assert result["bytes_read"] == len(content)
    assert result["json_root_type"] == "dict"


def test_live_uses_existing_connect_and_only_ping(tmp_path, monkeypatch):
    calls = []
    def strict_connect(root, *, reconcile_missing_endpoint_binding):
        assert reconcile_missing_endpoint_binding is False
        calls.append("connect")
        return SimpleNamespace(
            ping=lambda: calls.append("ping") or {"status": "ok", "revision": 2}
        )
    monkeypatch.setattr(live_ipc, "connect", strict_connect)
    result = live_ipc.run_scope(tmp_path, _recorder("live.ping"))
    assert calls == ["connect", "ping"]
    assert result["observed_revision"] == 2
    monkeypatch.setattr(live_ipc, "connect", lambda root, *, reconcile_missing_endpoint_binding: None)
    assert live_ipc.run_scope(tmp_path, _recorder("live.ping"))["status"] == "unavailable"
