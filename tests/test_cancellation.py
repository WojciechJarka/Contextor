"""
Cancellation must never look like a completed run.

Every checkpoint used to be written by hand, and several were spelled
`return errors` / `return []`, so aborting an analysis produced a
truncated but perfectly well-formed result. The GUI then reported a
cancelled validation as "no issues found".
"""

import pytest

from contextor.core.errors import AnalysisCancelled, checkpoint
from contextor.core.graph.cycles import detect_cycles
from contextor.core.graph.graph import build_graph
from contextor.core.symbol_engine.indexer import build_index
from contextor.core.validator import validate


def _cancel_after(n):
    """
    Progress callback that allows n calls, then requests cancellation.
    """

    state = {"calls": 0}

    def callback(*_args):
        state["calls"] += 1
        return state["calls"] <= n

    return callback


def test_checkpoint_raises_when_cancelled():
    with pytest.raises(AnalysisCancelled):
        checkpoint(lambda *_: False, "working")


def test_staged_progress_rejects_cancellation_before_commit():
    from contextor.core.api.facade import _StagedProgress

    progress = _StagedProgress(lambda *_: False, total_stages=2)

    with pytest.raises(AnalysisCancelled):
        progress.enter_non_cancellable_phase()


def test_staged_progress_preserves_progress_after_commit():
    from contextor.core.api.facade import _StagedProgress

    cancelled = False
    calls = []

    def callback(*args):
        calls.append(args)
        return not cancelled

    progress = _StagedProgress(callback, total_stages=2)
    progress.begin("Preparing")

    progress.enter_non_cancellable_phase()

    cancelled = True
    previous_count = len(calls)

    items = progress.begin("Finalizing")
    assert items(1, 2, "item") is True
    progress.finish()

    assert len(calls) == previous_count + 3
    assert calls[-1][0] == calls[-1][1]


def test_staged_progress_does_not_swallow_callback_failure():
    from contextor.core.api.facade import _StagedProgress

    def callback(*args):
        raise RuntimeError("callback failed")

    progress = _StagedProgress(callback, total_stages=2)

    with pytest.raises(RuntimeError, match="callback failed"):
        progress.enter_non_cancellable_phase()


def test_staged_progress_commit_boundary_is_idempotent():
    from contextor.core.api.facade import _StagedProgress

    cancelled = False
    calls = []

    def callback(*args):
        calls.append(args)
        return not cancelled

    progress = _StagedProgress(callback, total_stages=2)
    progress.begin("Preparing")
    progress.enter_non_cancellable_phase()

    cancelled = True
    previous_count = len(calls)

    progress.enter_non_cancellable_phase()

    assert len(calls) == previous_count

    items = progress.begin("Finalizing")
    checkpoint(items, "Writing result", 0, 1)
    progress.finish()

    assert len(calls) == previous_count + 3
    assert calls[-1][0] == calls[-1][1]


@pytest.mark.parametrize("cancel_before_commit", [True, False])
def test_full_analysis__cancellation_respects_commit_boundary(
    sample_repo, isolated_dirs, monkeypatch, cancel_before_commit
):
    from contextor.core.analysis import state_manager
    from contextor.core.analysis.full_analysis_coordinator import (
        run_full_analysis_exclusive,
    )
    from contextor.core.api.facade import _StagedProgress
    from contextor.core.live_state.publication_receipt import (
        committed_publication_key,
    )
    from contextor.core.live_state.store import (
        locked_committed_snapshot,
        read_metadata,
    )
    from contextor.core.paths import repo_cache_dir

    root = sample_repo

    _, initial_result = run_full_analysis_exclusive(str(root))
    assert initial_result is not None

    cache = repo_cache_dir(root)
    metadata_before = read_metadata(cache)
    assert metadata_before is not None

    source = root / "core" / "alpha.py"
    source.write_text(
        source.read_text(encoding="utf-8")
        + "\n\ncancellation_test_value = 42\n",
        encoding="utf-8",
    )

    cancelled = False
    boundary_calls = []
    saved_generations = []
    cancelled_callback_calls = []

    original_boundary = _StagedProgress.enter_non_cancellable_phase
    original_save = state_manager.save_engine_state

    def observed_boundary(self):
        nonlocal cancelled
        boundary_calls.append(True)
        if cancel_before_commit:
            cancelled = True
        return original_boundary(self)

    def observed_save(*args, **kwargs):
        nonlocal cancelled
        metadata = original_save(*args, **kwargs)
        assert metadata is not None
        saved_generations.append(metadata)
        if not cancel_before_commit:
            cancelled = True
        return metadata

    def progress_callback(*args):
        if cancelled:
            cancelled_callback_calls.append(args)
            return False
        return True

    monkeypatch.setattr(
        _StagedProgress,
        "enter_non_cancellable_phase",
        observed_boundary,
    )
    monkeypatch.setattr(state_manager, "save_engine_state", observed_save)

    if cancel_before_commit:
        with pytest.raises(AnalysisCancelled):
            run_full_analysis_exclusive(
                str(root), progress_callback=progress_callback
            )

        assert boundary_calls == [True]
        assert saved_generations == []
        assert cancelled_callback_calls
        assert read_metadata(cache) == metadata_before

        expected_metadata = metadata_before
    else:
        _, result = run_full_analysis_exclusive(
            str(root), progress_callback=progress_callback
        )

        assert result is not None
        assert boundary_calls == [True]
        assert len(saved_generations) == 1
        assert cancelled_callback_calls

        expected_metadata = saved_generations[0]
        assert expected_metadata.revision > metadata_before.revision
        assert expected_metadata.repo_id == metadata_before.repo_id
        assert committed_publication_key(
            expected_metadata.repo_id,
            expected_metadata.state_id,
            expected_metadata.revision,
        ) != committed_publication_key(
            metadata_before.repo_id,
            metadata_before.state_id,
            metadata_before.revision,
        )
        assert read_metadata(cache) == expected_metadata

    with locked_committed_snapshot(
        cache,
        expected_repo_id=expected_metadata.repo_id,
        expected_root_path=str(root.resolve()),
    ) as (state, metadata):
        assert metadata.revision == expected_metadata.revision
        assert metadata.state_id == expected_metadata.state_id


@pytest.mark.parametrize("cancel_before_commit", [True, False])
def test_layer_analysis__cancellation_respects_commit_boundary(
    sample_repo, isolated_dirs, monkeypatch, cancel_before_commit
):
    from pathlib import Path
    from contextor.core.api.facade import ContextorFacade, _StagedProgress
    from contextor.core.reporting_engine import io_manager

    root = sample_repo
    ContextorFacade.analyze_project(str(root))

    cancelled = False
    writes = []
    cancelled_callbacks = []

    original_boundary = _StagedProgress.enter_non_cancellable_phase
    original_write = io_manager.write_layer_reports

    def observed_boundary(self):
        nonlocal cancelled
        if cancel_before_commit:
            cancelled = True
        return original_boundary(self)

    def observed_write(*args, **kwargs):
        nonlocal cancelled
        result = original_write(*args, **kwargs)
        writes.append(True)
        if not cancel_before_commit:
            cancelled = True
        return result

    def progress_callback(*args):
        if cancelled:
            cancelled_callbacks.append(args)
            return False
        return True

    monkeypatch.setattr(
        _StagedProgress, "enter_non_cancellable_phase", observed_boundary
    )
    monkeypatch.setattr(io_manager, "write_layer_reports", observed_write)

    if cancel_before_commit:
        with pytest.raises(AnalysisCancelled):
            ContextorFacade.analyze_layer(
                str(root),
                str(root / "core"),
                progress_callback=progress_callback,
            )
        assert writes == []
    else:
        pattern = ContextorFacade.analyze_layer(
            str(root),
            str(root / "core"),
            progress_callback=progress_callback,
        )
        assert writes == [True]

        report_pattern = Path(pattern)
        reports = list(report_pattern.parent.glob(report_pattern.name))
        assert reports
        assert all(report.is_file() for report in reports)

    assert cancelled_callbacks


@pytest.mark.parametrize("operation", ["layer", "single_file"])
def test_scoped_analysis__lease_cancellation_prevents_execution(
    sample_repo, isolated_dirs, monkeypatch, operation
):
    from contextor.core.api.facade import ContextorFacade
    from contextor.core.analysis.full_analysis_lease import (
        acquire_full_analysis,
        release_full_analysis,
    )

    cancellation_checks = []

    def is_cancelled():
        cancellation_checks.append(True)
        return True

    def unexpected_execution(*args, **kwargs):
        pytest.fail("Scoped analysis entered execution after cancellation.")

    monkeypatch.setattr(
        ContextorFacade,
        "_analyze_layer_uncoordinated",
        staticmethod(unexpected_execution),
    )
    monkeypatch.setattr(
        ContextorFacade,
        "_analyze_single_file_uncoordinated",
        staticmethod(unexpected_execution),
    )

    with pytest.raises(AnalysisCancelled):
        if operation == "layer":
            ContextorFacade.analyze_layer(
                str(sample_repo),
                str(sample_repo / "core"),
                is_cancelled=is_cancelled,
            )
        else:
            ContextorFacade.analyze_single_file(
                str(sample_repo / "core" / "alpha.py"),
                str(sample_repo),
                is_cancelled=is_cancelled,
            )

    assert cancellation_checks

    lease = acquire_full_analysis(
        sample_repo,
        owner="test_after_cancellation",
        writer_kind="scoped_analysis",
        timeout=0.0,
    )
    try:
        assert lease is not None
    finally:
        release_full_analysis(lease)


def test_checkpoint_is_a_noop_without_a_callback():
    checkpoint(None, "working")


def test_checkpoint_passes_progress_through():
    seen = []

    checkpoint(lambda *args: seen.append(args) or True, "working", 3, 7)

    assert seen == [(3, 7, "working")]


@pytest.mark.parametrize("allowed", [0, 1, 2, 3])
def test_validate_raises_instead_of_returning_partial_errors(sample_repo, isolated_dirs, allowed):
    modules = build_index(str(sample_repo))
    graph = build_graph(modules)

    with pytest.raises(AnalysisCancelled):
        validate(modules, graph, progress_callback=_cancel_after(allowed))


def test_validate_reports_collisions_when_not_cancelled(sample_repo, isolated_dirs):
    modules = build_index(str(sample_repo))
    graph = build_graph(modules)

    errors = validate(modules, graph, progress_callback=lambda *_: True)

    assert errors, "the sample repository contains real collisions"


def test_cycle_detection_raises_instead_of_returning_no_cycles(sample_repo, isolated_dirs):
    graph = build_graph(build_index(str(sample_repo)))

    with pytest.raises(AnalysisCancelled):
        detect_cycles(graph.hard_edges, progress_callback=lambda *_: False)
