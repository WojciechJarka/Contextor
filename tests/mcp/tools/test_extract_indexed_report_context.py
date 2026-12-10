import json
import hashlib
from types import SimpleNamespace

import pytest

from contextor.core.report_identity import _canonical_bytes, _report_digest, bind_compact_artifact_report
from contextor.mcp.tools.extract_indexed_report_context import extract_indexed_report_context
from tests.test_report_identity import bound_report


@pytest.mark.parametrize("representation", [None, "named", "indexed", "auto"])
@pytest.mark.parametrize("fields", [["report_identity"], ["source_report_digest"], ["report_identity", "source_report_digest"], []])
def test_identity_fields_projection_is_total(tmp_path, representation, fields):
    report, path, _, _, _ = bound_report(tmp_path / "repo")
    result = json.loads(extract_indexed_report_context(
        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
        representation=representation, fields=fields,
    ))
    assert result["report_identity"] == report["report_identity"]
    assert result["source_report_digest"] == report["report_digest"]


def _bound_selection(tmp_path, *, large=False):
    report, path, registry, module_id, _ = bound_report(tmp_path / "repo")
    names = [f"consumer.module_{i:03d}" for i in range(60 if large else 5)]
    artifacts = ["pkg::zeta", "pkg::alpha", "pkg::_helper", "pkg::__enter__"]
    with registry.transaction():
        registry.get_artifact_id("pkg::zeta")
        registry.sync_with_workspace({"pkg", *names}, set(artifacts))
        ids = [registry.get_module_id(name) for name in names]
        blocks = {}
        for name in artifacts:
            artifact_id = registry.get_artifact_id(name)
            blocks[artifact_id] = {
                "artifact_id": artifact_id, "definer_module": module_id,
                "consumer_module_indices": ids if name == "pkg::zeta" else [],
                "consumer_count": len(ids) if name == "pkg::zeta" else 0,
                "nested": {"text": "complete }, block"},
            }
        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
        raw["_format_version"] = "3"
        raw["artifacts"] = blocks
        raw["artifact_count"] = len(blocks)
        paths = {"pkg": SimpleNamespace(path="pkg.py")}
        paths.update({name: SimpleNamespace(path=f"consumer/{i:03d}.py") for i, name in enumerate(names)})
        bound = bind_compact_artifact_report(raw, registry, paths)
    path.write_bytes(_canonical_bytes(bound))
    return bound, path, registry, names


def _extract(path, **kwargs):
    return json.loads(extract_indexed_report_context(
        repo_path=str(path.parent), query="pkg.py", report_path=str(path), **kwargs,
    ))


def test_restored_full_blocks_public_api_and_selection(tmp_path):
    report, path, _, _ = _bound_selection(tmp_path)
    all_result = _extract(path, evidence_limit=None, max_items=None)
    assert len(all_result["artifacts"]) == 4
    assert all(block["nested"]["text"] == "complete }, block" for block in all_result["artifacts"].values())
    assert all_result["report_identity"] == report["report_identity"]
    public = _extract(path, public_api_only=True, max_items=None)
    assert set(public["artifacts"]) == {"pkg::zeta", "pkg::alpha", "pkg::__enter__"}
    bounded = _extract(path, max_items=1)
    assert bounded["artifact_count"] == 1
    assert bounded["total_artifact_count"] == 4
    assert bounded["truncated"] is True
    assert len(_extract(path, max_items=None)["artifacts"]) == 4


def test_restored_evidence_and_executable_retries(tmp_path):
    _, path, _, names = _bound_selection(tmp_path)
    default = _extract(path)
    item = default["artifacts"]["pkg::zeta"]
    assert item["consumer_modules"] == names[:3]
    assert item["consumer_count"] == len(names)
    assert item["consumer_modules_truncated"] is True
    assert default["artifacts"]["pkg::alpha"]["consumer_modules_truncated"] is False
    for limit in (0, -1):
        zero = _extract(path, evidence_limit=limit)
        assert zero["artifacts"]["pkg::zeta"]["consumer_modules"] == []
        assert zero["artifacts"]["pkg::zeta"]["consumer_modules_truncated"] is True
    full = _extract(path, evidence_limit=None)
    assert full["artifacts"]["pkg::zeta"]["consumer_modules"] == names
    assert "expand" not in full
    assert "expand" not in _extract(path, fields=["resolution"])
    assert "expand" in _extract(path, fields=["artifacts"])
    custom = _extract(path, resolve_indices=False, public_api_only=True, max_items=4, fields=["artifacts"], evidence_limit=1)
    for retry_name, expected_max in (("retry_with_full_evidence", 4), ("retry_fully_lossless", None)):
        retry = custom["expand"][retry_name]
        assert retry == {"query": "pkg.py", "report_path": str(path), "resolve_indices": False,
                         "public_api_only": True, "max_items": expected_max, "fields": ["artifacts"], "evidence_limit": None}
        result = _extract(path, **{k: v for k, v in retry.items() if k not in {"query", "report_path"}})
        assert result["artifacts"]


def test_restored_representation_selection_and_auto_candidates(tmp_path):
    report, path, _, _ = _bound_selection(tmp_path, large=True)
    invalid = _extract(path, representation="xml")
    assert invalid["allowed_representations"] == ["auto", "indexed", "named"]
    legacy = _extract(path, representation=None)
    assert "representation" not in legacy
    assert legacy["source_report_digest"] == report["report_digest"]
    named = _extract(path, representation="named", resolve_indices=False, max_items=2)
    indexed = _extract(path, representation="indexed", resolve_indices=True, max_items=2)
    assert named["representation"] == "named"
    assert indexed["representation"] == "indexed"
    assert "resolve_via" not in indexed
    assert [v["artifact_id"] for v in named["artifacts"].values()] == [v["artifact_id"] for v in indexed["artifacts"].values()]
    legacy_first = next(iter(_extract(path, max_items=1)["artifacts"].values()))["artifact_id"]
    indexed_first = next(iter(_extract(path, representation="indexed", max_items=1)["artifacts"].values()))["artifact_id"]
    assert legacy_first != indexed_first
    small = _extract(path, representation="auto", max_items=1, evidence_limit=0)
    assert small["representation"] == "named"
    assert small["requested_representation"] == "auto"
    decision = _extract(path, representation="auto", max_items=None, evidence_limit=None)
    assert decision["status"] == "representation_decision_required"
    assert "artifacts" not in decision
    assert decision["sizes"]["bytes_saved"] >= 512
    for mode in ("named", "indexed"):
        options = decision["options"][mode]
        result_bytes = extract_indexed_report_context(
            repo_path=str(path.parent), **options,
        ).encode("utf-8")
        assert len(result_bytes) == decision["sizes"][f"{mode}_bytes"]
    no_artifacts = _extract(path, representation="auto", fields=["resolution", "total_artifact_count"])
    assert no_artifacts["representation"] == "named"
    assert "artifacts" not in no_artifacts
    assert no_artifacts["total_artifact_count"] == 4


def test_restored_auto_retry_renegotiates_and_scope_mismatch_fails_safe(tmp_path, monkeypatch):
    _, path, _, _ = _bound_selection(tmp_path, large=True)
    capped = _extract(path, representation="auto", max_items=None, evidence_limit=0)
    assert capped["representation"] == "named"
    assert capped["expand"]["retry_with_full_evidence"]["representation"] == "auto"
    retry = json.loads(extract_indexed_report_context(repo_path=str(path.parent), **capped["expand"]["retry_with_full_evidence"]))
    assert retry["status"] == "representation_decision_required"
    for mode in ("named", "indexed"):
        explicit = _extract(path, representation=mode, max_items=None, evidence_limit=1)
        assert explicit["expand"]["retry_with_full_evidence"]["representation"] == mode
        expanded = json.loads(extract_indexed_report_context(repo_path=str(path.parent), **explicit["expand"]["retry_with_full_evidence"]))
        assert expanded["representation"] == mode
        assert "expand" not in expanded
    from contextor.core import report_query
    original = report_query.rewrite_selected_indices
    calls = 0

    def mismatch(blocks, catalog, resolve_names=True):
        nonlocal calls
        rewritten, diagnostics = original(blocks, catalog, resolve_names=resolve_names)
        if not resolve_names:
            calls += 1
            if calls == 2:
                rewritten = dict(list(rewritten.items())[:1])
        return rewritten, diagnostics

    monkeypatch.setattr(report_query, "rewrite_selected_indices", mismatch)
    fallback = _extract(path, representation="auto", max_items=None, evidence_limit=None)
    assert fallback["representation"] == "named"
    assert fallback["requested_representation"] == "auto"
    assert fallback["artifact_count"] == 4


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
