import json
import re
from pathlib import Path
from contextor.core.paths import report_io_path
from typing import Any

from contextor.core.analysis.state_manager import module_current_truth
from contextor.core.semantic_logging import SemanticLog, begin_semantic_log
from contextor.mcp import query_helpers
from contextor.mcp import report_helpers
from contextor.mcp import runtime as mcp_runtime
from contextor.mcp.diagnostics import diagnostics_summary
from contextor.mcp.output_guard import guard_large_output
from contextor.mcp.representation import serialized_json_bytes
from contextor.mcp.cycle_semantics_views import (
    live_cycle_semantic_diagnostics,
    project_historical_cycle_semantics,
)


PROJECT_ARCHITECTURE_DIRECT_BYTES = 50 * 1024

_REPORT_FILES: tuple[tuple[str, str], ...] = (
    ("summary", "summary.json"),
    ("structure", "structure.json"),
    ("name_collisions", "name_collisions.json"),
    ("artifacts_compact", "artifacts_compact.json"),
    ("graph_analytics", "graph_analytics.json"),
    ("report_diff", "report_diff.json"),
)

_OPTIONAL_REPORT_FILES: tuple[tuple[str, str], ...] = (
    ("cycle_semantics", "cycle_semantics.json"),
)


def _error(code: str, **details: Any) -> str:
    return json.dumps(
        {
            "status": "error",
            "error": code,
            **details,
        },
        indent=2,
        ensure_ascii=False,
    )


def _logged_error(log: SemanticLog | None, code: str, **details: Any) -> str:
    response = _error(code, **details)
    if log is not None and log.wants("response"):
        log.emit("response", status="error", error=code)
    return response


def _stale_module_truths(state: Any) -> dict[str, dict[str, Any]]:
    module_names = set(getattr(state, "modules", {}) or {}) | set(
        getattr(state, "artifacts", {}) or {}
    )
    return {
        module_name: truth
        for module_name in sorted(module_names)
        if not (truth := module_current_truth(state, module_name))["available"]
    }


def _report_generated_at(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None

    generated_at = payload.get("generated_at")
    if isinstance(generated_at, str) and generated_at:
        return generated_at

    report_header = payload.get("report_header")
    if isinstance(report_header, dict):
        generated_at = report_header.get("generated_at")
        if isinstance(generated_at, str) and generated_at:
            return generated_at

    current = payload.get("current")
    if isinstance(current, dict):
        generated_at = current.get("generated_at")
        if isinstance(generated_at, str) and generated_at:
            return generated_at

    runtime = payload.get("runtime")
    if isinstance(runtime, dict):
        generated_at = runtime.get("generated_at")
        if isinstance(generated_at, str) and generated_at:
            return generated_at

    return None


def _load_report(
    root: Path,
    field: str,
    suffix: str,
    *,
    log: SemanticLog | None = None,
) -> tuple[Any, dict[str, Any]]:
    filename = suffix
    try:
        path = report_helpers.get_canonical_report(root, filename)
    except Exception as exc:
        if log is not None and log.wants("report_read"):
            log.emit("report_read", field=field, outcome="lookup_failed", exception_type=type(exc).__name__)
        unavailable = {
            "available": False,
            "state": "unavailable",
            "reason": f"Report lookup failed: {exc}",
        }
        return unavailable, {
            "available": False,
            "field": field,
            "filename": filename,
            "state": "unavailable",
            "reason": unavailable["reason"],
            "serialized_bytes": None,
            "serialized_kib": None,
        }

    if path is None:
        if log is not None and log.wants("report_read"):
            log.emit("report_read", field=field, outcome="not_found")
        unavailable = {
            "available": False,
            "state": "unavailable",
            "reason": f"Completed project report not found: {filename}",
        }
        return unavailable, {
            "available": False,
            "field": field,
            "filename": filename,
            "state": "unavailable",
            "reason": unavailable["reason"],
            "serialized_bytes": None,
            "serialized_kib": None,
        }

    try:
        payload = json.loads(report_io_path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        if log is not None and log.wants("report_read"):
            log.emit("report_read", field=field, outcome="read_or_decode_failed", exception_type=type(exc).__name__)
        unavailable = {
            "available": False,
            "state": "invalid",
            "reason": f"Completed project report could not be read: {exc}",
        }
        return unavailable, {
            "available": False,
            "field": field,
            "filename": filename,
            "report_path": str(path),
            "state": "invalid",
            "reason": unavailable["reason"],
            "serialized_bytes": None,
            "serialized_kib": None,
        }

    payload_bytes = serialized_json_bytes(payload)
    if log is not None and log.wants("report_read"):
        log.emit("report_read", field=field, outcome="read", serialized_bytes=payload_bytes)
    return payload, {
        "available": True,
        "field": field,
        "filename": filename,
        "report_path": str(path),
        "source": "completed_analysis_report",
        "generated_at": _report_generated_at(payload),
        "serialized_bytes": payload_bytes,
        "serialized_kib": payload_bytes / 1024,
    }


def _load_report_bundle(
    root: Path,
    *,
    log: SemanticLog | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    reports: dict[str, Any] = {}
    catalog: dict[str, dict[str, Any]] = {}
    for field, suffix in _REPORT_FILES:
        payload, metadata = _load_report(root, field, suffix, log=log)
        reports[field] = payload
        catalog[field] = metadata
    for field, _suffix in _OPTIONAL_REPORT_FILES:
        payload, metadata = _load_cycle_semantics_report(root, log=log)
        reports[field] = payload
        catalog[field] = metadata
    return reports, catalog


def _cycle_semantics_report_validation_error(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return "cycle_semantics payload must be a dictionary"
    if payload.get("schema_version") != "1.0.0":
        return "unsupported cycle_semantics schema_version"
    if not isinstance(payload.get("report_header"), dict):
        return "cycle_semantics report_header must be a dictionary"
    if payload.get("publication_binding") != {
        "status": "UNVERIFIED_REPORT_VS_CANONICAL_LIVE",
        "canonical_revision": None,
        "live_revision": None,
    }:
        return "cycle_semantics publication_binding is invalid"
    evidence = payload.get("semantic_evidence")
    if not isinstance(evidence, dict):
        return "cycle_semantics semantic_evidence must be a dictionary"
    available = evidence.get("available")
    if type(available) is not bool:
        return "cycle_semantics evidence.available must be boolean"
    freshness = evidence.get("freshness_at_report_generation")
    if not isinstance(freshness, str) or freshness not in {"fresh", "stale", "deferred"}:
        return "cycle_semantics evidence freshness is invalid"
    status = payload.get("status")
    if not isinstance(status, str) or status not in {
        "ok", "partial", "stale", "deferred", "unavailable",
        "projection_unavailable",
    }:
        return "cycle_semantics status is invalid"
    projection = payload.get("projection")
    if not available:
        if status != "unavailable" or freshness != "deferred" or projection is not None:
            return "cycle_semantics unavailable evidence is inconsistent"
        return None
    if status == "unavailable":
        return "cycle_semantics available evidence cannot be unavailable"
    if not isinstance(evidence.get("graph_sha256"), str) or not re.fullmatch(
        r"[0-9a-f]{64}", evidence["graph_sha256"]
    ):
        return "cycle_semantics graph_sha256 is invalid"
    coverage = evidence.get("coverage_status")
    if not isinstance(coverage, str) or coverage not in {
        "FILESYSTEM_STABLE_NON_ATOMIC", "PARTIAL_SOURCE_EVIDENCE",
    }:
        return "cycle_semantics coverage_status is invalid"
    if status == "ok" and (
        freshness != "fresh"
        or coverage != "FILESYSTEM_STABLE_NON_ATOMIC"
        or not isinstance(projection, dict)
    ):
        return "cycle_semantics ok status is inconsistent"
    if status == "partial" and (
        freshness != "fresh"
        or coverage != "PARTIAL_SOURCE_EVIDENCE"
        or not isinstance(projection, dict)
    ):
        return "cycle_semantics partial status is inconsistent"
    if status == "stale" and (
        freshness != "stale" or not isinstance(projection, dict)
    ):
        return "cycle_semantics stale status is inconsistent"
    if status == "deferred" and freshness != "deferred":
        return "cycle_semantics deferred status is inconsistent"
    if status == "projection_unavailable" and (
        projection is not None
        or not isinstance(payload.get("projection_error"), str)
        or not payload["projection_error"]
    ):
        return "cycle_semantics projection failure is inconsistent"
    return None


def _load_cycle_semantics_report(
    root: Path, *, log: SemanticLog | None = None,
) -> tuple[Any, dict[str, Any]]:
    payload, metadata = _load_report(
        root, "cycle_semantics", "cycle_semantics.json", log=log
    )
    metadata = dict(metadata)
    metadata["historical_only"] = True
    metadata["report_live_binding_verified"] = False
    if metadata.get("available") is not True:
        if log is not None and log.wants("cycle_report_validation"):
            log.emit("cycle_report_validation", outcome="not_evaluated", read_state=metadata.get("state"))
        return payload, metadata
    validation_error = _cycle_semantics_report_validation_error(payload)
    if validation_error is None:
        metadata["state"] = "available"
        if log is not None and log.wants("cycle_report_validation"):
            evidence = payload["semantic_evidence"]
            log.emit(
                "cycle_report_validation",
                outcome="valid_structure",
                report_status=payload["status"],
                evidence_available=evidence["available"],
                freshness_at_report_generation=evidence["freshness_at_report_generation"],
                report_live_binding_verified=False,
            )
        return payload, metadata
    invalid = {
        "available": False,
        "state": "invalid",
        "reason": validation_error,
    }
    metadata.update(invalid)
    if log is not None and log.wants("cycle_report_validation"):
        log.emit("cycle_report_validation", outcome="invalid", validation_error=validation_error)
    return invalid, metadata


def _live_state_overlay(
    root: Path, *, log: SemanticLog | None = None,
) -> dict[str, Any]:
    try:
        engine = mcp_runtime.get_or_init_engine(root)
    except Exception as exc:
        if log is not None and log.wants("live_lookup"):
            log.emit("live_lookup", outcome="lookup_failed", exception_type=type(exc).__name__)
        semantic_diagnostics = live_cycle_semantic_diagnostics(
            None,
            None,
        )
        semantic_diagnostics["reason"] = (
            f"Canonical LIVE state lookup failed: {type(exc).__name__}."
        )
        return {
            "available": False,
            "state": "unavailable",
            "reason": f"Canonical LIVE state lookup failed: {exc}",
            "cycle_semantic_diagnostics": semantic_diagnostics,
        }

    state = getattr(engine, "state", None) if engine is not None else None
    if state is None:
        if log is not None and log.wants("live_lookup"):
            log.emit("live_lookup", outcome="no_state")
        return {
            "available": False,
            "state": "unavailable",
            "reason": "No usable canonical LIVE state is available.",
            "cycle_semantic_diagnostics": live_cycle_semantic_diagnostics(
                None,
                None,
            ),
        }

    if log is not None and log.wants("live_lookup"):
        log.emit("live_lookup", outcome="state_returned")

    try:
        diag = diagnostics_summary(root, state)
    except Exception as exc:
        if log is not None and log.wants("live_derivation_failure"):
            log.emit("live_derivation_failure", stage="diagnostics_summary", exception_type=type(exc).__name__)
        diag = {
            "available": False,
            "state": "unavailable",
            "reason": f"Diagnostics summary failed: {exc}",
        }

    try:
        freshness = query_helpers.build_state_freshness(
            root,
            state,
            engine=engine,
        )
    except Exception as exc:
        if log is not None and log.wants("live_derivation_failure"):
            log.emit("live_derivation_failure", stage="state_freshness", exception_type=type(exc).__name__)
        freshness = {
            "canonical_state": (
                "stale"
                if getattr(state, "resync_required", False)
                else "unknown"
            ),
            "workspace_sync": "unverified",
            "canonical_revision": getattr(engine, "revision", None),
            "provenance": getattr(engine, "provenance", None),
            "families": {},
            "advisory_warning": f"Freshness envelope failed: {exc}",
        }

    stale_modules = _stale_module_truths(state)
    if stale_modules:
        freshness = dict(freshness)
        has_untrusted = any(
            truth.get("state") == "unavailable"
            for truth in stale_modules.values()
        )
        freshness["canonical_state"] = (
            "stale"
            if getattr(state, "resync_required", False)
            else "unavailable"
            if has_untrusted
            else "stale"
        )
        existing_warning = freshness.get("advisory_warning")
        stale_warning = (
            "One or more modules have invalid parse freshness metadata; "
            "their canonical facts are untrusted."
            if has_untrusted
            else (
                "One or more modules are parse-stale; canonical facts for those "
                "modules are last-known-good."
            )
        )
        freshness["advisory_warning"] = (
            f"{existing_warning} {stale_warning}"
            if existing_warning
            else stale_warning
        )

    try:
        semantic_diagnostics = live_cycle_semantic_diagnostics(
            state,
            freshness,
            engine=engine,
        )
    except Exception as exc:
        if log is not None and log.wants("live_derivation_failure"):
            log.emit("live_derivation_failure", stage="cycle_semantic_diagnostics", exception_type=type(exc).__name__)
        revision = (
            freshness.get("canonical_revision")
            if isinstance(freshness, dict)
            else None
        )
        if type(revision) is not int or revision < 0:
            revision = None
        semantic_diagnostics = {
            "status": "unavailable",
            "source": "live_canonical_state",
            "canonical_revision": revision,
            "cyclic_scc_count": None,
            "cyclic_module_count": None,
            "unguarded_direct_cyclic_scc_count": None,
            "non_direct_closure_scc_count": None,
            "unresolved_lexical_edge_count": None,
            "direct_candidate_attention_required": None,
            "coverage_status": None,
            "runtime_execution_status": "UNKNOWN_NOT_EVALUATED",
            "reason": (
                "Semantic diagnostic derivation failed: "
                f"{type(exc).__name__}."
            ),
        }

    return {
        "available": True,
        "data_source": "live_canonical_state",
        "module_count": len(getattr(state, "modules", {}) or {}),
        "resync_required": bool(getattr(state, "resync_required", False)),
        "parse_stale_modules": stale_modules,
        "state_freshness": freshness,
        "diagnostics_summary": diag,
        "diagnostics_attention_required": (
            bool(diag.get("attention_required", False))
            if isinstance(diag, dict)
            else False
        ),
        "cycle_semantic_diagnostics": semantic_diagnostics,
    }


def _bundle_state(catalog: dict[str, dict[str, Any]]) -> str:
    available = sum(
        1
        for metadata in catalog.values()
        if metadata.get("available") is True
    )
    if available == len(catalog):
        return "complete"
    if available:
        return "partial"
    return "unavailable"


def _build_payload(
    *,
    selected_fields: list[str],
    reports: dict[str, Any],
    catalog: dict[str, dict[str, Any]],
    live_state: dict[str, Any],
) -> dict[str, Any]:
    bundle_state = _bundle_state({
        field: catalog[field]
        for field, _ in _REPORT_FILES
    })
    selected_available = all(
        catalog[field].get("available") is True
        for field in selected_fields
    )
    payload = {
        "status": "ok" if bundle_state == "complete" and selected_available else "partial",
        "scope": "project",
        "data_source": "completed_analysis_report_bundle",
        "report_bundle_state": bundle_state,
        "available_fields": [field for field, _ in _REPORT_FILES] + [
            field for field, _ in _OPTIONAL_REPORT_FILES
        ],
        "selected_fields": selected_fields,
        "reports": {
            field: reports[field]
            for field in selected_fields
        },
        "report_catalog": catalog,
        "live_state": live_state,
    }
    if not selected_fields and isinstance(
        live_state.get("diagnostics_summary"),
        dict,
    ):
        payload["diagnostics_summary"] = live_state["diagnostics_summary"]
        payload["diagnostics_attention_required"] = live_state.get(
            "diagnostics_attention_required",
            False,
        )
    return payload


def get_project_architecture(
    repo_path: str,
    fields: list[str] | None = None,
    allow_large_output: bool = False,
    cycle_semantics_view: str = "full",
    cycle_semantics_component: str | None = None,
) -> str:
    log = begin_semantic_log(get_project_architecture.__name__)
    if fields is not None and (
        not isinstance(fields, list)
        or any(not isinstance(field, str) for field in fields)
    ):
        return _logged_error(log,
            "invalid_fields",
            expected="array of project report field names or null",
        )
    if not isinstance(allow_large_output, bool):
        return _logged_error(log,
            "invalid_allow_large_output",
            expected="boolean",
        )

    if not isinstance(cycle_semantics_view, str) or cycle_semantics_view not in {
        "overview",
        "diagnostic",
        "full",
    }:
        return _logged_error(log,
            "invalid_cycle_semantics_view",
            allowed_views=["overview", "diagnostic", "full"],
        )
    if cycle_semantics_component is not None and (
        not isinstance(cycle_semantics_component, str)
        or not cycle_semantics_component.strip()
    ):
        return _logged_error(log,
            "invalid_cycle_semantics_component",
            expected="non-empty canonical module identity or null",
        )

    root = Path(repo_path).expanduser().resolve()
    allowed_fields = [field for field, _ in _REPORT_FILES] + [
        field for field, _ in _OPTIONAL_REPORT_FILES
    ]

    if fields is None:
        selected_fields = [field for field, _ in _REPORT_FILES]
    else:
        selected_fields = list(dict.fromkeys(fields))
        unknown_fields = sorted(set(selected_fields) - set(allowed_fields))
        if unknown_fields:
            return _logged_error(log,
                "unsupported_fields",
                unknown_fields=unknown_fields,
                allowed_fields=allowed_fields,
            )

    if "cycle_semantics" not in selected_fields and (
        cycle_semantics_view != "full"
        or cycle_semantics_component is not None
    ):
        return _logged_error(log,
            "invalid_selection",
            reason=(
                "cycle_semantics_view and cycle_semantics_component "
                "apply only when cycle_semantics is selected."
            ),
        )
    if (
        "cycle_semantics" in selected_fields
        and cycle_semantics_view == "full"
        and cycle_semantics_component is not None
    ):
        return _logged_error(log,
            "invalid_selection",
            reason="cycle_semantics_component requires overview or diagnostic view.",
        )

    if log is not None and log.wants("selection"):
        log.emit(
            "selection",
            repository=str(root),
            selected_fields=selected_fields,
            allow_large_output=allow_large_output,
            cycle_semantics_view=cycle_semantics_view,
            component_requested=cycle_semantics_component is not None,
        )

    try:
        reports, catalog = _load_report_bundle(root, log=log)
        if "cycle_semantics" in selected_fields:
            semantic_report, selection_error = project_historical_cycle_semantics(
                reports["cycle_semantics"],
                view=cycle_semantics_view,
                component=cycle_semantics_component,
            )
            if selection_error is not None:
                error = selection_error.pop("error")
                if log is not None and log.wants("cycle_projection"):
                    log.emit(
                        "cycle_projection",
                        outcome="selection_error",
                        view=cycle_semantics_view,
                        error=error,
                        projection_truncated=selection_error.get("projection_truncated"),
                    )
                return _logged_error(log, error, **selection_error)
            reports["cycle_semantics"] = semantic_report
            if log is not None and log.wants("cycle_projection"):
                log.emit(
                    "cycle_projection",
                    outcome="returned",
                    view=cycle_semantics_view,
                    component_requested=cycle_semantics_component is not None,
                )
        live_state = _live_state_overlay(root, log=log)
        if log is not None and log.wants("live_overlay"):
            freshness = live_state.get("state_freshness")
            semantic_diagnostics = live_state.get("cycle_semantic_diagnostics")
            stale_modules = live_state.get("parse_stale_modules")
            log.emit(
                "live_overlay",
                available=live_state.get("available"),
                canonical_state=freshness.get("canonical_state") if isinstance(freshness, dict) else None,
                canonical_revision=freshness.get("canonical_revision") if isinstance(freshness, dict) else None,
                provenance=freshness.get("provenance") if isinstance(freshness, dict) else None,
                workspace_sync=freshness.get("workspace_sync") if isinstance(freshness, dict) else None,
                module_count=live_state.get("module_count"),
                resync_required=live_state.get("resync_required"),
                parse_stale_count=len(stale_modules) if isinstance(stale_modules, dict) else None,
                cycle_semantic_status=semantic_diagnostics.get("status") if isinstance(semantic_diagnostics, dict) else None,
            )
        result = _build_payload(
            selected_fields=selected_fields,
            reports=reports,
            catalog=catalog,
            live_state=live_state,
        )
        if log is not None and log.wants("materialization"):
            log.emit(
                "materialization",
                status=result["status"],
                report_bundle_state=result["report_bundle_state"],
                selected_fields=selected_fields,
            )
        serialized = json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
        )

        guarded = guard_large_output(
            serialized,
            allow_large_output=allow_large_output,
            requested_count=len(selected_fields),
            reason=(
                "Selected project architecture reports exceed the "
                "50 KiB direct-response threshold."
            ),
            retry_instruction=(
                "Inspect report_catalog serialized_bytes/serialized_kib, "
                "retry with fields limited to the report sections you need, "
                "or repeat the identical selection with "
                "allow_large_output=true and preserve any cycle_semantics "
                "view or component parameters."
            ),
            warning_threshold_bytes=PROJECT_ARCHITECTURE_DIRECT_BYTES,
        )
        if guarded == serialized:
            if log is not None and log.wants("output_guard"):
                log.emit("output_guard", outcome="direct", allow_large_output=allow_large_output)
            if log is not None and log.wants("response"):
                log.emit("response", status=result["status"])
            return serialized

        warning = json.loads(guarded)
        if log is not None and log.wants("output_guard"):
            log.emit(
                "output_guard",
                outcome="guarded",
                status=warning.get("status"),
                estimated_output_bytes=warning.get("estimated_output_bytes"),
                warning_threshold_bytes=warning.get("warning_threshold_bytes"),
            )
        retry = {
            "fields": selected_fields,
            "allow_large_output": True,
        }
        if "cycle_semantics" in selected_fields:
            if cycle_semantics_view != "full":
                retry["cycle_semantics_view"] = cycle_semantics_view
            if cycle_semantics_component is not None:
                retry["cycle_semantics_component"] = cycle_semantics_component
        warning.update(
            {
                "scope": "project",
                "report_bundle_state": result["report_bundle_state"],
                "available_fields": allowed_fields,
                "selected_fields": selected_fields,
                "report_catalog": catalog,
                "live_state": live_state,
                "retry": retry,
            }
        )
        response = json.dumps(
            warning,
            indent=2,
            ensure_ascii=False,
        )
        if log is not None and log.wants("response"):
            log.emit("response", status=warning.get("status"))
        return response
    except Exception as exc:
        if log is not None and log.wants("implementation_failure"):
            log.emit("implementation_failure", exception_type=type(exc).__name__)
        return _logged_error(log,
            "project_architecture_failed",
            detail=str(exc),
        )
