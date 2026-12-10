import json
import hashlib
from types import SimpleNamespace

from contextor.core.report_identity import _canonical_bytes, _report_digest, bind_compact_artifact_report
from contextor.mcp.tools.extract_indexed_report_context import extract_indexed_report_context
from tests.test_report_identity import bound_report


def test_historical_named_indexed_parity_without_live_registry(tmp_path, monkeypatch):
    report, path, registry, _, artifact_id = bound_report(tmp_path / "repo")
    with registry.transaction():
        registry.sync_with_workspace(set(), set())
    from contextor.mcp import runtime as mcp_runtime
    from contextor.core import report_query

    def forbidden(*_args, **_kwargs):
        raise AssertionError("current engine/registry must not be queried")

    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", forbidden)
    monkeypatch.setattr(report_query, "catalog_from_registry", forbidden)
    named = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path), representation="named"
    ))
    indexed = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path), representation="indexed"
    ))
    assert named["report_identity"] == indexed["report_identity"] == report["report_identity"]
    assert named["source_report_digest"] == indexed["source_report_digest"] == report["report_digest"]
    assert "pkg::run" in named["artifacts"]
    assert artifact_id in indexed["artifacts"]
    assert "resolve_via" not in indexed


def test_mcp_admission_cannot_be_bypassed_by_projection(tmp_path):
    _, path, _, _, _ = bound_report(tmp_path / "repo")
    raw = path.read_bytes()
    path.write_bytes(raw[:-1] + b',"artifact_count":1}')
    for representation in (None, "named", "indexed", "auto"):
        result = json.loads(extract_indexed_report_context(
            repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
            representation=representation, fields=[], max_items=0,
        ))
        assert result["status"] == "report_identity_unavailable"
        assert result["reason"] == "duplicate_json_key"


def test_v3_report_is_refused_without_current_registry_fallback(tmp_path):
    _, path, _, _, _ = bound_report(tmp_path / "repo")
    path.write_text('{"_format_version":"3","artifacts":{}}', encoding="utf-8")
    result = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path)
    ))
    assert result["status"] == "report_identity_unavailable"
    assert result["reason"] == "unbound_or_unsupported_report"


def test_public_api_filter_and_bounded_historical_projection(tmp_path):
    report, path, registry, module_id, _ = bound_report(tmp_path / "repo")
    with registry.transaction():
        registry.sync_with_workspace({"pkg"}, {"pkg::run", "pkg::_private"})
        private_id = registry.get_artifact_id("pkg::_private")
        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
        raw["_format_version"] = "3"
        raw["artifacts"] = dict(raw["artifacts"])
        raw["artifacts"][private_id] = {
            "artifact_id": private_id, "definer_module": module_id,
            "consumer_module_indices": [module_id], "consumer_count": 1,
        }
        raw["artifact_count"] = 2
        bound = bind_compact_artifact_report(
            raw, registry, {"pkg": SimpleNamespace(path="pkg.py")}
        )
    path.write_bytes(_canonical_bytes(bound))
    all_result = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
        representation="named", evidence_limit=None,
    ))
    public = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
        representation="named", public_api_only=True, evidence_limit=None,
    ))
    assert set(all_result["artifacts"]) == {"pkg::run", "pkg::_private"}
    assert set(public["artifacts"]) == {"pkg::run"}
    bounded = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
        representation="indexed", max_items=1, fields=["artifacts"],
    ))
    assert len(bounded["artifacts"]) == 1
    assert bounded["report_identity"] == bound["report_identity"]
    assert bounded["source_report_digest"] == bound["report_digest"]


def test_auto_representation_decision_keeps_report_identity(tmp_path):
    report, path, registry, module_id, artifact_id = bound_report(tmp_path / "repo")
    consumers = {f"deeply.nested.consumer_module_{i:03d}" for i in range(60)}
    with registry.transaction():
        registry.sync_with_workspace({"pkg", *consumers}, {"pkg::run"})
        consumer_ids = sorted(registry.get_module_id(name) for name in consumers)
        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
        raw["_format_version"] = "3"
        raw["artifacts"] = {
            artifact_id: {
                "artifact_id": artifact_id, "definer_module": module_id,
                "consumer_module_indices": consumer_ids,
                "consumer_count": len(consumer_ids),
            }
        }
        paths = {"pkg": SimpleNamespace(path="pkg.py")}
        paths.update({name: SimpleNamespace(path=f"fixtures/{i:03d}.py") for i, name in enumerate(sorted(consumers))})
        bound = bind_compact_artifact_report(raw, registry, paths)
    path.write_bytes(_canonical_bytes(bound))
    decision = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
        representation="auto", evidence_limit=None,
    ))
    assert decision["status"] == "representation_decision_required"
    assert decision["report_identity"] == bound["report_identity"]
    assert decision["source_report_digest"] == bound["report_digest"]
    assert decision["options"]["named"]["representation"] == "named"
    assert decision["options"]["indexed"]["representation"] == "indexed"
    bounded = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
        representation="named", evidence_limit=3,
    ))
    item = bounded["artifacts"]["pkg::run"]
    assert item["consumer_count"] == 60
    assert len(item["consumer_modules"]) == 3
    assert item["consumer_modules_truncated"] is True
    assert bounded["expand"]["retry_with_full_evidence"]["evidence_limit"] is None
    assert bounded["report_identity"] == bound["report_identity"]


def test_missing_historical_module_path_refuses_file_query_without_workspace_lookup(tmp_path):
    report, path, registry, _, _ = bound_report(tmp_path / "repo")
    old_digest = report["report_identity"]["index_digest"]
    index_dir = registry.registry_dir / "report_indexes"
    payload = json.loads((index_dir / f"{old_digest}.json").read_text(encoding="utf-8"))
    payload["module_paths"] = {}
    serialized = _canonical_bytes(payload)
    new_digest = hashlib.sha256(serialized).hexdigest()
    (index_dir / f"{new_digest}.json").write_bytes(serialized)
    report["report_identity"]["index_digest"] = new_digest
    report["report_digest"] = _report_digest(report)
    path.write_bytes(_canonical_bytes(report))
    file_query = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path), representation="named"
    ))
    assert file_query["resolution"]["status"] == "unavailable"
    assert file_query["resolution"]["reason"] == "historical_module_paths_incomplete"
    module_query = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="module:pkg", report_path=str(path), representation="named"
    ))
    assert module_query["resolution"]["status"] == "matched"
    assert module_query["resolution"]["matches"][0]["path_source"] == "unavailable"
