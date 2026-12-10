"""Repository-bound historical identity for compact artifact reports."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import re
import uuid
from collections.abc import Mapping
from pathlib import Path

from contextor.core.paths import atomic_write, report_io_path
from contextor.core.repository_identity import require_repository_identity, registry_meta_path
from contextor.core.report_query import (
    ARTIFACT_ID_RE,
    MODULE_ID_RE,
    IndexCatalog,
    registry_maps_from_state,
)


INDEX_SCHEMA = "contextor-report-index/v1"
REPORT_FORMAT = "4"
DIGEST_RE = re.compile(r"[0-9a-f]{64}")
REPORT_ID_RE = re.compile(r"[0-9a-f]{32}")


class ReportIdentityError(ValueError):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _validate_json_tree(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ReportIdentityError("non_string_json_key")
            _validate_json_tree(item)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _validate_json_tree(item)
        return
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ReportIdentityError("non_finite_json_number")
        return
    raise ReportIdentityError("unsupported_json_value")


def _canonical_bytes(value: dict) -> bytes:
    _validate_json_tree(value)
    return json.dumps(
        value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _report_digest(report: Mapping) -> str:
    unsigned_report = {key: value for key, value in report.items() if key != "report_digest"}
    return _digest(_canonical_bytes(unsigned_report))


def _verify_report_digest(report: Mapping) -> None:
    expected = report.get("report_digest")
    if not isinstance(expected, str) or DIGEST_RE.fullmatch(expected) is None:
        raise ReportIdentityError("invalid_report_digest")
    try:
        actual = _report_digest(report)
    except ReportIdentityError:
        raise
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise ReportIdentityError("invalid_report_payload") from exc
    if not hmac.compare_digest(expected, actual):
        raise ReportIdentityError("report_digest_mismatch")


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReportIdentityError("duplicate_json_key")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ReportIdentityError("non_finite_json_number")


def _strict_json_loads(serialized: bytes) -> dict:
    try:
        payload = json.loads(
            serialized.decode("utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_json_constant,
        )
        _validate_json_tree(payload)
    except ReportIdentityError:
        raise
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise ReportIdentityError("invalid_json_payload") from exc
    if not isinstance(payload, dict):
        raise ReportIdentityError("invalid_report_payload")
    return payload


def _validate_identity_map(value: object, pattern: re.Pattern) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ReportIdentityError("invalid_index_mapping")
    result = {}
    for key, name in value.items():
        if (
            not isinstance(key, str)
            or pattern.fullmatch(key) is None
            or not isinstance(name, str)
            or not name.strip()
        ):
            raise ReportIdentityError("invalid_index_mapping")
        result[key] = name
    if len(set(result.values())) != len(result):
        raise ReportIdentityError("ambiguous_index_mapping")
    return result


def _capture_module_paths(root: Path, modules: Mapping, module_names: set[str]) -> dict[str, str]:
    result = {}
    for name in module_names:
        module = modules.get(name)
        raw_path = getattr(module, "path", None)
        if not raw_path:
            continue
        path = Path(raw_path)
        if path.is_absolute():
            try:
                path = path.relative_to(root)
            except ValueError:
                continue
        if not path.parts or ".." in path.parts:
            continue
        result[name] = path.as_posix()
    return result


def _index_path(registry_dir: Path, digest: str) -> Path:
    if not isinstance(digest, str) or DIGEST_RE.fullmatch(digest) is None:
        raise ReportIdentityError("invalid_index_digest")
    return registry_dir / "report_indexes" / f"{digest}.json"


def _require_reference(value: object, mapping: Mapping[str, str], reason: str) -> str:
    if not isinstance(value, str) or value not in mapping:
        raise ReportIdentityError(reason)
    return value


def _require_object(value: object) -> dict:
    if not isinstance(value, dict):
        raise ReportIdentityError("invalid_report_payload")
    return value


def _require_array(value: object) -> list:
    if not isinstance(value, list):
        raise ReportIdentityError("invalid_report_payload")
    return value


def _validate_module_references(values: object, modules: Mapping[str, str]) -> None:
    for value in _require_array(values):
        _require_reference(value, modules, "unknown_report_module_id")


def _validate_artifact_references(values: object, artifacts: Mapping[str, str]) -> None:
    for value in _require_array(values):
        _require_reference(value, artifacts, "unknown_report_artifact_id")


def _validate_usage_reference(value: object, modules: Mapping[str, str]) -> None:
    if value is None:
        return
    if not isinstance(value, str):
        raise ReportIdentityError("invalid_usage_module_reference")
    if MODULE_ID_RE.fullmatch(value):
        _require_reference(value, modules, "unknown_usage_module_id")


def _is_usage_detail(category: str) -> bool:
    return category.endswith("_detail") or category == "ambiguous_calls_module_indices"


def _validate_usage_references(usage: object, modules: Mapping[str, str]) -> None:
    for category, values in _require_object(usage).items():
        if not isinstance(category, str):
            raise ReportIdentityError("invalid_usage_category")
        for item in _require_array(values):
            if _is_usage_detail(category) and isinstance(item, dict):
                if "module" in item:
                    _validate_usage_reference(item["module"], modules)
            else:
                _validate_usage_reference(item, modules)


def validate_compact_report_references(report: Mapping, catalog: IndexCatalog) -> None:
    blocks = _require_object(report.get("artifacts"))
    for artifact_id, raw_block in blocks.items():
        artifact_id = _require_reference(
            artifact_id, catalog.artifacts, "unknown_report_artifact_id"
        )
        block = _require_object(raw_block)
        if block.get("artifact_id") != artifact_id:
            raise ReportIdentityError("artifact_key_identity_mismatch")
        definer_id = _require_reference(
            block.get("definer_module"), catalog.modules, "unknown_report_definer_id"
        )
        artifact_name = catalog.artifacts[artifact_id]
        owner_name, separator, local_name = artifact_name.partition("::")
        if not separator or not local_name or owner_name != catalog.modules[definer_id]:
            raise ReportIdentityError("artifact_definer_identity_mismatch")
        _validate_module_references(block.get("consumer_module_indices"), catalog.modules)
        if "usage" in block:
            _validate_usage_references(block["usage"], catalog.modules)
    _validate_artifact_references(report.get("shared_artifact_keys"), catalog.artifacts)
    for raw_cluster in _require_array(report.get("shared_usage_clusters")):
        cluster = _require_object(raw_cluster)
        _validate_module_references(cluster.get("modules"), catalog.modules)
        _validate_artifact_references(cluster.get("shared_artifact_keys"), catalog.artifacts)
    for raw_candidate in _require_array(report.get("core_extraction_candidates")):
        candidate = _require_object(raw_candidate)
        _validate_module_references(candidate.get("consumer_modules"), catalog.modules)
        _validate_module_references(candidate.get("likely_core_modules"), catalog.modules)
        _validate_artifact_references(candidate.get("top_shared_artifact_keys"), catalog.artifacts)


def bind_compact_artifact_report(report: dict, registry, modules: Mapping) -> dict:
    if registry._transaction_mode != "write":
        raise RuntimeError("Report binding requires an active registry write transaction.")
    if str(report.get("_format_version")) != "3":
        raise ReportIdentityError("unsupported_source_report_format")
    if not isinstance(report.get("artifacts"), dict):
        raise ReportIdentityError("invalid_report_payload")
    root = Path(registry.repo_path)
    _, module_map, _, artifact_map = registry_maps_from_state(registry._state)
    module_map = _validate_identity_map(module_map, MODULE_ID_RE)
    artifact_map = _validate_identity_map(artifact_map, ARTIFACT_ID_RE)
    index_payload = {
        "schema": INDEX_SCHEMA,
        "repo_id": registry.repo_id,
        "root_path": str(root),
        "modules": module_map,
        "artifacts": artifact_map,
        "module_paths": _capture_module_paths(root, modules, set(module_map.values())),
    }
    catalog = IndexCatalog(
        modules=module_map,
        artifacts=artifact_map,
        module_paths=index_payload["module_paths"],
        historical=True,
    )
    validate_compact_report_references(report, catalog)
    _validate_json_tree(report)
    serialized = _canonical_bytes(index_payload)
    digest = _digest(serialized)
    target = _index_path(registry.registry_dir, digest)
    try:
        existing = target.read_bytes()
    except FileNotFoundError:
        atomic_write(target, serialized)
    else:
        if existing != serialized:
            raise ReportIdentityError("historical_index_corrupt")
    bound_report = {
        **report,
        "_format_version": REPORT_FORMAT,
        "_format_note": (
            "Indexed compact artifact report with an immutable "
            "repository-scoped historical index binding."
        ),
        "report_identity": {
            "report_id": uuid.uuid4().hex,
            "report_type": "compact_artifacts",
            "repo_id": registry.repo_id,
            "root_path": str(root),
            "index_digest": digest,
        },
    }
    bound_report["report_digest"] = _report_digest(bound_report)
    return bound_report


def load_report_catalog(report: Mapping, repo_path: str | Path) -> IndexCatalog:
    if not isinstance(report, Mapping):
        raise ReportIdentityError("invalid_report_payload")
    if str(report.get("_format_version")) != REPORT_FORMAT:
        raise ReportIdentityError("unbound_or_unsupported_report")
    _verify_report_digest(report)
    if not isinstance(report.get("artifacts"), dict):
        raise ReportIdentityError("invalid_report_payload")
    binding = report.get("report_identity")
    if not isinstance(binding, dict):
        raise ReportIdentityError("missing_report_identity")
    report_id = binding.get("report_id")
    if (
        not isinstance(report_id, str)
        or REPORT_ID_RE.fullmatch(report_id) is None
        or binding.get("report_type") != "compact_artifacts"
    ):
        raise ReportIdentityError("invalid_report_identity")
    root = Path(repo_path).expanduser().resolve()
    identity = require_repository_identity(root)
    if (
        binding.get("repo_id") != identity.repo_id
        or not isinstance(binding.get("root_path"), str)
        or Path(binding["root_path"]) != root
    ):
        raise ReportIdentityError("report_repository_mismatch")
    digest = binding.get("index_digest")
    meta_path = registry_meta_path(root)
    if meta_path is None:
        raise ReportIdentityError("repository_identity_unavailable")
    target = _index_path(meta_path.parent, digest)
    try:
        serialized = target.read_bytes()
    except FileNotFoundError as exc:
        raise ReportIdentityError("historical_index_unavailable") from exc
    except OSError as exc:
        raise ReportIdentityError("historical_index_unreadable") from exc
    if _digest(serialized) != digest:
        raise ReportIdentityError("historical_index_corrupt")
    payload = _strict_json_loads(serialized)
    if (
        payload.get("schema") != INDEX_SCHEMA
        or payload.get("repo_id") != identity.repo_id
        or not isinstance(payload.get("root_path"), str)
        or Path(payload["root_path"]) != root
    ):
        raise ReportIdentityError("historical_index_identity_mismatch")
    modules = _validate_identity_map(payload.get("modules"), MODULE_ID_RE)
    artifacts = _validate_identity_map(payload.get("artifacts"), ARTIFACT_ID_RE)
    paths = payload.get("module_paths")
    if not isinstance(paths, dict):
        raise ReportIdentityError("invalid_historical_module_paths")
    module_names = set(modules.values())
    for name, path in paths.items():
        if (
            name not in module_names
            or not isinstance(path, str)
            or not path.strip()
            or Path(path).is_absolute()
            or ".." in Path(path).parts
        ):
            raise ReportIdentityError("invalid_historical_module_paths")
    catalog = IndexCatalog(modules=modules, artifacts=artifacts, module_paths=paths, historical=True)
    validate_compact_report_references(report, catalog)
    return catalog


def read_bound_report(report_path: str | Path, repo_path: str | Path) -> tuple[dict, IndexCatalog]:
    try:
        serialized = report_io_path(report_path).read_bytes()
    except FileNotFoundError as exc:
        raise ReportIdentityError("report_unavailable") from exc
    except OSError as exc:
        raise ReportIdentityError("report_unreadable") from exc
    report = _strict_json_loads(serialized)
    return report, load_report_catalog(report, repo_path)
