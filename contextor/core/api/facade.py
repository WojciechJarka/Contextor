"""
contextor/core/facade.py

Orchestrator for the Contextor analysis pipeline.
Exposes high-level operations for the presentation layer (GUI/CLI)
so they don't have to couple with internal analyzers.
"""

import json
from collections.abc import Callable
import os
import time
from pathlib import Path
from typing import Any

from contextor.core.errors import AnalysisCancelled, checkpoint
from contextor.core.graph.cycles import detect_cycles
from contextor.core.graph.graph import build_graph
from contextor.core.graph.incremental import get_cached_graph
from contextor.core.graph.metrics import compute_graph_metrics
from contextor.core.hotspots import detect_hotspots
from contextor.core.paths import DEFAULT_IGNORED_DIRS, current_report_dir, new_report_run_id, output_dir, repo_key, state_dir
from contextor.core.reference.engine import reset_caches
from contextor.core.reference.index import assemble_reference_index_or_fallback
from contextor.core.runtime_trace import trace_event
from contextor.core.reporting_engine.debt import compute_debt
from contextor.core.reporting_engine.generators import (
    generate_report,
    generate_structure_report,
    generate_summary_report,
    slice_report_for_layer,
)
from contextor.core.reporting_engine.header import build_report_header
from contextor.core.reporting_engine.canonical_artifacts import (
    canonical_artifact_report,
)
from contextor.core.reporting_engine.pipeline import execute_global_pipeline
from contextor.core.reporting_engine.persistent_registry import (
    PersistentIdentityRegistry,
)

from contextor.core.reporting_layer.artifact_usage_report import generate_artifact_usage_report
from contextor.core.reporting_layer.artifact_usage_report_compact import compact_artifact_report
from contextor.core.report_identity import bind_compact_artifact_report
from contextor.core.reporting_layer.reporting_llm import generate_llm_markdown
from contextor.core.reporting_layer.reporting_single_file import (
    generate_single_file_report,
    save_single_file_report,
)
from contextor.core.single_file.single_file_analysis import collect_all_contexts

from contextor.core.symbol_engine.indexer import (
    assemble_collision_facts_or_fallback,
    build_index,
    index_repository,
)
from contextor.core.validator import validate
from contextor.core.validator.collisions import (
    compute_collisions_from_facts,
    materialize_canonical_collision_facts,
    validate_name_collisions,
)
from contextor.core.live_state import (
    hydrate_repository_engine,
    resolve_authoritative_repository_state,
)


def _compute_metrics_and_debt(
    modules,
    graph,
    progress_callback=None,
    collisions=None,
    collision_facts=None,
):
    """
    Shared analytical pipeline extracting graph metrics and tech debt scores.
    """
    checkpoint(progress_callback, "Computing graph metrics...")
    metrics = compute_graph_metrics(graph.hard_edges, graph.soft_edges)

    checkpoint(progress_callback, "Detecting cycles...")
    cycles = detect_cycles(graph.hard_edges, progress_callback=progress_callback)

    checkpoint(progress_callback, "Validating collisions...")
    if collisions is not None:
        all_collisions = collisions
    elif collision_facts is not None:
        all_collisions = compute_collisions_from_facts(collision_facts)
    else:
        all_collisions = validate_name_collisions(modules)

    checkpoint(progress_callback, "Computing tech debt...")
    debt = compute_debt(
        graph.hard_edges,
        graph.soft_edges,
        cycles,
        metrics,
        collisions=all_collisions,
    )
    return metrics, cycles, all_collisions, debt


def _assemble_layer_collision_facts(
    modules,
    *,
    indexed_facts=None,
    state=None,
):
    """Select authoritative collision facts without weakening existing gates.

    Indexed fallback facts are validated by the accepted indexer authority.
    Hydrated facts additionally require the canonical materialization
    completeness validator and a fresh collision state.  Any failed gate
    deliberately falls through to the same repository AST fallback used by
    the existing collision authority.
    """
    if state is not None:
        from contextor.core.analysis.incremental.materialization import (
            collision_facts_complete,
        )

        if (
            getattr(state, "collisions_state", None) == "fresh"
            and collision_facts_complete(state)
        ):
            return state.collision_facts

        return assemble_collision_facts_or_fallback(modules, None)

    return assemble_collision_facts_or_fallback(modules, indexed_facts)


def exclude_state_file(repo_path: str) -> Path:
    """
    Location of the exclude configuration for one repository.

    Keyed by absolute path rather than folder name, so '/work/api' and
    '/private/api' no longer share one configuration. Stored under the
    user state directory, because the installation directory may be
    read-only.
    """

    return state_dir() / "excludes" / f"{repo_key(repo_path)}.json"


def _legacy_exclude_files(repo_path: str) -> list[Path]:
    """
    Pre-1.0.5 locations, still read so existing setups keep working.

    Back then the project root was the package root and state lived in
    its 'ui' directory; the package now sits one level deeper.
    """

    repo_name = Path(repo_path).name
    safe_name = repo_name.replace(" ", "_").replace("/", "_").replace("\\", "_")

    candidates = []

    for base in (
        Path(__file__).resolve().parents[2] / "ui",  # contextor/ui
        Path(__file__).resolve().parents[3] / "ui",  # pre-rebrand <root>/ui
    ):
        candidates.append(base / f"exclude_state_{safe_name}.json")
        candidates.append(base / "exclude_state.json")

    return candidates


def _load_excludes_for_repo(repo_path: str) -> tuple[list, set]:
    """Helper to read soft excludes and auto-exclude dir names for a given repo.
    Returns (excluded_paths, extra_ignored_dirs).
    """

    for state_file in [exclude_state_file(repo_path), *_legacy_exclude_files(repo_path)]:
        if not state_file.exists():
            continue

        try:
            with open(state_file, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue

        excluded = data.get("excluded", [])
        # Auto-exclude dir names stored by exclude_gui (pre-computed list)
        extra_dirs = set(data.get("auto_exclude_dirs", DEFAULT_IGNORED_DIRS))

        return excluded, extra_dirs

    # Sensible defaults when no state file exists
    return [], set(DEFAULT_IGNORED_DIRS)


def _analysis_filters(
    repo_path: str, additional_excludes: list[str] | None = None
) -> tuple[list[str], set]:
    """Combine saved GUI excludes with safe, per-analysis path exclusions.

    ``additional_excludes`` is intentionally ephemeral: MCP and other API
    callers can narrow one analysis without modifying the repository-specific
    exclude state managed by the GUI. Entries identify a repository-relative
    Python file or directory prefix. Absolute entries are accepted only when
    they resolve inside the repository.
    """

    saved_excludes, extra_dirs = _load_excludes_for_repo(repo_path)
    if not additional_excludes:
        return list(saved_excludes), extra_dirs
    if len(additional_excludes) > 500:
        raise ValueError("At most 500 per-analysis exclude paths are allowed.")

    root = Path(repo_path).expanduser().resolve()
    combined = list(saved_excludes)
    known = {str(item).replace("\\", "/").strip("/") for item in combined}

    for item in additional_excludes:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("Exclude paths must be non-empty strings.")
        candidate = Path(item).expanduser()
        if candidate.is_absolute():
            try:
                candidate = candidate.resolve().relative_to(root)
            except ValueError as exc:
                raise ValueError(
                    f"Exclude path is outside the repository: {item}"
                ) from exc

        normalized = candidate.as_posix().removeprefix("./").strip("/")
        if not normalized or ".." in Path(normalized).parts:
            raise ValueError(f"Invalid repository-relative exclude path: {item}")
        if normalized not in known:
            combined.append(normalized)
            known.add(normalized)

    return combined, extra_dirs


def _log_skipped(skipped, log) -> None:
    """
    Reports files that carry a '.py' name but are not analyzable Python.
    """

    if not skipped or not log:
        return

    log(f"Skipped {len(skipped)} file(s) that are not analyzable Python:")

    for item in skipped[:10]:
        log(f"  - {item.path} ({item.reason})")

    if len(skipped) > 10:
        log(f"  … and {len(skipped) - 10} more (see the report)")


def _initialize_repository_identity(repo_root: str | Path) -> PersistentIdentityRegistry:
    """Persist a repository identity before any analysis pipeline starts."""

    root = Path(repo_root).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Repository root does not exist: {root}")

    registry = PersistentIdentityRegistry(str(root))
    registry.ensure_initialized()
    return registry


def _materialize_full_analysis_lineage(
    index,
    registry,
    modules,
    artifacts,
    previous_state=None,
):
    """Materialize current index lineage from finalized active identities."""
    lineage_materialization_started = time.monotonic()
    from contextor.core.analysis.lineage_materialization import (
        LineageOriginUnavailableError,
        LineageResolutionContext,
        build_extracted_callable_interface_descriptors,
        materialized_lineage_source_matches_resolution,
        materialize_lineage_source_facts,
        reresolve_materialized_lineage_source_facts,
    )
    from contextor.core.domain.lineage_facts import (
        LINEAGE_FACTS_SEMANTIC_VERSION,
        LineageFamilyStatus,
        MaterializedLineageSourceFacts,
    )
    from contextor.core.reporting_layer.artifact_usage_report import (
        collect_qualified_artifact_identities,
    )

    eligible_source_keys = {
        Path(str(module.path)).as_posix()
        for module in modules.values()
    }
    extracted_by_source = dict(getattr(index, "lineage_facts_by_source", {}) or {})
    foreign_source_keys = set(extracted_by_source) - eligible_source_keys
    if foreign_source_keys:
        raise ValueError(
            "Extracted lineage contains sources outside the active analysis: "
            f"{sorted(foreign_source_keys)!r}"
        )

    active_module_names = set(modules)
    active_artifact_names = collect_qualified_artifact_identities(artifacts)
    with registry.read_transaction():
        module_registry = registry._state["module_registry"]["path_to_id"]
        artifact_registry = registry._state["artifact_registry"]["path_to_id"]
        active_module_ids = {
            name: module_registry[name]
            for name in sorted(active_module_names)
            if name in module_registry
        }
        active_artifact_ids = {
            name: artifact_registry[name]
            for name in sorted(active_artifact_names)
            if name in artifact_registry
        }

    missing_module_ids = active_module_names - set(active_module_ids)
    missing_artifact_ids = active_artifact_names - set(active_artifact_ids)
    if missing_module_ids or missing_artifact_ids:
        raise ValueError(
            "Finalized identity registry is missing active lineage owners: "
            f"modules={sorted(missing_module_ids)!r}, "
            f"artifacts={sorted(missing_artifact_ids)!r}"
        )

    interface_descriptors = build_extracted_callable_interface_descriptors(
        extracted_by_source,
        active_artifact_ids,
    )

    resolution = LineageResolutionContext(
        active_module_ids=active_module_ids,
        active_artifact_ids=active_artifact_ids,
        active_owner_ids=frozenset(
            (*active_module_ids.values(), *active_artifact_ids.values())
        ),
        interface_descriptors=interface_descriptors,
    )
    previous_lineage_by_source = {}
    previous_state_reusable = (
        previous_state is not None
        and not getattr(previous_state, "resync_required", False)
        and getattr(previous_state, "lineage_facts_state", None) == "fresh"
        and getattr(previous_state, "lineage_query_index_state", None) == "fresh"
        and getattr(previous_state, "lineage_facts_semantic_version", None)
        == LINEAGE_FACTS_SEMANTIC_VERSION
        and getattr(
            previous_state,
            "lineage_semantic_anchor_bindings_complete",
            None,
        )
        is True
        and isinstance(
            getattr(previous_state, "lineage_facts_by_source", None),
            dict,
        )
    )
    if previous_state_reusable:
        previous_lineage_by_source = previous_state.lineage_facts_by_source
    materialized_by_source = {}
    reuse_sources = 0
    reresolve_sources = 0
    materialize_sources = 0
    reresolve_fallback_sources = 0
    reuse_gate_ms = 0.0
    reresolve_calls_ms = 0.0
    materialize_calls_ms = 0.0
    anchor_count = 0
    flow_count = 0
    surface_count = 0
    descriptor_count = 0
    for source_key in sorted(extracted_by_source):
        extracted = extracted_by_source[source_key]
        if extracted.source_key != source_key:
            raise ValueError("Extracted lineage mapping key does not match its source key.")
        materialized = None
        previous_materialized = previous_lineage_by_source.get(source_key)
        previous_source_reusable = (
            extracted.status is LineageFamilyStatus.FRESH
            and isinstance(previous_materialized, MaterializedLineageSourceFacts)
            and previous_materialized.manifest.source_key == source_key
            and previous_materialized.manifest.source_fingerprint == extracted.source_fingerprint
            and previous_materialized.manifest.semantic_version == LINEAGE_FACTS_SEMANTIC_VERSION
            and previous_materialized.manifest.status is LineageFamilyStatus.FRESH
            and previous_materialized.manifest.semantic_anchor_bindings_materialized is True
            and previous_materialized.manifest.anchor_ownership_materialized is True
            and previous_materialized.manifest.flow_ownership_materialized is True
            and previous_materialized.manifest.interface_descriptors_materialized is True
        )
        if previous_source_reusable:
            reuse_gate_started = time.monotonic()
            matches_resolution = materialized_lineage_source_matches_resolution(
                previous_materialized, resolution
            )
            reuse_gate_ms += (time.monotonic() - reuse_gate_started) * 1000.0
            if matches_resolution:
                materialized = previous_materialized
                reuse_sources += 1
            else:
                reresolve_started = time.monotonic()
                try:
                    materialized = reresolve_materialized_lineage_source_facts(
                        previous_materialized, resolution
                    )
                except LineageOriginUnavailableError:
                    materialized = None
                    reresolve_fallback_sources += 1
                else:
                    reresolve_sources += 1
                finally:
                    reresolve_calls_ms += (time.monotonic() - reresolve_started) * 1000.0
        if materialized is None:
            materialize_started = time.monotonic()
            materialized = materialize_lineage_source_facts(extracted, resolution)
            materialize_calls_ms += (time.monotonic() - materialize_started) * 1000.0
            materialize_sources += 1
        if (
            materialized.manifest.source_key != extracted.source_key
            or materialized.manifest.source_fingerprint != extracted.source_fingerprint
        ):
            raise ValueError("Materialized lineage manifest does not match extracted source.")
        materialized_by_source[source_key] = materialized
        anchor_count += len(materialized.anchors)
        flow_count += len(materialized.flows)
        surface_count += len(materialized.surfaces)
        descriptor_count += len(materialized.interface_descriptors)

    missing_source_keys = eligible_source_keys - set(materialized_by_source)
    if missing_source_keys or getattr(index, "skipped", ()):
        family_state = LineageFamilyStatus.DEFERRED.value
    elif any(
        item.manifest.status is LineageFamilyStatus.RESOURCE_LIMIT
        for item in materialized_by_source.values()
    ):
        family_state = LineageFamilyStatus.RESOURCE_LIMIT.value
    else:
        family_state = LineageFamilyStatus.FRESH.value

    lineage_materialization_ms = (
        time.monotonic() - lineage_materialization_started
    ) * 1000.0
    trace_event(
        "ANALYSIS",
        "FULL_ANALYSIS_LINEAGE_MATERIALIZATION",
        elapsed_ms=lineage_materialization_ms,
        operation="lineage_materialization",
        timing_semantics="critical_path_subphase_with_nested_components",
        reuse_sources=reuse_sources,
        reresolve_sources=reresolve_sources,
        materialize_sources=materialize_sources,
        reresolve_fallback_sources=reresolve_fallback_sources,
        reuse_gate_ms=reuse_gate_ms,
        reresolve_calls_ms=reresolve_calls_ms,
        materialize_calls_ms=materialize_calls_ms,
        lineage_sources=len(materialized_by_source),
        lineage_anchors=anchor_count,
        lineage_flows=flow_count,
        lineage_surfaces=surface_count,
        lineage_descriptors=descriptor_count,
        result=(
            f"reuse_sources={reuse_sources};"
            f"reresolve_sources={reresolve_sources};"
            f"materialize_sources={materialize_sources};"
            f"reresolve_fallback_sources={reresolve_fallback_sources};"
            f"reuse_gate_ms={reuse_gate_ms:.3f};"
            f"reresolve_calls_ms={reresolve_calls_ms:.3f};"
            f"materialize_calls_ms={materialize_calls_ms:.3f};"
            f"sources={len(materialized_by_source)};anchors={anchor_count};"
            f"flows={flow_count};surfaces={surface_count};"
            f"descriptors={descriptor_count}"
        ),
    )
    return (
        dict(sorted(materialized_by_source.items())),
        family_state,
        LINEAGE_FACTS_SEMANTIC_VERSION,
    )


def _resolve_repository_target(
    repo_root: str | Path,
    target: str | Path,
    *,
    target_kind: str,
) -> tuple[Path, Path]:
    """Resolve and validate one layer/file target against its repository root."""

    root = Path(repo_root).expanduser().resolve()
    candidate = Path(target).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Repository root does not exist: {root}")
    if candidate == root or root not in candidate.parents:
        raise ValueError(
            f"Selected {target_kind} is outside the repository root: {candidate} (root: {root})"
        )
    if target_kind == "layer" and not candidate.is_dir():
        raise ValueError(f"Selected layer does not exist or is not a directory: {candidate}")
    if target_kind == "file" and not candidate.is_file():
        raise ValueError(f"Selected file does not exist or is not a file: {candidate}")
    return root, candidate


class _StagedProgress:
    """Map every top-level analysis stage into one monotonic progress range."""

    _SCALE = 1000

    def __init__(self, callback, total_stages: int, log=None):
        self._callback = callback
        self._total_stages = total_stages
        self._current_stage = 0
        self._label = "Preparing analysis"
        self._log = log
        self._cancellation_enabled = True

    def enter_non_cancellable_phase(self) -> None:
        if not self._cancellation_enabled:
            return

        if not self._emit(0.0, self._label):
            raise AnalysisCancelled()

        self._cancellation_enabled = False

    def begin(self, label: str):
        """Start a stage and return its bounded item-level progress callback."""

        if self._current_stage >= self._total_stages:
            raise RuntimeError("Progress plan contains more stages than declared")
        self._current_stage += 1
        self._label = label
        if self._log:
            self._log(f"[PROGRESS] Step {self._current_stage}/{self._total_stages}: {label}")
        if not self._emit(0.0, label):
            raise AnalysisCancelled()
        return self.items

    def items(self, completed, total, filename):
        ratio = (completed / total) if total else 0.0
        ratio = min(1.0, max(0.0, ratio))
        detail = str(filename) if filename else self._label
        return self._emit(ratio, detail)

    def finish(self):
        self._current_stage = self._total_stages
        self._emit(1.0, "Analysis complete")

    def _emit(self, ratio: float, detail: str):
        if self._callback is None:
            return True
        completed = int(((self._current_stage - 1) + ratio) * self._SCALE)
        total = self._total_stages * self._SCALE
        message = f"Step {self._current_stage}/{self._total_stages}: {self._label} — {detail}"
        result = self._callback(completed, total, message)
        return (
            not self._cancellation_enabled
            or result is not False
        )


class ContextorFacade:
    """
    Main entry point for executing static analysis workflows.
    Provides isolated static methods bridging the presentation layer (GUI/CLI)
    with the underlying graph building and heuristic evaluation logic.
    """

    @staticmethod
    def analyze_project(
        path: str,
        log=None,
        progress_callback=None,
        additional_excludes: list[str] | None = None,
        owner: str = "desktop_analysis",
        *,
        cycle_source_preparation_preview: bool = False,
        cycle_source_publication_opt_in: bool = False,
        cycle_partial_source_publication_opt_in: bool = False,
        cycle_source_selection: str = "HARD_ONLY",
        cycle_optional_source_publication_opt_in: bool = False,
    ) -> list:
        """
        Analyzes full project hierarchy, builds dependency graph, evaluates
        technical debt, detects cycles and saves all generated artifacts.

        Args:
            path: Absolute string path to the project root directory.
            log: Optional callback function for streaming stdout progress.
            progress_callback: Optional callback for progress percentage (completed, total, filename).
            additional_excludes: Optional list of additional directory paths to exclude.
            owner: Analysis caller identity (desktop_analysis, mcp_analysis, cli_analysis).

        Returns:
            list: List of architectural validation errors, if any.
        """
        facade_started = time.monotonic()
        live_publish_idempotency_key = None
        live_publish_job_id = None
        live_publish_service_instance_id = None
        live_publish_process_start_identity = None
        live_publish_expected_state_id = None
        live_publish_expected_revision = None

        if type(cycle_source_preparation_preview) is not bool:
            raise ValueError(
                "cycle_source_preparation_preview must be bool"
            )

        if type(cycle_source_publication_opt_in) is not bool:
            raise ValueError(
                "cycle_source_publication_opt_in must be bool"
            )

        if (
            cycle_source_publication_opt_in
            and not cycle_source_preparation_preview
        ):
            raise ValueError(
                "cycle_source_publication_opt_in requires "
                "cycle_source_preparation_preview=True"
            )

        if type(cycle_partial_source_publication_opt_in) is not bool:
            raise ValueError(
                "cycle_partial_source_publication_opt_in must be bool"
            )

        if (
            cycle_partial_source_publication_opt_in
            and not cycle_source_preparation_preview
        ):
            raise ValueError(
                "cycle_partial_source_publication_opt_in requires "
                "cycle_source_preparation_preview=True"
            )

        if (
            type(cycle_source_selection) is not str
            or cycle_source_selection not in {
                "HARD_ONLY",
                "OPTIONAL_NAMED_CHILDREN",
            }
        ):
            raise ValueError(
                "cycle_source_selection must be "
                "HARD_ONLY or OPTIONAL_NAMED_CHILDREN"
            )

        if (
            cycle_source_selection == "OPTIONAL_NAMED_CHILDREN"
            and not cycle_source_preparation_preview
        ):
            raise ValueError(
                "OPTIONAL_NAMED_CHILDREN requires "
                "cycle_source_preparation_preview=True"
            )

        if (
            cycle_source_selection == "OPTIONAL_NAMED_CHILDREN"
            and (
                cycle_source_publication_opt_in
                or cycle_partial_source_publication_opt_in
            )
        ):
            raise ValueError(
                "OPTIONAL_NAMED_CHILDREN publication unsupported"
            )

        if type(cycle_optional_source_publication_opt_in) is not bool:
            raise ValueError(
                "cycle_optional_source_publication_opt_in must be bool"
            )

        if (
            cycle_optional_source_publication_opt_in
            and not cycle_source_preparation_preview
        ):
            raise ValueError(
                "cycle_optional_source_publication_opt_in requires "
                "cycle_source_preparation_preview=True"
            )

        if (
            cycle_optional_source_publication_opt_in
            and cycle_source_selection != "OPTIONAL_NAMED_CHILDREN"
        ):
            raise ValueError(
                "cycle_optional_source_publication_opt_in requires "
                "cycle_source_selection=OPTIONAL_NAMED_CHILDREN"
            )

        cycle_source_preparation = None

        def emit_stage_end(stage: str, started: float) -> None:
            elapsed_ms = (time.monotonic() - started) * 1000.0
            trace_event(
                "ANALYSIS",
                "FULL_ANALYSIS_STAGE_END",
                stage=stage,
                operation=stage,
                elapsed_ms=elapsed_ms,
                timing_semantics="critical_path_stage",
                result=f"stage={stage};elapsed_ms={elapsed_ms:.3f}",
            )

        def emit_stage_component(
            stage: str,
            component: str,
            elapsed_ms: float,
            *,
            status: str | None = None,
        ) -> None:
            trace_event(
                "ANALYSIS",
                "FULL_ANALYSIS_STAGE_COMPONENT_END",
                stage=stage,
                component=component,
                operation=f"{stage}:{component}",
                elapsed_ms=elapsed_ms,
                timing_semantics="critical_path_stage_component",
                status=status,
                result=(
                    f"stage={stage};component={component};"
                    f"elapsed_ms={elapsed_ms:.3f}"
                ),
            )

        def emit_stage_component_end(
            stage: str,
            component: str,
            started: float,
            *,
            status: str | None = None,
        ) -> float:
            elapsed_ms = (time.monotonic() - started) * 1000.0
            emit_stage_component(
                stage,
                component,
                elapsed_ms,
                status=status,
            )
            return elapsed_ms

        identity_and_setup_started = facade_started

        component_started = time.monotonic()
        progress = _StagedProgress(progress_callback, total_stages=8, log=log)
        progress.begin("Initializing repository identity")
        emit_stage_component_end(
            "identity_and_setup",
            "progress_setup",
            component_started,
        )

        component_started = time.monotonic()
        registry = _initialize_repository_identity(path)
        path = str(registry.repo_path.resolve())
        emit_stage_component_end(
            "identity_and_setup",
            "repository_identity",
            component_started,
        )

        component_started = time.monotonic()
        previous_canonical_state = resolve_authoritative_repository_state(
            path, _lease_held=True
        )
        emit_stage_component_end(
            "identity_and_setup",
            "authoritative_state_resolution",
            component_started,
        )

        component_started = time.monotonic()
        reset_caches()
        emit_stage_component_end(
            "identity_and_setup",
            "cache_reset",
            component_started,
        )

        component_started = time.monotonic()
        if log:
            log("Starting directory indexing...")
        excludes, extra_dirs = _analysis_filters(path, additional_excludes)
        index_progress = progress.begin("Indexing repository files")
        emit_stage_component_end(
            "identity_and_setup",
            "analysis_filters_and_index_progress",
            component_started,
        )
        emit_stage_end("identity_and_setup", identity_and_setup_started)

        indexing_started = time.monotonic()
        index = index_repository(
            path,
            excludes=excludes,
            extra_ignored_dirs=extra_dirs,
            progress_callback=index_progress,
        )
        modules = index.modules
        from contextor.core.reference.shared import (
            materialize_reexport_facts_by_module,
        )
        canonical_reexport_facts = (
            materialize_reexport_facts_by_module(
                modules,
                index.reference_facts_by_module,
            )
        )

        emit_stage_end("indexing", indexing_started)

        reference_and_collision_started = time.monotonic()
        reference_index = assemble_reference_index_or_fallback(
            modules, path, index.reference_facts_by_module
        )

        # Accept only complete index-worker facts; otherwise preserve the
        # existing authoritative full-domain AST fallback.
        collision_facts = assemble_collision_facts_or_fallback(
            modules, index.collision_facts_by_module
        )
        all_collisions = compute_collisions_from_facts(collision_facts)

        from contextor.core.graph.resolver import build_trie, detect_package_root
        trie = build_trie(modules.keys())
        package_root = detect_package_root(modules, trie)

        emit_stage_end("reference_and_collision", reference_and_collision_started)

        if log:
            log(f"Found {len(modules)} modules. Fetching graph...")
            _log_skipped(index.skipped, log)
        progress.begin("Resolving dependency graph")
        graph_progress = progress.items

        graph_started = time.monotonic()
        graph, cache_hit = get_cached_graph(
            modules, 
            lambda m: build_graph(
                m,
                trie=trie,
                package_root=package_root,
                progress_callback=graph_progress,
                reexport_facts_by_module=canonical_reexport_facts,
            ),
            reexport_facts_by_module=canonical_reexport_facts,
        )

        emit_stage_end("graph", graph_started)

        if log:
            log(f"Graph validation (cache_hit={cache_hit})...")
        validation_progress = progress.begin("Validating dependency graph")

        validation_started = time.monotonic()
        errors = validate(
            modules, 
            graph, 
            progress_callback=validation_progress,
            collisions=all_collisions,
            collision_facts=collision_facts,
        )

        emit_stage_end("validation", validation_started)

        repo_name = Path(path).name

        metrics_progress = progress.begin("Computing metrics, cycles and debt")

        metrics_started = time.monotonic()
        metrics, cycles, all_collisions, debt = _compute_metrics_and_debt(
            modules,
            graph,
            progress_callback=metrics_progress,
            collisions=all_collisions,
            collision_facts=collision_facts,
        )

        emit_stage_end("metrics", metrics_started)

        cycle_semantics = None
        cycle_semantics_state = "deferred"
        cycle_semantics_invalidation_reason = None
        semantic_started_ns = time.perf_counter_ns()

        try:
            from contextor.core.cycle_semantics.materialization import (
                materialize_cycle_semantics,
            )
            from contextor.core.cycle_semantics.lifecycle import (
                classify_full_cycle_semantics,
            )

            cycle_semantics = materialize_cycle_semantics(
                path,
                graph.hard_edges,
                {
                    module_id: module.path
                    for module_id, module in modules.items()
                },
                index.source_fingerprints_by_module,
            )

            (
                cycle_semantics_state,
                cycle_semantics_invalidation_reason,
            ) = classify_full_cycle_semantics(
                cycle_semantics
            )

        except AnalysisCancelled:
            raise

        except Exception as exc:
            cycle_semantics = None
            cycle_semantics_state = "deferred"
            cycle_semantics_invalidation_reason = None

            if log:
                log(
                    "Warning: cycle-semantic materialization "
                    "unavailable ("
                    + type(exc).__name__
                    + ")."
                )

            trace_event(
                "FULL",
                "CYCLE_SEMANTICS_MATERIALIZATION_ERROR",
                status="deferred",
                exception_class=type(exc).__name__,
            )

        finally:
            trace_event(
                "FULL",
                "CYCLE_SEMANTICS_MATERIALIZATION",
                elapsed_ms=(
                    time.perf_counter_ns()
                    - semantic_started_ns
                ) / 1_000_000.0,
                status=cycle_semantics_state,
                count=(
                    len(cycle_semantics.cyclic_modules)
                    if cycle_semantics is not None
                    else 0
                ),
                reason=(
                    cycle_semantics_invalidation_reason
                    or "NONE"
                ),
            )

        if cycle_source_preparation_preview:
            from contextor.core.cycle_semantics.original_worker_preparation import (
                OriginalWorkerManifestPreparation,
                prepare_original_worker_cycle_manifest,
            )
            from contextor.core.cycle_semantics.original_worker_reindex_planning import (
                plan_original_worker_reindex,
                verify_original_worker_reindex,
            )

            def preview_unavailable(reason):
                return OriginalWorkerManifestPreparation(
                    status="UNAVAILABLE",
                    reason=reason,
                    manifest=None,
                    source_modules=(),
                    source_selection=cycle_source_selection,
                )

            if (
                cycle_semantics is None
                or cycle_semantics_state != "fresh"
            ):
                cycle_source_preparation = preview_unavailable(
                    "CYCLE_SEMANTICS_NOT_FRESH"
                )
            elif (
                cycle_semantics.coverage_status
                != "FILESYSTEM_STABLE_NON_ATOMIC"
                or cycle_semantics.source_issues
            ):
                cycle_source_preparation = preview_unavailable(
                    "CYCLE_SOURCE_EVIDENCE_INCOMPLETE"
                )
            else:
                try:
                    plan = plan_original_worker_reindex(
                        index,
                        graph.hard_edges,
                        source_selection=cycle_source_selection,
                    )

                    if plan.status != "READY_FOR_REINDEX_NON_ATOMIC":
                        cycle_source_preparation = preview_unavailable(
                            "PLAN_" + (
                                plan.reason or "UNAVAILABLE"
                            )
                        )
                    else:
                        captured_index = index_repository(
                            path,
                            excludes=excludes,
                            extra_ignored_dirs=extra_dirs,
                            source_capture_module_ids=(
                                plan.selected_module_ids
                            ),
                        )

                        captured_modules = captured_index.modules

                        captured_reexport_facts = (
                            materialize_reexport_facts_by_module(
                                captured_modules,
                                captured_index.reference_facts_by_module,
                            )
                        )

                        captured_trie = build_trie(
                            captured_modules.keys()
                        )
                        captured_package_root = detect_package_root(
                            captured_modules,
                            captured_trie,
                        )

                        captured_graph = build_graph(
                            captured_modules,
                            trie=captured_trie,
                            package_root=captured_package_root,
                            reexport_facts_by_module=(
                                captured_reexport_facts
                            ),
                        )

                        verification = verify_original_worker_reindex(
                            plan,
                            index,
                            graph.hard_edges,
                            captured_index,
                            captured_graph.hard_edges,
                        )

                        if verification.status != (
                            "REINDEX_COHERENT_SELECTED_BYTES_NON_ATOMIC"
                        ):
                            cycle_source_preparation = preview_unavailable(
                                "VERIFY_" + (
                                    verification.reason
                                    or "UNAVAILABLE"
                                )
                            )
                        else:
                            cycle_source_preparation = (
                                prepare_original_worker_cycle_manifest(
                                    captured_index,
                                    captured_graph.hard_edges,
                                    cycle_semantics,
                                    source_selection=cycle_source_selection,
                                )
                            )

                except AnalysisCancelled:
                    raise

                except Exception as exc:
                    cycle_source_preparation = preview_unavailable(
                        "PREVIEW_EXECUTION_ERROR:"
                        + type(exc).__name__
                    )

            trace_event(
                "FULL",
                "CYCLE_SOURCE_PREPARATION_PREVIEW",
                status=cycle_source_preparation.status,
                reason=(
                    cycle_source_preparation.reason or "NONE"
                ),
                source_count=len(
                    cycle_source_preparation.source_modules
                ),
                authority=(
                    "PREPARED_ONLY_NOT_CANONICALLY_PUBLISHED"
                ),
            )

        from datetime import datetime
        datestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        report_progress = progress.begin("Generating architectural reports")

        reports_started = time.monotonic()
        report_result = execute_global_pipeline(
            repo_name=repo_name,
            modules=modules,
            graph=graph,
            metrics=metrics,
            cycles=cycles,
            debt=debt,
            runtime={"cache_hit": cache_hit},
            root_path=path,
            log=log,
            collisions=all_collisions,
            collision_facts=collision_facts,
            progress_callback=report_progress,
            skipped_files=index.skipped,
            datestamp=datestamp,
            trie=trie,
            package_root=package_root,
            symbol_facts_by_module=index.symbol_facts_by_module,
            reference_index=reference_index,
            test_facts_by_path=index.test_facts_by_path,
            automatic_test_dirs=index.automatic_test_dirs,
            cycle_semantics_report_requested=True,
            cycle_semantics_snapshot=cycle_semantics,
            cycle_semantics_freshness=(
                cycle_semantics_state
            ),
            cycle_semantics_invalidation_reason=(
                cycle_semantics_invalidation_reason
            ),
        )

        emit_stage_end("reports", reports_started)

        if log and report_result.get("high_risk_layers"):
            high_risk_layers = ", ".join(report_result["high_risk_layers"])
            log(f"Generated additional reports for high risk layers: {high_risk_layers}")

        canonical_materialization_started = time.monotonic()
        canonical_setup_started = canonical_materialization_started
        analysis_result = report_result.get("_analysis_result")

        if (
            cycle_source_preparation_preview
            and analysis_result is not None
        ):
            analysis_result.cycle_source_preparation_preview = (
                cycle_source_preparation
            )

        progress.begin("Persisting canonical LIVE snapshot")
        if analysis_result:
            from contextor.core.analysis.state_manager import (
                FileStateManager,
                RepositoryAnalysisState,
                artifact_consumption_is_fresh,
                build_syntax_diagnostics_from_index,
                build_canonical_artifact_consumption,
                dependency_matrix_inputs_are_fresh,
                save_engine_state,
                validate_canonical_artifact_consumption_coverage,
            )
            from contextor.core.paths import repo_cache_dir
            from contextor.core.live_state.store import read_metadata
            from contextor.core.reporting_engine.graph_analytics import (
                compute_dependency_matrix_from_state,
                compute_shared_usage_clusters_from_state,
                compute_topology_analytics,
                is_valid_shared_usage_clusters_handoff,
            )

            emit_stage_component_end(
                "canonical_materialization",
                "setup_and_imports",
                canonical_setup_started,
            )

            component_started = time.monotonic()
            graph = getattr(analysis_result, "graph", None)
            hard_edges = getattr(graph, "hard_edges", {}) if graph else {}
            soft_edges = getattr(graph, "soft_edges", {}) if graph else {}
            metrics = getattr(analysis_result, "metrics", {})
            topology_analytics = compute_topology_analytics(hard_edges, soft_edges, metrics) if hard_edges else {}
            emit_stage_component_end(
                "canonical_materialization",
                "topology_analytics",
                component_started,
            )

            component_started = time.monotonic()
            from contextor.core.analysis.incremental.materialization import _validate_collision_facts_dict
            cf = getattr(analysis_result, "collision_facts", None)
            mods = getattr(analysis_result, "modules", {})
            is_collision_complete = _validate_collision_facts_dict(cf, mods)

            if is_collision_complete:
                canonical_collisions = compute_collisions_from_facts(cf)
                cf = materialize_canonical_collision_facts(cf)
                collisions_state = "fresh"
            else:
                canonical_collisions = []
                collisions_state = "deferred"
            emit_stage_component_end(
                "canonical_materialization",
                "collision_canonicalization",
                component_started,
            )

            component_started = time.monotonic()
            raw_artifacts = getattr(analysis_result, "artifacts", {}) or {}
            canonical_consumption = build_canonical_artifact_consumption(raw_artifacts)
            emit_stage_component_end(
                "canonical_materialization",
                "artifact_consumption",
                component_started,
            )

            component_started = time.monotonic()
            from contextor.core.reference.module_usage_reuse import (
                build_module_usage_baseline_with_reuse,
            )
            file_state_manager = report_result.get("_file_state_manager")
            module_usages, module_usages_manifest = (
                build_module_usage_baseline_with_reuse(
                    mods,
                    previous_canonical_state.state if previous_canonical_state else None,
                    file_state_manager,
                )
            )
            emit_stage_component_end(
                "canonical_materialization",
                "module_usage_reuse",
                component_started,
            )

            component_started = time.monotonic()
            # Exact canonical coverage trust gate (no truthiness)
            consumption_valid = validate_canonical_artifact_consumption_coverage(
                canonical_consumption,
                raw_artifacts,
            )
            syntax_diagnostics_by_path, syntax_diagnostics_state = (
                build_syntax_diagnostics_from_index(index)
            )
            emit_stage_component_end(
                "canonical_materialization",
                "canonical_validation",
                component_started,
            )

            component_started = time.monotonic()
            (
                lineage_facts_by_source,
                lineage_facts_state,
                lineage_facts_semantic_version,
            ) = _materialize_full_analysis_lineage(
                index,
                registry,
                mods,
                raw_artifacts,
                previous_state=(
                    previous_canonical_state.state
                    if previous_canonical_state
                    else None
                ),
            )
            emit_stage_component_end(
                "canonical_materialization",
                "lineage_materialization",
                component_started,
            )
            component_started = time.monotonic()
            from contextor.core.lineage_query.index import (
                build_lineage_query_indexes,
            )

            (
                lineage_owner_source_index,
                lineage_source_owner_index,
                lineage_semantic_anchor_bindings_complete,
            ) = build_lineage_query_indexes(lineage_facts_by_source)
            lineage_query_index_state = (
                "not_materialized"
                if lineage_facts_state == "not_materialized"
                else "fresh"
            )
            emit_stage_component_end(
                "canonical_materialization",
                "lineage_query_indexes",
                component_started,
            )

            component_started = time.monotonic()
            from contextor.core.reference.shared import (
                validate_reexport_facts_by_module,
            )
            if not validate_reexport_facts_by_module(
                canonical_reexport_facts,
                mods,
            ):
                raise RuntimeError(
                    "Canonical re-export facts do not cover the current module domain."
                )
            state = RepositoryAnalysisState(
                modules=mods,
                typing_guard_evidence=dict(index.typing_guard_evidence),
                artifacts=raw_artifacts,
                reexport_facts_by_module=canonical_reexport_facts,
                dependency_graph=graph,
                trie=getattr(analysis_result, "trie", None),
                package_root=getattr(analysis_result, "package_root", ""),
                artifact_consumption=canonical_consumption,
                artifact_consumption_state="fresh" if consumption_valid else "stale",
                syntax_diagnostics_by_path=syntax_diagnostics_by_path,
                syntax_diagnostics_state=syntax_diagnostics_state,
                module_usages=module_usages,
                module_usages_manifest=module_usages_manifest,
                lineage_facts_by_source=lineage_facts_by_source,
                lineage_facts_state=lineage_facts_state,
                lineage_facts_semantic_version=lineage_facts_semantic_version,
                lineage_owner_source_index=lineage_owner_source_index,
                lineage_source_owner_index=lineage_source_owner_index,
                lineage_query_index_state=lineage_query_index_state,
                lineage_semantic_anchor_bindings_complete=(
                    lineage_semantic_anchor_bindings_complete
                    if lineage_query_index_state == "fresh"
                    else False
                ),
                metrics=metrics,
                topology_analytics=topology_analytics,
                topology_metrics_state="fresh",
                cycles=getattr(analysis_result, "cycles", []),
                cycles_state="fresh",
                cycle_semantics=cycle_semantics,
                cycle_semantics_state=(
                    cycle_semantics_state
                ),
                cycle_semantics_invalidation_reason=(
                    cycle_semantics_invalidation_reason
                ),
                collision_facts=cf if isinstance(cf, dict) else {},
                collisions=canonical_collisions,
                collisions_state=collisions_state,
                layer_information={
                    "layer_index": getattr(analysis_result, "layer_index", []),
                    "hotspots": getattr(analysis_result, "hotspots", []),
                    "debt": getattr(analysis_result, "debt", {}),
                    "summary_data": getattr(analysis_result, "summary_data", {}),
                },
                dependency_matrix={},
                dependency_matrix_state="deferred",
                shared_usage_clusters=[],
                shared_usage_clusters_state="deferred",
            )

            if getattr(analysis_result, "resync_required", False):
                state.resync_required = True

            from contextor.core.analysis.incremental.materialization import (
                ensure_cached_analytics,
            )

            ensure_cached_analytics(state)

            emit_stage_component_end(
                "canonical_materialization",
                "state_construction",
                component_started,
            )

            # Compute Dependency Matrix from canonical state (independent failure & graph trust)
            component_started = time.monotonic()
            if dependency_matrix_inputs_are_fresh(state):
                try:
                    _dm_candidate = compute_dependency_matrix_from_state(state)
                except Exception:
                    state.dependency_matrix_state = "stale"
                else:
                    state.dependency_matrix = _dm_candidate
                    state.dependency_matrix_state = "fresh"
            else:
                state.dependency_matrix_state = "stale"
            emit_stage_component_end(
                "canonical_materialization",
                "dependency_matrix",
                component_started,
            )

            # Compute Shared Usage Clusters from canonical state (independent failure & AC trust)
            component_started = time.monotonic()
            if artifact_consumption_is_fresh(state):
                raw_shared_usage_clusters = report_result.get(
                    "_raw_shared_usage_clusters"
                )
                if is_valid_shared_usage_clusters_handoff(
                    raw_shared_usage_clusters,
                    artifact_data=report_result.get("_artifact_data"),
                    raw_artifacts=raw_artifacts,
                ):
                    state.shared_usage_clusters = list(
                        raw_shared_usage_clusters.clusters
                    )
                    state.shared_usage_clusters_state = "fresh"
                else:
                    try:
                        _suc_candidate = compute_shared_usage_clusters_from_state(state)
                    except Exception:
                        state.shared_usage_clusters_state = "stale"
                    else:
                        state.shared_usage_clusters = _suc_candidate
                        state.shared_usage_clusters_state = "fresh"
            else:
                state.shared_usage_clusters_state = "stale"
            emit_stage_component_end(
                "canonical_materialization",
                "shared_usage_clusters",
                component_started,
            )

            component_started = time.monotonic()
            live_publish_status = "not_attempted"
            live_publish_revision = None
            live_publish_warning = None
            live_publish_idempotency_key = None
            live_publish_job_id = None
            live_publish_service_instance_id = None
            live_publish_process_start_identity = None
            live_publish_expected_state_id = None
            live_publish_expected_revision = None

            writer = "mcp" if "mcp" in str(owner) else "desktop"
            origin = str(owner) if str(owner) in {"desktop_analysis", "mcp_analysis", "cli_analysis"} else "desktop_analysis"

            cache_dir = str(repo_cache_dir(path))
            file_state_manager = report_result.get("_file_state_manager")
            emit_stage_component_end(
                "canonical_materialization",
                "publish_preparation",
                component_started,
            )

            emit_stage_end(
                "canonical_materialization", canonical_materialization_started
            )
            persistence_started = time.monotonic()

            component_started = time.monotonic()
            current_metadata = read_metadata(cache_dir)
            target_revision = (
                current_metadata.revision
                if current_metadata
                else 0
            ) + 1
            emit_stage_component_end(
                "persistence",
                "metadata_and_revision",
                component_started,
            )

            component_started = time.monotonic()
            file_state_payload = (
                file_state_manager.build_payload(
                    datestamp or "",
                    target_revision,
                )
                if file_state_manager is not None
                else None
            )
            emit_stage_component_end(
                "persistence",
                "file_state_payload",
                component_started,
            )

            store_manifest_kwargs = {}

            if (
                cycle_source_publication_opt_in
                and cycle_source_preparation is not None
                and cycle_source_preparation.source_selection == "HARD_ONLY"
                and cycle_source_preparation.status
                == "PREPARED_UNPUBLISHED_NON_ATOMIC"
                and cycle_source_preparation.reason is None
                and cycle_source_preparation.manifest is not None
                and state.cycle_semantics is cycle_semantics
                and state.cycle_semantics_state == "fresh"
                and state.cycles_state == "fresh"
                and state.cycle_semantics.coverage_status
                == "FILESYSTEM_STABLE_NON_ATOMIC"
                and not state.cycle_semantics.source_issues
                and getattr(state, "resync_required", False) is False
                and state.dependency_graph is graph
                and set(state.modules) == set(index.modules)
            ):
                from contextor.core.cycle_semantics.contracts import (
                    fingerprint_hard_edges,
                )

                try:
                    canonical_graph_sha256 = fingerprint_hard_edges(
                        state.dependency_graph.hard_edges
                    )
                except (AttributeError, TypeError, ValueError):
                    canonical_graph_sha256 = None

                if canonical_graph_sha256 == (
                    cycle_source_preparation.manifest.graph_sha256
                ):
                    store_manifest_kwargs[
                        "prepared_cycle_manifest"
                    ] = cycle_source_preparation.manifest

            if (
                cycle_partial_source_publication_opt_in
                and cycle_source_preparation is not None
                and cycle_source_preparation.source_selection == "HARD_ONLY"
                and state.cycle_semantics is cycle_semantics
                and state.cycle_semantics_state == "fresh"
                and state.cycles_state == "fresh"
                and state.cycle_semantics.coverage_status
                == "FILESYSTEM_STABLE_NON_ATOMIC"
                and not state.cycle_semantics.source_issues
                and getattr(state, "resync_required", False) is False
                and state.dependency_graph is graph
                and set(state.modules) == set(index.modules)
            ):
                from contextor.core.cycle_semantics.partial_scc_claims import (
                    validate_partial_scc_claims,
                )

                partial_claims = validate_partial_scc_claims(
                    state.dependency_graph.hard_edges,
                    state.cycle_semantics,
                    cycle_source_preparation,
                )
                if partial_claims is not None:
                    store_manifest_kwargs[
                        "prepared_partial_scc_preparation"
                    ] = cycle_source_preparation

            if (
                cycle_optional_source_publication_opt_in
                and cycle_source_selection == "OPTIONAL_NAMED_CHILDREN"
                and cycle_source_preparation is not None
                and cycle_source_preparation.source_selection
                == "OPTIONAL_NAMED_CHILDREN"
                and cycle_source_preparation.status
                == "PREPARED_UNPUBLISHED_NON_ATOMIC"
                and cycle_source_preparation.reason is None
                and cycle_source_preparation.manifest is not None
                and state.cycle_semantics is cycle_semantics
                and state.cycle_semantics_state == "fresh"
                and state.cycles_state == "fresh"
                and state.cycle_semantics.coverage_status
                == "FILESYSTEM_STABLE_NON_ATOMIC"
                and not state.cycle_semantics.source_issues
                and getattr(state, "resync_required", False) is False
                and state.dependency_graph is graph
                and set(state.modules) == set(index.modules)
                and set(state.modules) == set(graph.hard_edges)
            ):
                from contextor.core.cycle_semantics.partial_scc_claims import (
                    PreparedOptionalPartialSCCClaims,
                    validate_optional_partial_scc_claims,
                )

                try:
                    indexed_imports = {
                        module_id: module.imports
                        for module_id, module in state.modules.items()
                    }

                    optional_claims = validate_optional_partial_scc_claims(
                        state.dependency_graph.hard_edges,
                        state.cycle_semantics,
                        cycle_source_preparation,
                        indexed_imports,
                        package_root=state.package_root or None,
                    )
                except (
                    AttributeError,
                    KeyError,
                    TypeError,
                    ValueError,
                    IndexError,
                    RecursionError,
                    OverflowError,
                ):
                    optional_claims = None

                if (
                    type(optional_claims)
                    is PreparedOptionalPartialSCCClaims
                    and optional_claims.declared_manifest_sha256
                    is not None
                    and optional_claims.declared_manifest_sha256
                    == cycle_source_preparation.manifest.source_manifest_sha256
                    and optional_claims.graph_sha256
                    == cycle_source_preparation.manifest.graph_sha256
                    and optional_claims.components
                    == cycle_source_preparation.component_preparations
                    and optional_claims.source_modules
                    == cycle_source_preparation.source_modules
                ):
                    store_manifest_kwargs[
                        "prepared_optional_scc_preparation"
                    ] = cycle_source_preparation

            indexed_fingerprints = index.source_fingerprints_by_module
            committed_files = (
                file_state_payload.get("files")
                if isinstance(file_state_payload, dict)
                else None
            )
            if not isinstance(committed_files, dict):
                raise RuntimeError(
                    "Full analysis FileState payload is unavailable"
                )

            for module_id, module in state.modules.items():
                expected_sha256 = indexed_fingerprints.get(module_id)
                file_record = committed_files.get(module.absolute_path)
                actual_sha256 = (
                    file_record.get("sha256")
                    if isinstance(file_record, dict)
                    else None
                )

                if not expected_sha256 or not actual_sha256:
                    raise RuntimeError(
                        "Missing trusted source SHA-256 for "
                        f"module {module_id}"
                    )

                if actual_sha256 != expected_sha256:
                    raise RuntimeError(
                        "Source changed during full analysis: "
                        f"{module_id}"
                    )

            progress.enter_non_cancellable_phase()
            component_started = time.monotonic()
            meta = save_engine_state(
                state,
                cache_dir,
                datestamp,
                writer=writer,
                repo_id=registry.repo_id,
                root_path=path,
                exact_revision=target_revision,
                file_state_payload=file_state_payload,
                **store_manifest_kwargs,
            )
            if (
                cycle_source_selection == "OPTIONAL_NAMED_CHILDREN"
                and cycle_source_preparation_preview
                and cycle_source_preparation is not None
                and meta is not None
                and analysis_result is not None
            ):
                from contextor.core.cycle_semantics.optional_generation_anchor import (
                    make_optional_prepared_generation_anchor,
                )

                optional_anchor = make_optional_prepared_generation_anchor(
                    cycle_source_preparation,
                    meta,
                )

                if optional_anchor is not None:
                    analysis_result.cycle_source_preparation_generation_anchor = (
                        optional_anchor
                    )
            emit_stage_component_end(
                "persistence",
                "snapshot_save",
                component_started,
                status=(
                    "success"
                    if meta is not None
                    else "failed"
                ),
            )

            emit_stage_end("persistence", persistence_started)

            live_publish_started = time.monotonic()
            connect_ms = 0.0
            publish_ms = 0.0
            status_handling_ms = 0.0
            if meta is not None:
                from contextor.core.live_state import connect

                client = None
                try:
                    component_started = time.monotonic()
                    try:
                        client = connect(path)
                    finally:
                        connect_ms = (time.monotonic() - component_started) * 1000.0
                    if client is not None:
                        component_started = time.monotonic()
                        try:
                            from contextor.core.live_state.publication_receipt import publish_committed_and_wait
                            published = publish_committed_and_wait(
                                client,
                                repo_id=registry.repo_id,
                                state_id=meta.state_id,
                                revision=meta.revision,
                                origin=origin,
                            )
                        finally:
                            publish_ms = (time.monotonic() - component_started) * 1000.0
                        component_started = time.monotonic()
                        live_publish_status = published["live_publish_status"]
                        live_publish_revision = published["live_publish_revision"]
                        live_publish_warning = published["live_publish_warning"]
                        live_publish_idempotency_key = published["live_publish_idempotency_key"]
                        live_publish_job_id = published["live_publish_job_id"]
                        live_publish_service_instance_id = published["live_publish_service_instance_id"]
                        live_publish_process_start_identity = published["live_publish_process_start_identity"]
                        live_publish_expected_state_id = published["live_publish_expected_state_id"]
                        live_publish_expected_revision = published["live_publish_expected_revision"]
                        status_handling_ms = (time.monotonic() - component_started) * 1000.0
                        if live_publish_status == "failed" and log:
                            log(f"Warning: Failed to publish canonical state to live daemon: {live_publish_warning}")
                    else:
                        component_started = time.monotonic()
                        live_publish_status = "not_attempted"
                        status_handling_ms = (time.monotonic() - component_started) * 1000.0
                except Exception as e:
                    component_started = time.monotonic()
                    live_publish_status = "pending_verification" if isinstance(e, TimeoutError) else "failed"
                    live_publish_revision = None
                    live_publish_warning = f"{type(e).__name__}: {e}"
                    status_handling_ms = (time.monotonic() - component_started) * 1000.0
                    if log:
                        log(f"Warning: Failed to publish canonical state to live daemon: {live_publish_warning}")

            emit_stage_component(
                "live_publish",
                "connect",
                connect_ms,
                status=live_publish_status,
            )
            emit_stage_component(
                "live_publish",
                "publish",
                publish_ms,
                status=live_publish_status,
            )
            emit_stage_component(
                "live_publish",
                "status_handling",
                status_handling_ms,
                status=live_publish_status,
            )
            emit_stage_end("live_publish", live_publish_started)

        else:
            emit_stage_component_end(
                "canonical_materialization",
                "setup_and_imports",
                canonical_setup_started,
            )
            for component in (
                "topology_analytics",
                "collision_canonicalization",
                "artifact_consumption",
                "module_usage_reuse",
                "canonical_validation",
                "lineage_materialization",
                "lineage_query_indexes",
                "state_construction",
                "dependency_matrix",
                "shared_usage_clusters",
                "publish_preparation",
            ):
                emit_stage_component(
                    "canonical_materialization",
                    component,
                    0.0,
                    status="skipped",
                )
            emit_stage_end(
                "canonical_materialization", canonical_materialization_started
            )
            skipped_stage_started = time.monotonic()
            emit_stage_component(
                "persistence",
                "metadata_and_revision",
                0.0,
                status="skipped",
            )
            emit_stage_component(
                "persistence",
                "file_state_payload",
                0.0,
                status="skipped",
            )
            emit_stage_component(
                "persistence",
                "snapshot_save",
                0.0,
                status="skipped",
            )
            emit_stage_end("persistence", skipped_stage_started)
            emit_stage_component(
                "live_publish",
                "connect",
                0.0,
                status="not_attempted",
            )
            emit_stage_component(
                "live_publish",
                "publish",
                0.0,
                status="not_attempted",
            )
            emit_stage_component(
                "live_publish",
                "status_handling",
                0.0,
                status="not_attempted",
            )
            emit_stage_end("live_publish", time.monotonic())

        finalize_started = time.monotonic()
        if analysis_result:
            analysis_result.live_publish_status = live_publish_status
            analysis_result.live_publish_revision = live_publish_revision
            analysis_result.live_publish_warning = live_publish_warning
            analysis_result.live_publish_idempotency_key = live_publish_idempotency_key
            analysis_result.live_publish_job_id = live_publish_job_id
            analysis_result.live_publish_service_instance_id = live_publish_service_instance_id
            analysis_result.live_publish_process_start_identity = live_publish_process_start_identity
            analysis_result.live_publish_expected_state_id = live_publish_expected_state_id
            analysis_result.live_publish_expected_revision = live_publish_expected_revision
            if hasattr(analysis_result, "summary_data") and isinstance(analysis_result.summary_data, dict):
                analysis_result.summary_data["live_publish_status"] = live_publish_status
                analysis_result.summary_data["live_publish_revision"] = live_publish_revision
                analysis_result.summary_data["live_publish_warning"] = live_publish_warning
                analysis_result.summary_data["live_publish_idempotency_key"] = live_publish_idempotency_key
                analysis_result.summary_data["live_publish_job_id"] = live_publish_job_id
                analysis_result.summary_data["live_publish_service_instance_id"] = live_publish_service_instance_id
                analysis_result.summary_data["live_publish_process_start_identity"] = live_publish_process_start_identity
                analysis_result.summary_data["live_publish_expected_state_id"] = live_publish_expected_state_id
                analysis_result.summary_data["live_publish_expected_revision"] = live_publish_expected_revision

        progress.begin("Finalizing analysis")
        progress.finish()
        emit_stage_end("finalize", finalize_started)

        total_ms = (time.monotonic() - facade_started) * 1000.0
        trace_event(
            "ANALYSIS",
            "FULL_ANALYSIS_FACADE_END",
            total_ms=total_ms,
            elapsed_ms=total_ms,
            result=f"total_ms={total_ms:.3f}",
        )
        return errors, analysis_result

    @staticmethod
    def analyze_layer(
        root_dir: str,
        layer_dir: str,
        log=None,
        progress_callback=None,
        additional_excludes: list[str] | None = None,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> str:
        from contextor.core.analysis.full_analysis_lease import (
            acquire_full_analysis,
            release_full_analysis,
        )

        root_resolved, _ = _resolve_repository_target(
            root_dir,
            layer_dir,
            target_kind="layer",
        )

        lease = acquire_full_analysis(
            root_resolved,
            owner="scoped_layer_analysis",
            writer_kind="scoped_analysis",
            timeout=10.0,
            is_cancelled=is_cancelled,
        )
        try:
            return ContextorFacade._analyze_layer_uncoordinated(
                root_dir,
                layer_dir,
                log=log,
                progress_callback=progress_callback,
                additional_excludes=additional_excludes,
            )
        finally:
            release_full_analysis(lease)

    @staticmethod
    def _analyze_layer_uncoordinated(
        root_dir: str,
        layer_dir: str,
        log=None,
        progress_callback=None,
        additional_excludes: list[str] | None = None,
    ) -> str:
        """Analyzes a specific layer. Returns output pattern."""
        progress = _StagedProgress(progress_callback, total_stages=10, log=log)
        progress.begin("Validating repository and layer scope")
        root_resolved, layer_resolved = _resolve_repository_target(
            root_dir, layer_dir, target_kind="layer"
        )
        repo_name = root_resolved.name
        layer_name = layer_resolved.name

        progress.begin("Initializing repository identity")
        registry = _initialize_repository_identity(root_resolved)
        reset_caches()

        if log:
            log(f"Processing layer '{layer_name}' in project '{repo_name}'...")
        excludes, extra_dirs = _analysis_filters(
            str(root_resolved), additional_excludes
        )
        from contextor.core.graph.resolver import build_trie, detect_package_root

        collision_facts = None
        authoritative_state = resolve_authoritative_repository_state(
            root_resolved, _lease_held=True
        )
        if authoritative_state is not None:
            progress.begin("Loading canonical LIVE context")
            state = authoritative_state.state
            modules = state.modules
            trie = state.trie or build_trie(modules.keys())
            package_root = (
                state.package_root
                or detect_package_root(modules, trie)
            )
            progress.begin("Reusing canonical dependency graph")
            graph = state.dependency_graph
            cache_hit = True
            skipped_files = []
            reference_index = None
            collision_facts = _assemble_layer_collision_facts(
                modules, state=state
            )
            if log:
                log(
                    "Reused canonical context "
                    f"from {authoritative_state.source}; skipped repository re-indexing."
                )
        else:
            index_progress = progress.begin("Indexing repository files")
            index = index_repository(
                str(root_resolved),
                excludes=excludes,
                extra_ignored_dirs=extra_dirs,
                progress_callback=index_progress,
            )
            modules = index.modules
            from contextor.core.reference.shared import (
                materialize_reexport_facts_by_module,
            )
            canonical_reexport_facts = materialize_reexport_facts_by_module(
                modules,
                index.reference_facts_by_module,
            )
            trie = build_trie(modules.keys())
            package_root = detect_package_root(modules, trie)
            progress.begin("Resolving dependency graph")
            graph_progress = progress.items
            graph, cache_hit = get_cached_graph(
                modules,
                lambda m: build_graph(
                    m,
                    trie=trie,
                    package_root=package_root,
                    progress_callback=graph_progress,
                    reexport_facts_by_module=canonical_reexport_facts,
                ),
                reexport_facts_by_module=canonical_reexport_facts,
            )
            skipped_files = getattr(index, "skipped", [])
            reference_index = assemble_reference_index_or_fallback(
                modules,
                str(root_resolved),
                index.reference_facts_by_module,
            )
            collision_facts = _assemble_layer_collision_facts(
                modules, indexed_facts=index.collision_facts_by_module
            )

        if log:
            log("Calculating metrics and collisions for the full project...")
        metrics_progress = progress.begin("Computing metrics, cycles and debt")
        metrics, cycles, all_collisions, debt = _compute_metrics_and_debt(
            modules,
            graph,
            progress_callback=metrics_progress,
            collision_facts=collision_facts,
        )

        runtime = {"cache_hit": cache_hit}

        if log:
            log("Preparing data structures for slicing...")
        progress.begin("Preparing report data structures")
        hotspots = detect_hotspots(graph.hard_edges)
        global_summary = generate_summary_report(
            metrics,
            cycles,
            debt,
            collisions=all_collisions,
            hotspots=hotspots,
        )
        global_structure = generate_structure_report(graph.hard_edges, graph.soft_edges)
        artifacts_progress = progress.begin("Preparing artifact usage")
        if authoritative_state is not None:
            checkpoint(artifacts_progress, "Projecting canonical artifacts", 0, 1)
            global_artifacts = canonical_artifact_report(
                authoritative_state.state.artifacts
            )
        else:
            global_artifacts = generate_artifact_usage_report(
                modules,
                str(root_resolved),
                runtime,
                progress_callback=artifacts_progress,
                symbol_facts_by_module=getattr(index, "symbol_facts_by_module", None),
                reference_index=reference_index,
            )
        
        from contextor.core.reporting_engine.dictionary import IndexDictionary
        
        progress.begin("Compacting and slicing layer reports")
        with registry.transaction():
            index_dict = IndexDictionary(registry)
            global_compact_artifacts = compact_artifact_report(global_artifacts, index_dict)

            if log:
                log(f"Slicing reports for layer: {layer_name}...")

            # Build report_header once — same header for global summary and layer reports.
            report_header = build_report_header(str(root_resolved), "global")
            
            layer_sliced_reports = slice_report_for_layer(
            layer_path=str(layer_resolved),
            root_path=str(root_resolved),
            global_metrics=metrics,
            global_structure=global_structure,
            global_summary=global_summary,
            global_artifacts=global_artifacts,
            global_compact_artifacts=global_compact_artifacts,
            global_hotspots=hotspots,
            global_cycles=cycles,
            global_collisions=all_collisions,
            global_skipped_files=skipped_files,
            report_header=report_header,
            index_dict=index_dict,
        )
            layer_sliced_reports["artifacts_compact"] = bind_compact_artifact_report(
                layer_sliced_reports["artifacts_compact"], registry, modules
            )

        if log:
            log(f"Saving 5 layer reports for '{layer_name}'...")
            
        from datetime import datetime
        datestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        from contextor.core.reporting_engine.layer_pipeline import (
            execute_layer_pipeline,
        )
        from contextor.core.reporting_engine.io_manager import write_layer_reports
        
        progress.begin("Writing layer report bundle")
        progress.enter_non_cancellable_phase()
        execute_layer_pipeline(
            repo_name,
            layer_name,
            layer_sliced_reports,
            log=log,
            datestamp=datestamp,
            progress_callback=progress.items,
        )
        run_id = new_report_run_id()

        write_layer_reports(
            repo_path=root_resolved,
            layer_path=layer_resolved,
            layer_name=layer_name,
            layer_reports=layer_sliced_reports,
            run_id=run_id,
            log=log,
        )

        pattern = str(current_report_dir(root_resolved, "layer", layer_resolved) / "*.json")

        progress.begin("Finalizing layer analysis")
        progress.finish()
        if log:
            log(f"Finished! Saved reports package: {pattern}")
        return pattern

    @staticmethod
    def analyze_single_file(
        file_path: str,
        repo_root: str,
        log=None,
        progress_callback=None,
        additional_excludes: list[str] | None = None,
        publication_result: dict[str, Any] | None = None,
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> str:
        if publication_result is not None:
            publication_result.update(
                status="not_attempted",
                revision=None,
                warning=None,
            )
        from contextor.core.analysis.full_analysis_lease import (
            acquire_full_analysis,
            release_full_analysis,
        )

        root_resolved, target = _resolve_repository_target(
            repo_root,
            file_path,
            target_kind="file",
        )
        if target.suffix.lower() != ".py":
            raise ValueError(
                f"Selected file is not a Python file: {target}"
            )

        lease = acquire_full_analysis(
            root_resolved,
            owner="scoped_single_file_analysis",
            writer_kind="scoped_analysis",
            timeout=10.0,
            is_cancelled=is_cancelled,
        )
        try:
            return ContextorFacade._analyze_single_file_uncoordinated(
                file_path,
                repo_root,
                log=log,
                progress_callback=progress_callback,
                additional_excludes=additional_excludes,
                publication_result=publication_result,
            )
        finally:
            release_full_analysis(lease)

    @staticmethod
    def _analyze_single_file_uncoordinated(
        file_path: str,
        repo_root: str,
        log=None,
        progress_callback=None,
        additional_excludes: list[str] | None = None,
        publication_result: dict[str, Any] | None = None,
    ) -> str:
        """Analyzes a single file within the context of a project. Returns report output path."""
        if publication_result is not None:
            publication_result.update(status="not_attempted", revision=None, warning=None)
        progress = _StagedProgress(progress_callback, total_stages=11, log=log)
        progress.begin("Validating repository and file scope")
        root_resolved, file = _resolve_repository_target(
            repo_root, file_path, target_kind="file"
        )
        if file.suffix.lower() != ".py":
            raise ValueError(f"Selected file is not a Python file: {file}")
        progress.begin("Initializing repository identity")
        registry = _initialize_repository_identity(root_resolved)
        repo_root = str(registry.repo_path.resolve())
        reset_caches()
        if log:
            log(f"Single file analysis: {file.name}")

        if log:
            log("Preparing project context...")
        excludes, extra_dirs = _analysis_filters(repo_root, additional_excludes)
        hydrated = None
        analysis_state = None
        state_only = False

        resolved = resolve_authoritative_repository_state(
            repo_root, _lease_held=True
        )

        if resolved is not None:
            state = resolved.state

            try:
                rel_path = file.resolve().relative_to(Path(repo_root).resolve())
                module_path = ".".join(rel_path.with_suffix("").parts)
            except ValueError:
                module_path = ""

            state_only_candidate = (
                not getattr(state, "resync_required", False)
                and getattr(state, "artifact_consumption_state", None) == "fresh"
                and getattr(state, "cycles_state", None) == "fresh"
                and getattr(state, "collisions_state", None) == "fresh"
                and isinstance(getattr(state, "module_usages", None), dict)
                and getattr(state, "artifacts", None) is not None
                and bool(module_path)
                and module_path in state.modules
            )

            if state_only_candidate:
                from contextor.core.analysis.state_manager import FileStateManager

                state_manager = FileStateManager(str(resolved.cache_dir))

                if not state_manager.has_changed(str(file)):
                    progress.begin("Loading canonical LIVE context")
                    verify_progress = progress.begin(
                        "Verifying selected file in canonical context"
                    )
                    checkpoint(
                        verify_progress,
                        f"Verifying {file.name}",
                        0,
                        1,
                    )

                    modules = state.modules
                    graph = state.dependency_graph
                    analysis_state = state
                    cache_hit = True
                    state_only = True

                    if log:
                        log(
                            "Reused unchanged canonical context "
                            f"from {resolved.source}; skipped incremental-engine materialization."
                        )

        if not state_only:
            hydrated = hydrate_repository_engine(repo_root, _lease_held=True)

        if state_only:
            pass
        elif hydrated is not None:
            progress.begin("Loading canonical LIVE context")
            update_progress = progress.begin(
                "Refreshing selected file in LIVE context"
            )
            checkpoint(update_progress, f"Refreshing {file.name}", 0, 1)
            progress.enter_non_cancellable_phase()
            update_result = hydrated.engine.update_file(str(file))
            if update_result.status in {"SYNTAX_ERROR", "ERROR"}:
                location = ""
                if getattr(update_result, "line_number", None):
                    location = f" at line {update_result.line_number}"
                raise ValueError(
                    f"Cannot analyze {file.name}{location}: {update_result.error}"
                )
            analysis_state = hydrated.engine.state
            modules = analysis_state.modules
            graph = analysis_state.dependency_graph
            cache_hit = True
            if update_result.status == "UPDATED" and hydrated.client is not None:
                try:
                    published = hydrated.client.publish(
                        analysis_state,
                        origin="scoped_analysis",
                        timeout=5.0,
                        acknowledge_installed=True,
                    )
                    if isinstance(published, dict) and published.get("status") == "ok":
                        if published.get("resync_required") is True:
                            status = "recovery_required"
                            warning = published.get("warning") or "LIVE recovery verification required."
                        else:
                            status = "success"
                            warning = (
                                "LIVE generation was already installed; "
                                "event origin is not verified."
                                if published.get("already_installed") is True
                                else None
                            )
                        revision = int(published["revision"]) if published.get("revision") is not None else None
                    else:
                        status = "failed"
                        revision = None
                        warning = (
                            published.get("error") if isinstance(published, dict) else None
                        ) or "Canonical LIVE service rejected publication."
                    if publication_result is not None:
                        publication_result.update(status=status, revision=revision, warning=warning)
                    if status in {"failed", "recovery_required"} and log:
                        log(f"[WARNING] Single-file LIVE publication: {warning}")
                except (TimeoutError, OSError, EOFError, ConnectionError, RuntimeError) as exc:
                    if publication_result is not None:
                        publication_result.update(status="failed", revision=None, warning=f"{type(exc).__name__}: {exc}")
                    if log:
                        log("[WARNING] Updated single-file state could not be published to LIVE.")
            if log:
                log(
                    "Reused canonical context "
                    f"from {hydrated.source}; skipped repository re-indexing."
                )
        else:
            index_progress = progress.begin("Indexing repository files")
            modules = build_index(
                repo_root,
                excludes=excludes,
                extra_ignored_dirs=extra_dirs,
                progress_callback=index_progress,
            )
            from contextor.core.reference.shared import (
                materialize_reexport_facts_by_module,
            )
            canonical_reexport_facts = materialize_reexport_facts_by_module(modules)
            graph_progress = progress.begin("Resolving dependency graph")
            graph, cache_hit = get_cached_graph(
                modules,
                lambda m: build_graph(
                    m,
                    progress_callback=graph_progress,
                    reexport_facts_by_module=canonical_reexport_facts,
                ),
                reexport_facts_by_module=canonical_reexport_facts,
            )

        if log:
            log("Generating global report (hotspots)...")
        progress.begin("Generating global context")
        global_report = generate_report(graph, modules=modules, runtime={"cache_hit": cache_hit})

        if log:
            log("Fetching deep context for file...")
        progress.begin("Collecting deep file context")
        ctx = collect_all_contexts(
            file_path,
            modules,
            graph,
            global_report=global_report,
            root_path=repo_root,
            progress_callback=progress.items,
            engine_state=analysis_state,
        )

        if log:
            log("Creating report for file...")

        from datetime import datetime
        datestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        from contextor.core.reporting_engine.dictionary import IndexDictionary

        progress.begin("Building and compacting file report")
        with registry.transaction():
            index_dict = IndexDictionary(registry)
            report = generate_single_file_report(ctx, len(modules), index_dict=index_dict)

        # Named after the module path, not the bare stem: two files called
        # 'engine.py' in different packages used to overwrite each other.
        try:
            relative = file.resolve().relative_to(Path(repo_root).resolve())
            slug = ".".join(relative.with_suffix("").parts)
        except ValueError:
            slug = file.stem

        output = str(output_dir() / f"single_{slug}.json")
        from contextor.core.reporting_engine.dictionary import compact_recursively
        progress.begin("Writing JSON report snapshots")
        compact_report = compact_recursively(
            report,
            index_dict,
            set(modules.keys()),
            progress_callback=progress.items,
        )
        compact_report["module_name"] = report["module_name"]
        progress.enter_non_cancellable_phase()
        save_single_file_report(compact_report, output)
        snapshot_dir = output_dir() / f"{Path(repo_root).resolve().name}_{datestamp}"
        snapshot_json = snapshot_dir / f"single_{slug}.json"
        save_single_file_report(compact_report, str(snapshot_json))



        # Graph analytics for the single analyzed module
        progress.begin("Generating graph analytics")
        from contextor.core.reporting_engine.graph_analytics import generate_graph_analytics_report
        from contextor.core.reporting_layer.artifact_usage_report import generate_artifact_usage_report as _gen_art
        try:
            if analysis_state is not None:
                sf_artifact_data = canonical_artifact_report(
                    analysis_state.artifacts
                )
            else:
                sf_artifact_data = _gen_art(
                    modules,
                    repo_root,
                    runtime={"cache_hit": cache_hit},
                    progress_callback=progress.items,
                )
            target_module_id = None
            # Find module_id matching the analyzed file
            file_resolved = file.resolve()
            for mid, mod in modules.items():
                mod_path = Path(getattr(mod, "absolute_path", None) or getattr(mod, "path", ""))
                if mod_path.resolve() == file_resolved:
                    target_module_id = mid
                    break

            scope_mods = {target_module_id} if target_module_id else None
            # Include direct neighbors for useful matrix
            if scope_mods and target_module_id:
                from contextor.core.graph.graph import build_graph as _bg
                hard_e = graph.hard_edges
                neighbors = set(hard_e.get(target_module_id, []))
                for src, tgts in hard_e.items():
                    if target_module_id in tgts:
                        neighbors.add(src)
                scope_mods = {target_module_id} | neighbors

            ga_data = generate_graph_analytics_report(
                artifact_data=sf_artifact_data,
                hard_edges=graph.hard_edges,
                soft_edges=graph.soft_edges,
                modules=modules,
                index_dict=index_dict,
                scope="single_file",
                scope_modules=scope_mods,
                progress_callback=progress.items,
            )
            ga_output = str(output_dir() / f"single_{slug}_graph_analytics.json")
            import json as _json
            with open(ga_output, "w", encoding="utf-8") as f_ga:
                _json.dump(ga_data, f_ga, indent=2, ensure_ascii=False)
            snapshot_dir.mkdir(parents=True, exist_ok=True)
            with open(
                snapshot_dir / f"single_{slug}_graph_analytics.json",
                "w",
                encoding="utf-8",
            ) as f_ga:
                _json.dump(ga_data, f_ga, indent=2, ensure_ascii=False)
        except Exception as _ga_err:
            if log:
                log(f"[WARNING] graph_analytics skipped for single file: {_ga_err}")

        progress.begin("Writing Markdown context")
        md_output = str(output_dir() / f"single_{slug}_llm_context.md")
        generate_llm_markdown(report, md_output)
        generate_llm_markdown(
            report,
            str(snapshot_dir / f"single_{slug}_llm_context.md"),
        )

        progress.begin("Finalizing single-file analysis")
        progress.finish()
        if log:
            log("Single file report and MD bundle saved successfully.")
        return output
