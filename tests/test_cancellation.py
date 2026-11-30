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
