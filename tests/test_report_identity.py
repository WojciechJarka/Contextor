"""Historical compact report identity and strict JSON boundaries."""

import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from contextor.core.report_identity import (
    ReportIdentityError,
    _canonical_bytes,
    _report_digest,
    bind_compact_artifact_report,
    load_report_catalog,
    read_bound_report,
)
from contextor.core.reporting_engine.persistent_registry import PersistentIdentityRegistry
from contextor.core.reporting_engine.formatting import save_json
from contextor.core.reporting_layer.artifact_usage_report_compact import save_compact_artifact_report


def bound_report(root: Path, symbol: str = "run", module_name: str = "pkg"):
    root.mkdir(parents=True, exist_ok=True)
    source = root / "pkg.py"
    source.write_text("def run(): pass\n", encoding="utf-8")
    registry = PersistentIdentityRegistry(str(root))
    with registry.transaction():
        registry.sync_with_workspace({module_name}, {f"{module_name}::{symbol}"})
        module_id = registry.get_module_id(module_name)
        artifact_id = registry.get_artifact_id(f"{module_name}::{symbol}")
        raw = {
            "_format_version": "3",
            "runtime": {},
            "module_count": 1,
            "full_artifact_count": 1,
            "artifact_count": 1,
            "shared_artifact_count": 0,
            "artifacts": {
                artifact_id: {
                    "artifact_id": artifact_id,
                    "kind": "function",
                    "definer_module": module_id,
                    "consumer_module_indices": [module_id],
                    "consumer_count": 1,
                    "usage": {"direct_calls_module_indices": [module_id]},
                }
            },
            "shared_artifact_keys": [],
            "shared_usage_clusters": [],
            "core_extraction_candidates": [],
        }
        report = bind_compact_artifact_report(
            raw, registry, {module_name: SimpleNamespace(path="pkg.py")}
        )
    path = root / "report.json"
    path.write_bytes(_canonical_bytes(report))
    return report, path, registry, module_id, artifact_id


def test_cross_repository_and_historical_registry_mutation(tmp_path):
    a, path_a, registry_a, module_id, artifact_id = bound_report(tmp_path / "a" / "same")
    _, _, registry_b, module_id_b, artifact_id_b = bound_report(tmp_path / "b" / "same", "other", "other_module")
    assert (module_id, artifact_id) == (module_id_b, artifact_id_b)
    assert registry_a._state["module_registry"]["id_to_path"][module_id] != registry_b._state["module_registry"]["id_to_path"][module_id_b]
    assert registry_a._state["artifact_registry"]["id_to_path"][artifact_id] != registry_b._state["artifact_registry"]["id_to_path"][artifact_id_b]
    with pytest.raises(ReportIdentityError, match="report_repository_mismatch"):
        read_bound_report(path_a, tmp_path / "b" / "same")
    with registry_a.transaction():
        registry_a.sync_with_workspace(set(), set())
        assert module_id in registry_a._state["module_recovery"]
        assert artifact_id in registry_a._state["artifact_recovery"]
        registry_a.run_garbage_collector(max_module_recovery_bytes=0, max_artifact_recovery_bytes=0)
    assert module_id not in registry_a._state["module_recovery"]
    assert artifact_id not in registry_a._state["artifact_recovery"]
    assert module_id not in registry_a._state["module_registry"]["id_to_path"]
    assert artifact_id not in registry_a._state["artifact_registry"]["id_to_path"]
    loaded, catalog = read_bound_report(path_a, tmp_path / "a" / "same")
    assert loaded == a
    assert catalog.modules[module_id] == "pkg"
    assert catalog.artifacts[artifact_id] == "pkg::run"


def test_catalog_dedup_and_report_instance_identity(tmp_path):
    first, _, registry, _, _ = bound_report(tmp_path / "repo")
    with registry.transaction():
        second = bind_compact_artifact_report(
            {**first, "_format_version": "3"},
            registry,
            {"pkg": SimpleNamespace(path="pkg.py")},
        )
    assert first["report_identity"]["index_digest"] == second["report_identity"]["index_digest"]
    assert first["report_identity"]["report_id"] != second["report_identity"]["report_id"]
    assert len(list((registry.registry_dir / "report_indexes").glob("*.json"))) == 1


@pytest.mark.parametrize("change,reason", [
    (lambda r: r["artifacts"].update({"A999/1": r["artifacts"].pop(next(iter(r["artifacts"])))}), "unknown_report_artifact_id"),
    (lambda r: next(iter(r["artifacts"].values())).update(artifact_id="A999/1"), "artifact_key_identity_mismatch"),
    (lambda r: next(iter(r["artifacts"].values())).update(definer_module="999/1"), "unknown_report_definer_id"),
    (lambda r: next(iter(r["artifacts"].values()))["consumer_module_indices"].append("999/1"), "unknown_report_module_id"),
    (lambda r: next(iter(r["artifacts"].values()))["usage"]["direct_calls_module_indices"].append("999/1"), "unknown_usage_module_id"),
    (lambda r: r["shared_artifact_keys"].append("A999/1"), "unknown_report_artifact_id"),
    (lambda r: r["shared_usage_clusters"].append({"modules": ["999/1"], "shared_artifact_keys": []}), "unknown_report_module_id"),
    (lambda r: r["core_extraction_candidates"].append({"consumer_modules": [], "likely_core_modules": [], "top_shared_artifact_keys": ["A999/1"]}), "unknown_report_artifact_id"),
])
def test_semantic_admission_with_valid_digest(tmp_path, change, reason):
    report, path, _, _, _ = bound_report(tmp_path / "repo")
    bad = copy.deepcopy(report)
    change(bad)
    bad["report_digest"] = _report_digest(bad)
    path.write_bytes(_canonical_bytes(bad))
    with pytest.raises(ReportIdentityError, match=reason):
        read_bound_report(path, tmp_path / "repo")


def test_body_and_binding_mutation(tmp_path):
    report, path, _, _, _ = bound_report(tmp_path / "repo")
    bad = copy.deepcopy(report)
    next(iter(bad["artifacts"].values()))["consumer_count"] = 2
    path.write_bytes(_canonical_bytes(bad))
    with pytest.raises(ReportIdentityError, match="report_digest_mismatch"):
        read_bound_report(path, tmp_path / "repo")


def test_same_repo_binding_substitution_and_index_digest_mutation(tmp_path):
    first, path, registry, _, _ = bound_report(tmp_path / "repo")
    with registry.transaction():
        registry.sync_with_workspace({"pkg", "other"}, {"pkg::run"})
        different_body = copy.deepcopy(first)
        different_body["_format_version"] = "3"
        next(iter(different_body["artifacts"].values()))["consumer_count"] = 2
        second = bind_compact_artifact_report(different_body, registry, {"pkg": SimpleNamespace(path="pkg.py")})
    assert first["report_identity"]["index_digest"] != second["report_identity"]["index_digest"]
    bad = copy.deepcopy(first)
    bad["report_identity"]["index_digest"] = second["report_identity"]["index_digest"]
    path.write_bytes(_canonical_bytes(bad))
    with pytest.raises(ReportIdentityError, match="report_digest_mismatch"):
        read_bound_report(path, tmp_path / "repo")
    for copied_digest in (False, True):
        bad = copy.deepcopy(first)
        bad["report_identity"] = second["report_identity"]
        if copied_digest:
            bad["report_digest"] = second["report_digest"]
        path.write_bytes(_canonical_bytes(bad))
        with pytest.raises(ReportIdentityError, match="report_digest_mismatch"):
            read_bound_report(path, tmp_path / "repo")


@pytest.mark.parametrize("mode,reason", [
    ("missing", "historical_index_unavailable"),
    ("modified", "historical_index_corrupt"),
    ("wrong_digest", "report_digest_mismatch"),
])
def test_index_refusal_without_registry_fallback(tmp_path, mode, reason):
    report, path, registry, _, _ = bound_report(tmp_path / "repo")
    index = registry.registry_dir / "report_indexes" / f'{report["report_identity"]["index_digest"]}.json'
    if mode == "missing":
        index.unlink()
    elif mode == "modified":
        index.write_bytes(index.read_bytes() + b" ")
    else:
        report["report_identity"]["index_digest"] = "0" * 64
        path.write_bytes(_canonical_bytes(report))
    with pytest.raises(ReportIdentityError, match=reason):
        read_bound_report(path, tmp_path / "repo")


def test_existing_wrong_definer_is_rejected_with_valid_digest(tmp_path):
    report, path, registry, _, _ = bound_report(tmp_path / "repo")
    with registry.transaction():
        registry.sync_with_workspace({"pkg", "other"}, {"pkg::run"})
        other_id = registry.get_module_id("other")
        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
        raw["_format_version"] = "3"
        raw["artifacts"] = copy.deepcopy(raw["artifacts"])
        next(iter(raw["artifacts"].values()))["definer_module"] = other_id
        with pytest.raises(ReportIdentityError, match="artifact_definer_identity_mismatch"):
            bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})


def test_reader_rejects_existing_wrong_definer_with_independent_digest(tmp_path):
    report, path, registry, _, artifact_id = bound_report(tmp_path / "repo")
    with registry.transaction():
        registry.sync_with_workspace({"pkg", "other"}, {"pkg::run"})
        other_id = registry.get_module_id("other")
        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
        raw["_format_version"] = "3"
        report = bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})
    report["artifacts"][artifact_id]["definer_module"] = other_id
    unsigned = {k: v for k, v in report.items() if k != "report_digest"}
    serialized = json.dumps(unsigned, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    report["report_digest"] = hashlib.sha256(serialized).hexdigest()
    path.write_bytes(_canonical_bytes(report))
    with pytest.raises(ReportIdentityError, match="artifact_definer_identity_mismatch"):
        read_bound_report(path, tmp_path / "repo")


@pytest.mark.parametrize("raw", [
    b'{"x":1,"x":2}',
    b'{"report_identity":{"x":1,"x":2}}',
    b'{"artifacts":{"A1/1":{},"A1/1":{}}}',
])
def test_raw_duplicate_keys_fail_before_binding(tmp_path, raw):
    path = tmp_path / "raw.json"
    path.write_bytes(raw)
    with pytest.raises(ReportIdentityError, match="duplicate_json_key"):
        read_bound_report(path, tmp_path)


@pytest.mark.parametrize("field", ["top", "identity", "artifacts", "block", "usage"])
def test_duplicate_keys_at_real_report_nesting_levels(tmp_path, field):
    report, path, _, module_id, artifact_id = bound_report(tmp_path / "repo")
    if field == "usage":
        report["artifacts"][artifact_id]["usage"] = {
            "calls_detail": [{"module": module_id, "note": "evidence"}]
        }
        report["report_digest"] = _report_digest(report)
    raw = _canonical_bytes(report)
    if field == "top":
        key = b'"artifact_count":1'
    elif field == "identity":
        key = b'"report_type":"compact_artifacts"'
    elif field == "artifacts":
        key = json.dumps(artifact_id).encode() + b':' + _canonical_bytes(report["artifacts"][artifact_id])
    elif field == "block":
        key = json.dumps("definer_module").encode() + b':' + json.dumps(module_id).encode()
    else:
        key = b'"note":"evidence"'
    assert key in raw
    path.write_bytes(raw.replace(key, key + b',' + key, 1))
    with pytest.raises(ReportIdentityError, match="duplicate_json_key"):
        read_bound_report(path, tmp_path / "repo")


@pytest.mark.parametrize("key", [1, True, None])
def test_producer_rejects_non_string_keys(tmp_path, key):
    _, _, registry, _, _ = bound_report(tmp_path / "repo")
    with registry.transaction():
        with pytest.raises(ReportIdentityError, match="non_string_json_key"):
            bind_compact_artifact_report({"_format_version": "3", "artifacts": {}, key: "a", "shared_artifact_keys": [], "shared_usage_clusters": [], "core_extraction_candidates": []}, registry, {})


def test_producer_rejects_nested_and_mixed_json_keys(tmp_path):
    report, _, registry, _, _ = bound_report(tmp_path / "repo")
    for bad_value in ({"1": "a", 1: "b"}, {"nested": {1: "b"}}):
        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
        raw["_format_version"] = "3"
        raw["debug_info"] = bad_value
        with registry.transaction():
            with pytest.raises(ReportIdentityError, match="non_string_json_key"):
                bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})


@pytest.mark.parametrize("number", [b'NaN', b'Infinity', b'-Infinity', b'1e999'])
def test_non_finite_raw_json(tmp_path, number):
    path = tmp_path / "raw.json"
    path.write_bytes(b'{"number":' + number + b'}')
    with pytest.raises(ReportIdentityError, match="non_finite_json_number"):
        read_bound_report(path, tmp_path)


def test_current_and_snapshot_writer_parity(tmp_path):
    report, _, _, _, _ = bound_report(tmp_path / "repo")
    current = tmp_path / "current.json"
    snapshot = tmp_path / "snapshot.json"
    save_compact_artifact_report(report, str(current))
    save_json(report, str(snapshot))
    a, _ = read_bound_report(current, tmp_path / "repo")
    b, _ = read_bound_report(snapshot, tmp_path / "repo")
    assert a == b == report
    assert a["report_identity"]["report_id"] == b["report_identity"]["report_id"]
    assert a["report_digest"] == b["report_digest"]


def test_historical_catalog_duplicate_keys(tmp_path):
    report, path, registry, _, _ = bound_report(tmp_path / "repo")
    digest = report["report_identity"]["index_digest"]
    original = (registry.registry_dir / "report_indexes" / f"{digest}.json").read_bytes()
    duplicate = original[:-1] + b',"schema":"contextor-report-index/v1"}'
    new_digest = hashlib.sha256(duplicate).hexdigest()
    (registry.registry_dir / "report_indexes" / f"{new_digest}.json").write_bytes(duplicate)
    report["report_identity"]["index_digest"] = new_digest
    report["report_digest"] = _report_digest(report)
    path.write_bytes(_canonical_bytes(report))
    with pytest.raises(ReportIdentityError, match="duplicate_json_key"):
        read_bound_report(path, tmp_path / "repo")


def test_historical_catalog_repository_identity_mismatch(tmp_path):
    report, path, registry, _, _ = bound_report(tmp_path / "repo")
    digest = report["report_identity"]["index_digest"]
    index_dir = registry.registry_dir / "report_indexes"
    payload = json.loads((index_dir / f"{digest}.json").read_text(encoding="utf-8"))
    payload["repo_id"] = "foreign-repository"
    serialized = _canonical_bytes(payload)
    replacement_digest = hashlib.sha256(serialized).hexdigest()
    (index_dir / f"{replacement_digest}.json").write_bytes(serialized)
    report["report_identity"]["index_digest"] = replacement_digest
    report["report_digest"] = _report_digest(report)
    path.write_bytes(_canonical_bytes(report))
    with pytest.raises(ReportIdentityError, match="historical_index_identity_mismatch"):
        read_bound_report(path, tmp_path / "repo")


def test_historical_usage_preserves_non_reference_text(tmp_path):
    from contextor.core.report_query import rewrite_selected_indices

    report, path, _, module_id, artifact_id = bound_report(tmp_path / "repo")
    block = report["artifacts"][artifact_id]
    block["usage"] = {
        "calls_detail": [{"module": module_id, "note": module_id}]
    }
    report["report_digest"] = _report_digest(report)
    path.write_bytes(_canonical_bytes(report))
    _, catalog = read_bound_report(path, tmp_path / "repo")
    named, _ = rewrite_selected_indices(report["artifacts"], catalog)
    detail = named["pkg::run"]["usage"]["calls_detail"][0]
    assert detail["module"] == "pkg"
    assert detail["note"] == module_id


def test_valid_json_values_and_nonfinite_producer(tmp_path):
    report, path, registry, _, _ = bound_report(tmp_path / "repo")
    report["debug_info"] = {"unicode": "żółw", "escape": "a\\n\"b", "null": None,
                            "array": (1, 2), "empty": {}, "float": 1.25}
    report["report_digest"] = _report_digest(report)
    path.write_bytes(_canonical_bytes(report))
    loaded, _ = read_bound_report(path, tmp_path / "repo")
    assert loaded["debug_info"]["array"] == [1, 2]
    for value in (float("nan"), float("inf")):
        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
        raw["_format_version"] = "3"
        raw["debug_info"] = {"number": value}
        with registry.transaction():
            with pytest.raises(ReportIdentityError, match="non_finite_json_number"):
                bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})


def test_bound_report_roundtrip_over_long_path(tmp_path):
    import shutil
    from contextor.core.paths import report_io_path

    root = tmp_path / "repo"
    report, _, _, _, _ = bound_report(root)
    base = tmp_path / "long_report_output"
    logical_dir = base / ("a" * 100) / ("b" * 100) / ("c" * 100)
    current = logical_dir / "current.json"
    snapshot = logical_dir / "snapshot.json"
    assert len(str(current)) > 260
    assert len(str(snapshot)) > 260
    try:
        save_compact_artifact_report(report, str(report_io_path(current)))
        save_json(report, str(report_io_path(snapshot)))
        loaded_current, current_catalog = read_bound_report(current, root)
        loaded_snapshot, snapshot_catalog = read_bound_report(snapshot, root)
        assert loaded_current == loaded_snapshot == report
        assert current_catalog == snapshot_catalog
    finally:
        io_base = report_io_path(base)
        if io_base.exists():
            shutil.rmtree(io_base)
