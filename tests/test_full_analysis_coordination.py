"""
tests/test_full_analysis_coordination.py

Complete test suite certifying the single-writer full-analysis coordinator:
- Lease held during publication (Requirement 5)
- OS file-lock cross-process exclusion and process-death auto-recovery (Requirement 11)
- MCP single publication root cause regression (Requirement 12)
- Serialized Desktop + MCP full analysis execution (Requirement 13)
- Non-reentrant in-process lock exclusion and timeout / cancellation guarantees
"""

from __future__ import annotations

import json
import ast
import inspect
import multiprocessing
import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from contextor.core.analysis.full_analysis_coordinator import (
    FullAnalysisBusyError,
    FullAnalysisLease,
    _lease_metadata_path,
    _prepare_lock_fd,
    _resolve_lock_path,
    _try_lock_fd,
    _unlock_fd,
    acquire_full_analysis,
    release_full_analysis,
    run_full_analysis_exclusive,
)
from contextor.core.errors import AnalysisCancelled
from contextor.core.runtime_trace import capture_trace_events, trace_operation
from contextor.core.live_state.ipc import CanonicalLiveServer, LiveStateClient
from contextor.mcp import analysis_jobs
from contextor.mcp import runtime as mcp_runtime
from tests.registry_process_isolation import isolated_registry_process


def test_desktop_history_success_visible_via_mcp(tmp_path):
    from types import SimpleNamespace
    from contextor.core.analysis.full_analysis_history import (
        run_desktop_full_with_history,
    )
    from contextor.mcp.tools.get_analysis_status import (
        get_analysis_status,
    )

    def analysis(_path, **_kwargs):
        return [], SimpleNamespace(
            summary_data={"skipped_files": []},
            live_publish_status="success",
            live_publish_revision=123,
        )

    outcome = run_desktop_full_with_history(
        tmp_path,
        runner=run_full_analysis_exclusive,
        analysis_fn=analysis,
    )
    assert outcome[1].live_publish_revision == 123

    status = json.loads(get_analysis_status(str(tmp_path)))
    assert status["source"] == "desktop"
    assert status["status"] == "completed"
    assert status["operation"] == "project"
    assert status["live_publish_status"] == "success"
    assert status["live_publish_revision"] == 123

    exact = json.loads(get_analysis_status(
        str(tmp_path), job_id=status["job_id"]
    ))
    assert exact["job_id"] == status["job_id"]


def test_desktop_history_release_failure_not_completed(
    tmp_path, monkeypatch,
):
    from contextor.core.analysis import (
        full_analysis_coordinator as coordinator,
    )
    from contextor.core.analysis.full_analysis_history import (
        run_desktop_full_with_history,
    )
    from contextor.mcp.tools.get_analysis_status import (
        get_analysis_status,
    )

    original_release = coordinator.release_full_analysis

    def failing_release(lease):
        original_release(lease)
        raise OSError("controlled unlock failure")

    monkeypatch.setattr(
        coordinator, "release_full_analysis",
        failing_release,
    )

    def analysis(_path, **_kwargs):
        return [], SimpleNamespace(
            live_publish_status="success",
            live_publish_revision=123,
        )

    with pytest.raises(
        OSError, match="controlled unlock failure",
    ):
        run_desktop_full_with_history(
            tmp_path,
            runner=run_full_analysis_exclusive,
            analysis_fn=analysis,
        )

    status = json.loads(get_analysis_status(str(tmp_path)))
    assert status["source"] == "desktop"
    assert status["status"] == "failed"
    assert "controlled unlock failure" in status["error"]
    assert status["live_publish_status"] is None
    assert status["live_publish_revision"] is None


def test_desktop_history_write_failure_preserves_result(
    tmp_path, monkeypatch,
):
    from contextor.core.analysis import full_analysis_history

    def failing_write(*_args, **_kwargs):
        raise OSError("history unavailable")

    monkeypatch.setattr(
        full_analysis_history,
        "_write_desktop_full_record",
        failing_write,
    )

    def runner(_path, *, owner):
        assert owner == "desktop_analysis"
        return "analysis-result"

    assert full_analysis_history.run_desktop_full_with_history(
        tmp_path,
        runner=runner,
    ) == "analysis-result"


def test_desktop_history_does_not_mask_original_error(
    tmp_path, monkeypatch,
):
    from contextor.core.analysis import full_analysis_history

    def failing_write(*_args, **_kwargs):
        raise OSError("history unavailable")

    monkeypatch.setattr(
        full_analysis_history,
        "_write_desktop_full_record",
        failing_write,
    )

    def runner(_path, *, owner):
        raise ValueError("original analysis error")

    with pytest.raises(
        ValueError, match="original analysis error",
    ):
        full_analysis_history.run_desktop_full_with_history(
            tmp_path,
            runner=runner,
        )


def test_acyclic_lease_import_contract():
    from contextor.core.api import facade
    from contextor.core.analysis import full_analysis_lease as lease
    from contextor.core.analysis import full_analysis_coordinator as coordinator

    def imported_modules(module):
        tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
        return {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        }

    assert "contextor.core.analysis.full_analysis_coordinator" not in imported_modules(facade)
    assert "contextor.core.api.facade" not in imported_modules(lease)
    assert "contextor.core.analysis.full_analysis_coordinator" not in imported_modules(lease)
    assert "contextor.core.analysis.full_analysis_lease" in imported_modules(coordinator)
    assert str(inspect.signature(facade.ContextorFacade.analyze_layer)) == (
        "(root_dir: str, layer_dir: str, log=None, progress_callback=None, "
        "additional_excludes: list[str] | None = None, *, "
        "is_cancelled: collections.abc.Callable[[], bool] | None = None) -> str"
    )
    assert str(inspect.signature(facade.ContextorFacade.analyze_single_file)).replace(
        "typing.Any", "Any"
    ) == (
        "(file_path: str, repo_root: str, log=None, progress_callback=None, "
        "additional_excludes: list[str] | None = None, "
        "publication_result: dict[str, Any] | None = None, *, "
        "is_cancelled: collections.abc.Callable[[], bool] | None = None) -> str"
    )


def test_extracted_lease_api_and_process_locks_have_one_owner():
    from contextor.core.analysis import full_analysis_lease as lease_a
    from contextor.core.analysis import full_analysis_lease as lease_b
    from contextor.core.analysis import full_analysis_coordinator as coordinator

    assert lease_a is lease_b
    assert coordinator.acquire_full_analysis is lease_a.acquire_full_analysis
    assert coordinator.release_full_analysis is lease_a.release_full_analysis
    assert coordinator.FullAnalysisLease is lease_a.FullAnalysisLease
    assert coordinator.FullAnalysisBusyError is lease_a.FullAnalysisBusyError
    assert coordinator._PROCESS_LOCKS is lease_a._PROCESS_LOCKS
    assert coordinator._ADMISSION_LOCKS is lease_a._ADMISSION_LOCKS
    assert coordinator.acquire_full_analysis.__globals__["_PROCESS_LOCKS"] is lease_a._PROCESS_LOCKS
    assert coordinator.acquire_full_analysis.__globals__["_ADMISSION_LOCKS"] is lease_a._ADMISSION_LOCKS


@pytest.mark.parametrize("first", ["coordinator", "lease"])
def test_coordinator_and_extracted_lease_exclude_each_other(tmp_path, first):
    from contextor.core.analysis import full_analysis_lease as lease
    from contextor.core.analysis import full_analysis_coordinator as coordinator

    repo = tmp_path / "repo"
    repo.mkdir()
    first_owner = coordinator if first == "coordinator" else lease
    second_owner = lease if first == "coordinator" else coordinator
    held = first_owner.acquire_full_analysis(repo, timeout=1.0)
    try:
        with pytest.raises(FullAnalysisBusyError):
            second_owner.acquire_full_analysis(repo, timeout=0.1, poll_interval=0.01)
    finally:
        first_owner.release_full_analysis(held)


def _worker_try_writer_kind(repo_path, writer_kind, result_queue):
    try:
        lease = acquire_full_analysis(
            repo_path,
            writer_kind=writer_kind,
            timeout=0.3,
            poll_interval=0.05,
        )
        release_full_analysis(lease)
        result_queue.put("acquired")
    except FullAnalysisBusyError:
        result_queue.put("busy")


@pytest.mark.parametrize("method,target_kind", [("analyze_layer", "layer"), ("analyze_single_file", "file")])
def test_scoped_facade_holds_writer_lease_before_identity_write(
    tmp_path, isolated_dirs, monkeypatch, method, target_kind
):
    from contextor.core.api import facade
    from contextor.core.analysis import full_analysis_lease as coordinator

    repo = tmp_path / "repo"
    repo.mkdir()
    target = repo / ("layer" if target_kind == "layer" else "module.py")
    if target_kind == "layer":
        target.mkdir()
    else:
        target.write_text("VALUE = 1\n", encoding="utf-8")
    events = []
    real_acquire = coordinator.acquire_full_analysis
    real_release = coordinator.release_full_analysis

    def acquire(*args, **kwargs):
        lease = real_acquire(*args, **kwargs)
        events.append(("acquire", kwargs["writer_kind"], kwargs["owner"]))
        return lease

    def release(lease):
        events.append(("release", lease.owner))
        return real_release(lease)

    def fail_identity(_root):
        events.append(("identity",))
        raise RuntimeError("identity stop")

    monkeypatch.setattr(coordinator, "acquire_full_analysis", acquire)
    monkeypatch.setattr(coordinator, "release_full_analysis", release)
    monkeypatch.setattr(facade, "_initialize_repository_identity", fail_identity)
    with pytest.raises(RuntimeError, match="identity stop"):
        if target_kind == "layer":
            facade.ContextorFacade.analyze_layer(str(repo), str(target))
        else:
            facade.ContextorFacade.analyze_single_file(str(target), str(repo))
    assert events == [
        ("acquire", "scoped_analysis", "scoped_layer_analysis" if target_kind == "layer" else "scoped_single_file_analysis"),
        ("identity",),
        ("release", "scoped_layer_analysis" if target_kind == "layer" else "scoped_single_file_analysis"),
    ]


@pytest.mark.parametrize("method,target_kind", [("analyze_layer", "layer"), ("analyze_single_file", "file")])
def test_scoped_facade_blocks_behind_existing_writer_before_body(
    tmp_path, isolated_dirs, monkeypatch, method, target_kind
):
    from contextor.core.api import facade

    repo = tmp_path / "repo"
    repo.mkdir()
    target = repo / ("layer" if target_kind == "layer" else "module.py")
    if target_kind == "layer":
        target.mkdir()
    else:
        target.write_text("VALUE = 1\n", encoding="utf-8")
    entered = threading.Event()
    completed = threading.Event()
    errors = []

    def body(*_args, **_kwargs):
        entered.set()
        return "done"

    monkeypatch.setattr(
        facade.ContextorFacade,
        f"_analyze_{'layer' if target_kind == 'layer' else 'single_file'}_uncoordinated",
        staticmethod(body),
        raising=False,
    )
    held = acquire_full_analysis(repo, owner="prior_writer")

    def invoke():
        try:
            if target_kind == "layer":
                assert facade.ContextorFacade.analyze_layer(str(repo), str(target)) == "done"
            else:
                assert facade.ContextorFacade.analyze_single_file(str(target), str(repo)) == "done"
        except Exception as exc:
            errors.append(exc)
        finally:
            completed.set()

    worker = threading.Thread(target=invoke)
    worker.start()
    try:
        assert not entered.wait(0.3)
    finally:
        release_full_analysis(held)
        worker.join(timeout=5)
    assert completed.is_set()
    assert not errors
    assert entered.is_set()


def test_scoped_writer_kind_is_accepted(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    lease = acquire_full_analysis(repo, writer_kind="scoped_analysis", timeout=1.0)
    release_full_analysis(lease)


@pytest.mark.parametrize("writer_kind", ["full_analysis", "local_incremental"])
def test_scoped_facade_excludes_cross_process_canonical_writer(
    tmp_path, isolated_dirs, monkeypatch, writer_kind
):
    from contextor.core.api import facade

    repo = tmp_path / "repo"
    repo.mkdir()
    layer = repo / "layer"
    layer.mkdir()
    context = multiprocessing.get_context("spawn")

    def body(*_args, **_kwargs):
        results = context.Queue()
        process = isolated_registry_process(
            context,
            target=_worker_try_writer_kind,
            args=(str(repo), writer_kind, results),
        )
        process.start()
        try:
            process.join(timeout=5)
            assert process.exitcode == 0
            assert results.get(timeout=2) == "busy"
        finally:
            if process.is_alive():
                process.terminate()
                process.join(timeout=3)
        return "done"

    monkeypatch.setattr(
        facade.ContextorFacade,
        "_analyze_layer_uncoordinated",
        staticmethod(body),
    )
    assert facade.ContextorFacade.analyze_layer(str(repo), str(layer)) == "done"


@pytest.mark.parametrize("method,target_kind", [("analyze_layer", "layer"), ("analyze_single_file", "file")])
def test_scoped_facade_invalid_target_does_not_acquire_lease(
    tmp_path, monkeypatch, method, target_kind
):
    from contextor.core.api import facade
    from contextor.core.analysis import full_analysis_lease as coordinator

    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside if target_kind == "layer" else outside / "module.py"
    if target_kind == "file":
        target.write_text("VALUE = 1\n", encoding="utf-8")
    monkeypatch.setattr(
        coordinator,
        "acquire_full_analysis",
        lambda *_a, **_k: pytest.fail("invalid target acquired writer lease"),
    )
    with pytest.raises(ValueError, match="outside the repository root"):
        if target_kind == "layer":
            facade.ContextorFacade.analyze_layer(str(repo), str(target))
        else:
            facade.ContextorFacade.analyze_single_file(str(target), str(repo))


def test_scoped_facade_non_python_target_does_not_acquire_lease(tmp_path, monkeypatch):
    from contextor.core.api import facade
    from contextor.core.analysis import full_analysis_lease as coordinator

    repo = tmp_path / "repo"
    repo.mkdir()
    target = repo / "notes.txt"
    target.write_text("notes\n", encoding="utf-8")
    monkeypatch.setattr(
        coordinator,
        "acquire_full_analysis",
        lambda *_a, **_k: pytest.fail("non-Python target acquired writer lease"),
    )
    with pytest.raises(ValueError, match="not a Python file"):
        facade.ContextorFacade.analyze_single_file(str(target), str(repo))


def test_invalid_scoped_file_resets_publication_result_before_validation(
    tmp_path, isolated_dirs, monkeypatch
):
    from contextor.core.api import facade
    from contextor.core.analysis import full_analysis_lease as coordinator

    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("VALUE = 1\n", encoding="utf-8")
    publication = {"status": "stale", "revision": 99, "warning": "old"}
    monkeypatch.setattr(
        coordinator,
        "acquire_full_analysis",
        lambda *_a, **_k: pytest.fail("invalid target acquired lease"),
    )

    with pytest.raises(ValueError, match="outside the repository root"):
        facade.ContextorFacade.analyze_single_file(
            str(outside), str(repo), publication_result=publication
        )
    assert publication == {
        "status": "not_attempted", "revision": None, "warning": None,
    }


def test_denied_scoped_file_resets_publication_result_without_mutation(
    tmp_path, isolated_dirs, monkeypatch
):
    from contextor.core.api import facade
    from contextor.core.analysis import full_analysis_lease as coordinator

    repo = tmp_path / "repo"
    repo.mkdir()
    target = repo / "module.py"
    target.write_text("VALUE = 1\n", encoding="utf-8")
    before = sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*"))
    publication = {"status": "stale", "revision": 99, "warning": "old"}
    monkeypatch.setattr(
        coordinator,
        "acquire_full_analysis",
        lambda *_a, **_k: (_ for _ in ()).throw(FullAnalysisBusyError("denied")),
    )
    monkeypatch.setattr(
        facade.ContextorFacade,
        "_analyze_single_file_uncoordinated",
        staticmethod(lambda *_a, **_k: pytest.fail("private body executed")),
    )

    with pytest.raises(FullAnalysisBusyError, match="denied"):
        facade.ContextorFacade.analyze_single_file(
            str(target), str(repo), publication_result=publication
        )
    assert publication == {
        "status": "not_attempted", "revision": None, "warning": None,
    }
    assert sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*")) == before


@pytest.mark.parametrize("method,target_kind", [("analyze_layer", "layer"), ("analyze_single_file", "file")])
def test_scoped_facade_denied_lease_does_not_start_body_or_identity(
    tmp_path, isolated_dirs, monkeypatch, method, target_kind
):
    from contextor.core.api import facade
    from contextor.core.analysis import full_analysis_lease as coordinator

    repo = tmp_path / "repo"
    repo.mkdir()
    target = repo / ("layer" if target_kind == "layer" else "module.py")
    if target_kind == "layer":
        target.mkdir()
    else:
        target.write_text("VALUE = 1\n", encoding="utf-8")
    monkeypatch.setattr(
        coordinator,
        "acquire_full_analysis",
        lambda *_a, **_k: (_ for _ in ()).throw(FullAnalysisBusyError("denied")),
    )
    monkeypatch.setattr(
        facade,
        "_initialize_repository_identity",
        lambda *_a: pytest.fail("identity mutated after lease denial"),
    )
    with pytest.raises(FullAnalysisBusyError, match="denied"):
        if target_kind == "layer":
            facade.ContextorFacade.analyze_layer(str(repo), str(target))
        else:
            facade.ContextorFacade.analyze_single_file(str(target), str(repo))


@pytest.mark.parametrize("method", ["layer", "single_file"])
def test_scoped_facade_releases_lease_after_report_failure(
    sample_repo, isolated_dirs, monkeypatch, method
):
    from contextor.core.api import facade

    def fail_report(*_args, **_kwargs):
        raise RuntimeError("report stop")

    if method == "layer":
        monkeypatch.setattr(facade, "generate_summary_report", fail_report)
    else:
        monkeypatch.setattr(facade, "generate_report", fail_report)
    with pytest.raises(RuntimeError, match="report stop"):
        if method == "layer":
            facade.ContextorFacade.analyze_layer(
                str(sample_repo), str(sample_repo / "core")
            )
        else:
            facade.ContextorFacade.analyze_single_file(
                str(sample_repo / "core" / "alpha.py"), str(sample_repo)
            )
    lease = acquire_full_analysis(sample_repo, writer_kind="local_incremental", timeout=0.5)
    release_full_analysis(lease)


@pytest.mark.parametrize("method", ["layer", "single_file"])
def test_scoped_facade_releases_lease_after_success(
    tmp_path, isolated_dirs, monkeypatch, method
):
    from contextor.core.api import facade

    repo = tmp_path / "repo"
    repo.mkdir()
    target = repo / ("layer" if method == "layer" else "module.py")
    if method == "layer":
        target.mkdir()
    else:
        target.write_text("VALUE = 1\n", encoding="utf-8")
    monkeypatch.setattr(
        facade.ContextorFacade,
        f"_analyze_{method}_uncoordinated",
        staticmethod(lambda *_a, **_k: "done"),
    )
    if method == "layer":
        assert facade.ContextorFacade.analyze_layer(str(repo), str(target)) == "done"
    else:
        assert facade.ContextorFacade.analyze_single_file(str(target), str(repo)) == "done"
    lease = acquire_full_analysis(repo, writer_kind="full_analysis", timeout=0.5)
    release_full_analysis(lease)


def test_coordinator_lease_acquisition_and_release(tmp_path: Path):
    repo_dir = tmp_path / "repo1"
    repo_dir.mkdir()

    lease = acquire_full_analysis(repo_dir, owner="test_owner")
    assert isinstance(lease, FullAnalysisLease)
    assert lease.owner == "test_owner"
    assert lease.lock_fd >= 0
    assert Path(lease.lock_path).exists()

    release_full_analysis(lease)


def test_startup_publish_writer_kind_is_accepted(tmp_path: Path):
    repo = tmp_path / "startup_publish"
    repo.mkdir()
    lease = acquire_full_analysis(
        repo,
        owner="startup",
        writer_kind="startup_publish",
        timeout=1.0,
    )
    release_full_analysis(lease)
    with pytest.raises(ValueError):
        acquire_full_analysis(repo, writer_kind="invalid")


def test_local_incremental_writer_kind_is_accepted(tmp_path: Path):
    repo = tmp_path / "local_incremental"
    repo.mkdir()
    lease = acquire_full_analysis(
        repo,
        owner="mcp_local_incremental",
        writer_kind="local_incremental",
        timeout=1.0,
    )
    try:
        assert lease.owner == "mcp_local_incremental"
    finally:
        release_full_analysis(lease)


def test_live_mutation_admission_trace_fields_are_correlated_and_whitelisted(
    tmp_path: Path,
):
    repo = tmp_path / "live_mutation_trace"
    repo.mkdir()

    supplied = {
        "op": "u-test-op",
        "path": "contextor/example.py",
        "job_id": "mu-test",
        "idempotency_key": "intent-test",
        "queue_order": 7,
        "accepted_revision": 41,
        "started_revision": 42,
        "origin": "desktop_watcher",
        "repo_id": "forged-repo",
        "owner": "forged-owner",
        "writer_kind": "forged-kind",
        "wait_ms": -1,
        "unexpected": "must-not-leak",
    }

    with capture_trace_events() as events:
        lease = acquire_full_analysis(
            repo,
            owner="live_mutation_worker",
            writer_kind="live_mutation",
            timeout=1.0,
            admission_trace_fields=supplied,
        )
        release_full_analysis(lease)

    admission_events = [
        event
        for event in events
        if event.get("ev")
        in {
            "CANONICAL_WRITER_ADMISSION_ACQUIRED",
            "CANONICAL_WRITER_ADMISSION_RELEASED",
        }
    ]

    assert [event["ev"] for event in admission_events] == [
        "CANONICAL_WRITER_ADMISSION_ACQUIRED",
        "CANONICAL_WRITER_ADMISSION_RELEASED",
    ]

    expected_correlation = {
        "op": "u-test-op",
        "path": "contextor/example.py",
        "job_id": "mu-test",
        "idempotency_key": "intent-test",
        "queue_order": 7,
        "accepted_revision": 41,
        "started_revision": 42,
        "origin": "desktop_watcher",
    }

    for event in admission_events:
        for key, value in expected_correlation.items():
            assert event[key] == value

        assert event["repo_id"] == lease.repo_id
        assert event["owner"] == "live_mutation_worker"
        assert event["writer_kind"] == "live_mutation"
        assert "unexpected" not in event

    acquired_event = admission_events[0]
    assert acquired_event["wait_ms"] >= 0.0
    assert acquired_event["wait_ms"] != -1


def test_normal_shutdown_releases_lease_for_next_desktop_instance(
    tmp_path: Path,
):
    """A clean owner shutdown leaves the next instance free to acquire."""
    repo_dir = tmp_path / "repo_normal_shutdown"
    repo_dir.mkdir()

    owner_a = acquire_full_analysis(repo_dir, owner="desktop_a")
    release_full_analysis(owner_a)

    owner_b = acquire_full_analysis(
        repo_dir,
        owner="desktop_b",
        timeout=0.5,
    )
    try:
        assert owner_b.owner == "desktop_b"
    finally:
        release_full_analysis(owner_b)


def test_lease_is_held_during_publication(tmp_path: Path, monkeypatch):
    """
    Requirement 5: Deterministic lifecycle order proving lease is held during publication:
    lease_acquired -> analysis_started -> analysis_finished -> publish_started -> publish_finished -> lease_released
    Forbidden: lease_released before publish_started
    """
    repo_dir = tmp_path / "repo_lifecycle"
    repo_dir.mkdir()

    event_log: list[str] = []
    log_lock = threading.Lock()

    def record(event: str):
        with log_lock:
            event_log.append(event)

    # Wrap acquire and release to log events
    from contextor.core.analysis import full_analysis_coordinator as fac

    orig_acquire = fac.acquire_full_analysis
    orig_release = fac.release_full_analysis

    def tracked_acquire(*args, **kwargs):
        record("lease_acquired")
        return orig_acquire(*args, **kwargs)

    def tracked_release(lease):
        record("lease_released")
        return orig_release(lease)

    monkeypatch.setattr(fac, "acquire_full_analysis", tracked_acquire)
    monkeypatch.setattr(fac, "release_full_analysis", tracked_release)

    # Injected analysis function that performs work and publication
    def tracked_analysis(path, *, owner, **kwargs):
        record("analysis_started")
        time.sleep(0.02)
        record("analysis_finished")

        record("publish_started")
        time.sleep(0.02)
        record("publish_finished")

        return [], SimpleNamespace(
            live_publish_status="success",
            live_publish_revision=11,
            live_publish_warning=None,
        )

    run_full_analysis_exclusive(
        repo_dir,
        owner="mcp_analysis",
        analysis_fn=tracked_analysis,
    )

    expected_order = [
        "lease_acquired",
        "analysis_started",
        "analysis_finished",
        "publish_started",
        "publish_finished",
        "lease_released",
    ]
    assert event_log == expected_order


def test_full_facade_acknowledges_already_installed_under_writer_lease(
    tmp_path: Path,
    isolated_dirs,
    monkeypatch,
):
    import contextor.core.live_state as live_state_module

    from contextor.core.analysis.state_manager import AnalysisResult

    repo = tmp_path / "full_ack_repo"
    repo.mkdir()
    (repo / "module.py").write_text("VALUE = 1\n", encoding="utf-8")
    observed = []

    class AlreadyInstalledClient:
        endpoint = SimpleNamespace(service_instance_id="service", process_start_identity="process")

        def submit_committed_publish(self, *, state_id, revision, origin, idempotency_key, trace_op=None):
            try:
                probe_lease = acquire_full_analysis(
                    repo,
                    owner="nested-publish-probe",
                    timeout=0.0,
                )
            except FullAnalysisBusyError:
                lease_held = True
            else:
                release_full_analysis(probe_lease)
                lease_held = False
            observed.append(
                {
                    "origin": origin,
                    "state_id": state_id,
                    "lease_held": lease_held,
                    "revision": revision,
                }
            )
            return {"status": "accepted", "accepted": True, "job_id": "mu-test"}

        def mutation_status(self, job_id):
            assert job_id == "mu-test"
            return {
                "status": "ok",
                "job_id": job_id,
                "state": "completed",
                "requested_state_id": observed[0]["state_id"],
                "requested_revision": observed[0]["revision"],
                "response": {
                    "status": "ok", "revision": observed[0]["revision"],
                    "already_installed": True,
                },
            }

        def authority_status(self):
            return {"status": "ok", "service_instance_id": "service",
                    "process_start_identity": "process"}

    client = AlreadyInstalledClient()
    monkeypatch.setattr(
        live_state_module,
        "connect",
        lambda _root: client,
    )

    errors, analysis_result = run_full_analysis_exclusive(
        repo,
        owner="mcp_analysis",
    )

    assert isinstance(errors, list)
    assert isinstance(analysis_result, AnalysisResult)
    assert len(observed) == 1
    assert observed[0]["origin"] == "mcp_analysis"
    assert observed[0]["state_id"] == analysis_result.live_publish_expected_state_id
    assert observed[0]["lease_held"] is True
    assert analysis_result.live_publish_status == "success"
    assert analysis_result.live_publish_revision == observed[0]["revision"]
    assert analysis_result.live_publish_warning == (
        "LIVE generation was already installed; event origin is not verified."
    )


def test_profile_operation_scopes_full_analysis_coordinator_evidence(tmp_path: Path):
    repo_dir = tmp_path / "repo_profile_trace"
    repo_dir.mkdir()

    def fake_analysis(path, **kwargs):
        return "analysis-ok"

    with trace_operation("profile-test"), capture_trace_events() as events:
        result = run_full_analysis_exclusive(
            repo_dir,
            owner="mcp_analysis",
            analysis_fn=fake_analysis,
        )

    assert result == "analysis-ok"

    analysis_events = [
        item
        for item in events
        if item.get("d") == "ANALYSIS"
    ]
    assert analysis_events
    assert all(item.get("op") == "profile-test" for item in analysis_events)

    by_event = {
        item["ev"]: item
        for item in analysis_events
    }

    lease = by_event["FULL_ANALYSIS_LEASE_ACQUIRED"]
    assert lease["timing_semantics"] == "critical_path_lease_wait"
    assert lease["wait_ms"] >= 0.0

    body = by_event["FULL_ANALYSIS_BODY_END"]
    assert body["timing_semantics"] == "critical_path_analysis_body"
    assert body["analysis_ms"] >= 0.0
    assert body["elapsed_ms"] == body["analysis_ms"]
    assert body["total_before_release_ms"] >= body["analysis_ms"]

    end = by_event["FULL_ANALYSIS_END"]
    assert end["timing_semantics"] == "critical_path_total"
    assert end["total_ms"] >= body["total_before_release_ms"]
    assert end["elapsed_ms"] == end["total_ms"]


def _worker_os_lock_hold(repo_path: str, owner: str, ready_event, result_queue, hold_seconds: float):
    """Worker process that acquires OS lock and holds it until killed or timeout."""
    try:
        lease = acquire_full_analysis(repo_path, owner=owner, timeout=5.0)
        result_queue.put({"status": "acquired", "owner": owner, "pid": os.getpid()})
        ready_event.set()
        time.sleep(hold_seconds)
        release_full_analysis(lease)
    except BaseException as exc:
        result_queue.put(
            {"status": "error", "owner": owner, "pid": os.getpid(), "error": repr(exc)}
        )
        ready_event.set()
        raise


def _worker_acquire_writer_kind(
    repo_path: str,
    owner: str,
    writer_kind: str,
    waiting_event,
    acquired_event,
    release_event,
    result_queue,
):
    def log(message: str):
        if "Waiting for full analysis lease" in message:
            waiting_event.set()

    try:
        lease = acquire_full_analysis(
            repo_path,
            owner=owner,
            writer_kind=writer_kind,
            timeout=5.0,
            poll_interval=0.01,
            log=log,
        )
        acquired_event.set()
        result_queue.put({"status": "acquired", "owner": owner})
        release_event.wait(timeout=5.0)
        release_full_analysis(lease)
    except Exception as exc:
        result_queue.put({"status": "error", "owner": owner, "error": repr(exc)})


def _worker_try_acquire(repo_path: str, owner: str, timeout: float, result_queue):
    """Worker process that attempts to acquire lease."""
    try:
        lease = acquire_full_analysis(repo_path, owner=owner, timeout=timeout)
        release_full_analysis(lease)
        result_queue.put({"status": "ok", "owner": owner})
    except FullAnalysisBusyError:
        result_queue.put({"status": "busy", "owner": owner})
    except Exception as exc:
        result_queue.put({"status": "error", "error": str(exc), "owner": owner})


def _worker_try_acquire_with_log(
    repo_path: str,
    owner: str,
    timeout: float | None,
    result_queue,
    active_owner_event=None,
):
    """Attempt a lease and return the owner diagnostic observed while waiting."""
    messages: list[str] = []

    def record(message: str):
        messages.append(message)
        if active_owner_event is not None and "valid active owner" in message:
            active_owner_event.set()

    try:
        lease = acquire_full_analysis(
            repo_path,
            owner=owner,
            timeout=timeout,
            poll_interval=0.05,
            log=record,
        )
        release_full_analysis(lease)
        result_queue.put({"status": "ok", "owner": owner, "messages": messages})
    except FullAnalysisBusyError:
        result_queue.put(
            {"status": "busy", "owner": owner, "messages": messages}
        )
    except Exception as exc:
        result_queue.put(
            {
                "status": "error",
                "error": str(exc),
                "owner": owner,
                "messages": messages,
            }
        )


def _worker_race_for_orphan_recovery(
    repo_path: str,
    owner: str,
    start_event,
    release_event,
    result_queue,
):
    """Compete for an orphaned lease while the winner holds it for the loser."""
    start_event.wait(timeout=5.0)
    try:
        lease = acquire_full_analysis(
            repo_path,
            owner=owner,
            timeout=1.0,
            poll_interval=0.05,
        )
        result_queue.put({"status": "acquired", "owner": owner})
        release_event.wait(timeout=5.0)
        release_full_analysis(lease)
    except FullAnalysisBusyError:
        result_queue.put({"status": "busy", "owner": owner})
    except Exception as exc:
        result_queue.put(
            {"status": "error", "owner": owner, "error": str(exc)}
        )


def test_cross_process_os_lock_and_process_death_recovery(tmp_path: Path, isolated_dirs):
    """
    Requirement 11: Cross-process exclusion and OS-held file lock auto-recovery on process termination.
    Proves:
    - Process A blocks Process B on same repo.
    - Process A terminated without release -> Process B automatically acquires without lock file unlinking.
    - Process C on different repo acquires concurrently.
    """
    repo1 = tmp_path / "repo1"
    repo2 = tmp_path / "repo2"
    repo1.mkdir()
    repo2.mkdir()

    ctx = multiprocessing.get_context("spawn")
    ready_a = ctx.Event()
    results_a = ctx.Queue()
    results_b1 = ctx.Queue()
    results_b2 = ctx.Queue()
    results_c = ctx.Queue()

    # 1. Process A acquires repo1
    p_a = isolated_registry_process(
        ctx,
        target=_worker_os_lock_hold,
        args=(str(repo1), "proc_a", ready_a, results_a, 15.0),
    )
    p_a.start()

    try:
        assert ready_a.wait(timeout=15.0), "Process A produced no acquisition diagnostic"
        res_a = results_a.get(timeout=2.0)
        assert res_a["status"] == "acquired", f"Process A failed to acquire repo1: {res_a}"

        # 2. Process B attempts repo1 while A is alive -> busy
        p_b1 = isolated_registry_process(
            ctx,
            target=_worker_try_acquire,
            args=(str(repo1), "proc_b1", 0.5, results_b1),
        )
        p_b1.start()
        p_b1.join(timeout=3.0)

        res_b1 = results_b1.get(timeout=2.0)
        assert res_b1["status"] == "busy", f"Process B1 was not blocked: {res_b1}"

        # 3. Process C attempts repo2 (different repo) concurrently -> succeeds immediately
        p_c = isolated_registry_process(
            ctx,
            target=_worker_try_acquire,
            args=(str(repo2), "proc_c", 1.0, results_c),
        )
        p_c.start()
        p_c.join(timeout=3.0)

        res_c = results_c.get(timeout=2.0)
        assert res_c["status"] == "ok", f"Process C on different repo failed: {res_c}"

        # 4. Terminate Process A WITHOUT clean release (simulates sudden process death/crash)
        p_a.terminate()
        p_a.join(timeout=3.0)

        # 5. Process B attempts repo1 now -> OS automatically unlocked, acquires without unlinking lock file!
        p_b2 = isolated_registry_process(
            ctx,
            target=_worker_try_acquire,
            args=(str(repo1), "proc_b2", 2.0, results_b2),
        )
        p_b2.start()
        p_b2.join(timeout=3.0)

        res_b2 = results_b2.get(timeout=2.0)
        assert res_b2["status"] == "ok", f"Process B2 failed to acquire after process death: {res_b2}"

        # Ensure lock file was NOT deleted (file existence is not ownership)
        lock_file, _, _ = _resolve_lock_path(repo1)
        assert lock_file.exists()
    finally:
        if p_a.is_alive():
            p_a.terminate()


def test_live_owner_is_reported_and_cannot_be_stolen(tmp_path: Path, isolated_dirs):
    """A live owner remains authoritative while a contender waits."""
    repo = tmp_path / "repo_live_owner"
    repo.mkdir()

    ctx = multiprocessing.get_context("spawn")
    ready_a = ctx.Event()
    results_a = ctx.Queue()
    results_b = ctx.Queue()
    p_a = isolated_registry_process(
        ctx,
        target=_worker_os_lock_hold,
        args=(str(repo), "live_owner", ready_a, results_a, 15.0),
    )
    p_a.start()

    try:
        assert ready_a.wait(timeout=15.0)
        assert results_a.get(timeout=2.0)["status"] == "acquired"

        p_b = isolated_registry_process(
            ctx,
            target=_worker_try_acquire_with_log,
            args=(str(repo), "contender", 0.5, results_b),
        )
        p_b.start()
        p_b.join(timeout=3.0)
        result_b = results_b.get(timeout=2.0)

        assert result_b["status"] == "busy"
        assert any(
            "valid active owner" in message and "live_owner" in message
            for message in result_b["messages"]
        ), result_b
    finally:
        if p_a.is_alive():
            p_a.terminate()
        p_a.join(timeout=3.0)


def test_live_owner_with_no_timeout_is_not_treated_as_unknown(
    tmp_path: Path,
    isolated_dirs,
):
    """A verified live owner may wait without an artificial unknown-owner deadline."""
    repo = tmp_path / "repo_live_owner_no_timeout"
    repo.mkdir()

    ctx = multiprocessing.get_context("spawn")
    ready_a = ctx.Event()
    results_a = ctx.Queue()
    results_b = ctx.Queue()
    active_owner_b = ctx.Event()
    p_a = isolated_registry_process(
        ctx,
        target=_worker_os_lock_hold,
        args=(str(repo), "live_owner", ready_a, results_a, 15.0),
    )
    p_b = None
    p_a.start()

    try:
        assert ready_a.wait(timeout=15.0)
        assert results_a.get(timeout=2.0)["status"] == "acquired"

        p_b = isolated_registry_process(
            ctx,
            target=_worker_try_acquire_with_log,
            args=(str(repo), "contender", None, results_b, active_owner_b),
        )
        p_b.start()
        assert active_owner_b.wait(timeout=3.0)

        p_a.terminate()
        p_a.join(timeout=3.0)

        result_b = results_b.get(timeout=3.0)
        assert result_b["status"] == "ok", result_b
        assert any(
            "valid active owner" in message and "live_owner" in message
            for message in result_b["messages"]
        ), result_b
    finally:
        if p_b is not None and p_b.is_alive():
            p_b.terminate()
        if p_b is not None:
            p_b.join(timeout=3.0)
        if p_a.is_alive():
            p_a.terminate()
        p_a.join(timeout=3.0)


def test_unknown_owner_metadata_has_bounded_failure(
    tmp_path: Path,
    monkeypatch,
):
    """An occupied lock with unreadable metadata cannot create an infinite wait."""
    from contextor.core.analysis import full_analysis_lease as fac

    monkeypatch.setattr(fac, "ORPHAN_RECOVERY_TIMEOUT_SECONDS", 0.2)
    repo = tmp_path / "repo_unknown_owner"
    repo.mkdir()
    lock_file, _, _ = _resolve_lock_path(repo)
    fd = _prepare_lock_fd(lock_file)
    assert _try_lock_fd(fd)

    try:
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, b"{invalid metadata")
        os.fsync(fd)
        _lease_metadata_path(lock_file).unlink(missing_ok=True)

        messages: list[str] = []
        started = time.monotonic()
        with pytest.raises(
            FullAnalysisBusyError,
            match="owner could not be verified",
        ):
            acquire_full_analysis(
                repo,
                owner="unknown_contender",
                timeout=None,
                poll_interval=0.02,
                log=messages.append,
            )

        assert time.monotonic() - started < 1.0
        assert any("owner could not be verified" in message for message in messages)
    finally:
        _unlock_fd(fd)


def test_legacy_owner_metadata_has_bounded_failure(
    tmp_path: Path,
    monkeypatch,
):
    """Legacy metadata without process identity is unknown, not silently live."""
    from contextor.core.analysis import full_analysis_lease as fac

    monkeypatch.setattr(fac, "ORPHAN_RECOVERY_TIMEOUT_SECONDS", 0.2)
    repo = tmp_path / "repo_legacy_owner"
    repo.mkdir()
    lock_file, _, _ = _resolve_lock_path(repo)
    fd = _prepare_lock_fd(lock_file)
    assert _try_lock_fd(fd)

    try:
        legacy_metadata = {
            "pid": os.getpid(),
            "token": "legacy-token",
            "owner": "legacy_holder",
            "repo_id": "legacy-repo",
            "timestamp": time.time(),
        }
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, json.dumps(legacy_metadata).encode("utf-8"))
        os.fsync(fd)
        _lease_metadata_path(lock_file).unlink(missing_ok=True)
        monkeypatch.setattr(fac, "_read_lease_metadata", lambda _fd: legacy_metadata)

        messages: list[str] = []
        with pytest.raises(
            FullAnalysisBusyError,
            match="owner could not be verified",
        ):
            acquire_full_analysis(
                repo,
                owner="legacy_contender",
                timeout=None,
                poll_interval=0.02,
                log=messages.append,
            )

        assert any("identity metadata unavailable" in message for message in messages)
    finally:
        _unlock_fd(fd)


def test_orphan_recovery_is_atomic_for_two_contenders(
    tmp_path: Path,
    isolated_dirs,
):
    """After owner death, exactly one simultaneous contender owns the lease."""
    repo = tmp_path / "repo_orphan_race"
    repo.mkdir()

    ctx = multiprocessing.get_context("spawn")
    ready_a = ctx.Event()
    results_a = ctx.Queue()
    p_a = isolated_registry_process(
        ctx,
        target=_worker_os_lock_hold,
        args=(str(repo), "orphan_owner", ready_a, results_a, 15.0),
    )
    p_a.start()

    start_event = ctx.Event()
    release_event = ctx.Event()
    results = ctx.Queue()
    contenders = [
        isolated_registry_process(
            ctx,
            target=_worker_race_for_orphan_recovery,
            args=(str(repo), f"contender_{index}", start_event, release_event, results),
        )
        for index in (1, 2)
    ]

    try:
        assert ready_a.wait(timeout=15.0)
        assert results_a.get(timeout=2.0)["status"] == "acquired"
        p_a.terminate()
        p_a.join(timeout=3.0)

        for contender in contenders:
            contender.start()
        start_event.set()

        observed = [results.get(timeout=3.0) for _ in contenders]
        assert sorted(item["status"] for item in observed) == [
            "acquired",
            "busy",
        ]
    finally:
        release_event.set()
        for contender in contenders:
            if contender.pid is not None:
                contender.join(timeout=3.0)
                if contender.is_alive():
                    contender.terminate()
                    contender.join(timeout=3.0)
        if p_a.is_alive():
            p_a.terminate()
            p_a.join(timeout=3.0)


def test_mcp_single_publication_root_cause_regression(tmp_path: Path, monkeypatch):
    """The real MCP worker has one facade-owned LIVE publication path."""
    repo_dir = tmp_path / "repo_mcp_pub"
    repo_dir.mkdir()
    exclusive_calls: list[str] = []

    def fake_run_full_analysis_exclusive(_root, *, owner, **_kwargs):
        exclusive_calls.append(owner)
        return [], SimpleNamespace(
            skipped_python_files=[],
            live_publish_status="success",
            live_publish_revision=11,
            live_publish_warning=None,
        )

    monkeypatch.setattr(
        analysis_jobs,
        "run_full_analysis_exclusive",
        fake_run_full_analysis_exclusive,
    )
    outcome = __import__("asyncio").run(
        analysis_jobs._run_analysis_worker("project", repo_dir)
    )

    assert exclusive_calls == ["mcp_analysis"]
    assert outcome["live_publish_status"] == "success"
    assert outcome["live_publish_revision"] == 11
    assert outcome["live_publish_warning"] is None

    async def fake_worker(*_args, **_kwargs):
        return outcome

    def forbidden_second_publish(*_args, **_kwargs):
        raise AssertionError("outer MCP duplicate publication attempted")

    monkeypatch.setattr(analysis_jobs, "_run_analysis_worker", fake_worker)
    monkeypatch.setattr(
        mcp_runtime,
        "get_or_init_engine",
        lambda _root, **_kwargs: SimpleNamespace(state=SimpleNamespace(revision=11)),
    )
    monkeypatch.setattr(
        "contextor.core.live_state.connect_or_start",
        forbidden_second_publish,
    )
    mcp_runtime._live_engine_revisions.pop(str(repo_dir), None)
    job = {
        "job_id": "c" * 32,
        "repo_path": str(repo_dir),
        "operation": "project",
        "target": None,
        "exclude_paths": [],
        "status": "queued",
        "created_at": "2026-08-28T00:00:00Z",
        "started_at": None,
        "completed_at": None,
        "message": "Analysis accepted.",
        "error": None,
        "live_publish_status": "pending",
        "live_publish_revision": None,
        "live_publish_warning": None,
    }
    analysis_jobs._write_analysis_job(repo_dir, job)
    __import__("asyncio").run(
        analysis_jobs._execute_analysis_job(repo_dir, job, None, [])
    )

    final_job = analysis_jobs._read_analysis_job(repo_dir, job["job_id"])
    assert final_job is not None
    assert final_job["status"] == "completed"
    assert final_job["live_publish_status"] == "success"
    assert final_job["live_publish_revision"] == 11
    assert mcp_runtime._live_engine_revisions[str(repo_dir)] == 11


def test_serialized_desktop_and_mcp_coordination(tmp_path: Path, monkeypatch):
    """
    Requirement 13: Concurrency test proving serialized Desktop + MCP execution:
    - Desktop requests full analysis (R=10 -> R=11)
    - MCP requests full analysis while Desktop owns lease
    - Desktop completes, publishes R=11, releases lease
    - MCP acquires lease, performs complete hard reset, publishes R=12, releases lease
    - max_active == 1
    - publications == [("desktop_analysis", 11), ("mcp_analysis", 12)]
    """
    repo_dir = tmp_path / "repo_serialized"
    repo_dir.mkdir()

    initial_state = SimpleNamespace(revision=10, modules={"app": 1})
    server = CanonicalLiveServer(state=initial_state, revision=10)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    live_client = LiveStateClient(server.endpoint)

    from contextor.core import live_state
    monkeypatch.setattr(live_state, "connect", lambda _path: live_client)
    monkeypatch.setattr("contextor.core.live_state.connect", lambda _path: live_client)

    active_analyses = 0
    max_simultaneous = 0
    active_lock = threading.Lock()
    publications_observed: list[tuple[str, int]] = []

    desktop_holding = threading.Event()
    desktop_can_finish = threading.Event()

    def coordinated_analysis(path, *, owner, **kwargs):
        nonlocal active_analyses, max_simultaneous
        with active_lock:
            active_analyses += 1
            if active_analyses > max_simultaneous:
                max_simultaneous = active_analyses

        if owner == "desktop_analysis":
            desktop_holding.set()
            desktop_can_finish.wait(timeout=5.0)
            next_rev = 11
        else:
            next_rev = 12

        time.sleep(0.05)
        cand_state = SimpleNamespace(revision=next_rev, modules={"app": 1, owner: 1})
        pub_res = live_client.publish(cand_state, origin=owner)
        assert pub_res.get("status") == "ok"
        with active_lock:
            publications_observed.append((owner, pub_res["revision"]))
            active_analyses -= 1

        return [], SimpleNamespace(
            live_publish_status="success",
            live_publish_revision=pub_res["revision"],
        )

    t_desktop = threading.Thread(
        target=lambda: run_full_analysis_exclusive(
            repo_dir, owner="desktop_analysis", analysis_fn=coordinated_analysis
        )
    )
    t_mcp = threading.Thread(
        target=lambda: run_full_analysis_exclusive(
            repo_dir, owner="mcp_analysis", analysis_fn=coordinated_analysis
        )
    )

    try:
        t_desktop.start()
        assert desktop_holding.wait(timeout=3.0), "Desktop did not start analysis"

        # Start MCP while Desktop is holding lease
        t_mcp.start()
        time.sleep(0.1)

        with active_lock:
            assert max_simultaneous == 1
            assert len(publications_observed) == 0

        # Release Desktop
        desktop_can_finish.set()

        t_desktop.join(timeout=3.0)
        t_mcp.join(timeout=3.0)

        assert max_simultaneous == 1
        assert publications_observed == [
            ("desktop_analysis", 11),
            ("mcp_analysis", 12),
        ]
        assert server._revision == 12
        assert live_client.ping()["revision"] == 12
    finally:
        server.close()
        server_thread.join(timeout=2)


def test_in_process_non_reentrant_lock_exclusion(tmp_path: Path):
    """
    Requirement 8: Non-reentrant lock prevents recursive bypass by same thread.
    """
    repo_dir = tmp_path / "repo_non_reentrant"
    repo_dir.mkdir()

    lease1 = acquire_full_analysis(repo_dir, owner="outer", timeout=1.0)
    try:
        with pytest.raises(FullAnalysisBusyError):
            acquire_full_analysis(repo_dir, owner="inner_recursive", timeout=0.2)
    finally:
        release_full_analysis(lease1)


def test_cancellation_during_wait(tmp_path: Path):
    """
    Test cancellation check aborts waiting with AnalysisCancelled.
    """
    repo_dir = tmp_path / "repo_cancel"
    repo_dir.mkdir()

    lease = acquire_full_analysis(repo_dir, owner="holder")

    cancelled = True
    with pytest.raises(AnalysisCancelled):
        acquire_full_analysis(
            repo_dir,
            owner="waiter",
            is_cancelled=lambda: cancelled,
            poll_interval=0.05,
            timeout=2.0,
        )

    release_full_analysis(lease)


def test_exception_in_analysis_releases_lease(tmp_path: Path):
    repo = tmp_path / "repo_exception_release"
    repo.mkdir()

    def failing_analysis(path, **kwargs):
        raise RuntimeError("synthetic analysis failure")

    with pytest.raises(RuntimeError, match="synthetic analysis failure"):
        run_full_analysis_exclusive(
            repo,
            owner="failing_owner",
            analysis_fn=failing_analysis,
        )

    executed = False

    def succeeding_analysis(path, **kwargs):
        nonlocal executed
        executed = True
        return [], SimpleNamespace(
            live_publish_status="not_attempted",
            live_publish_revision=None,
        )

    run_full_analysis_exclusive(
        repo,
        owner="next_owner",
        analysis_fn=succeeding_analysis,
        timeout=1.0,
    )
    assert executed is True


def test_waiting_full_analysis_runs_before_next_live_mutation(tmp_path: Path, isolated_dirs):
    repo = tmp_path / "repo_admission_order"
    repo.mkdir()
    ctx = multiprocessing.get_context("spawn")
    ready = ctx.Event()
    results = ctx.Queue()
    holder = isolated_registry_process(
        ctx,
        target=_worker_os_lock_hold,
        args=(str(repo), "mutation_a", ready, results, 30.0),
    )
    holder.start()
    full_waiting = threading.Event()
    full_acquired = threading.Event()
    mutation_b_acquired = threading.Event()
    release_full = threading.Event()
    acquisition_order: list[str] = []

    def acquire_full():
        lease = acquire_full_analysis(
            repo,
            owner="full",
            writer_kind="full_analysis",
            log=lambda message: full_waiting.set()
            if "Waiting for full analysis lease" in message
            else None,
            poll_interval=0.01,
        )
        acquisition_order.append("full")
        full_acquired.set()
        release_full.wait(timeout=5)
        release_full_analysis(lease)

    def acquire_mutation_b():
        lease = acquire_full_analysis(
            repo,
            owner="mutation_b",
            writer_kind="live_mutation",
            poll_interval=0.01,
        )
        acquisition_order.append("mutation_b")
        mutation_b_acquired.set()
        release_full_analysis(lease)

    full_thread = threading.Thread(target=acquire_full)
    mutation_thread = threading.Thread(target=acquire_mutation_b)
    try:
        assert ready.wait(timeout=15)
        assert results.get(timeout=2)["status"] == "acquired"
        full_thread.start()
        assert full_waiting.wait(timeout=5)
        mutation_thread.start()
        holder.terminate()
        holder.join(timeout=3)
        assert full_acquired.wait(timeout=5)
        assert not mutation_b_acquired.is_set()
        release_full.set()
        assert mutation_b_acquired.wait(timeout=5)
        assert acquisition_order == ["full", "mutation_b"]
    finally:
        release_full.set()
        if holder.is_alive():
            holder.terminate()
        holder.join(timeout=3)
        if full_thread.ident is not None:
            full_thread.join(timeout=5)
        if mutation_thread.ident is not None:
            mutation_thread.join(timeout=5)


def test_admission_timeout_does_not_leak_locks(tmp_path: Path, isolated_dirs):
    repo = tmp_path / "repo_admission_timeout"
    repo.mkdir()
    ctx = multiprocessing.get_context("spawn")
    ready = ctx.Event()
    results = ctx.Queue()
    holder = isolated_registry_process(
        ctx,
        target=_worker_os_lock_hold,
        args=(str(repo), "a", ready, results, 30.0),
    )
    holder.start()
    full_waiting = threading.Event()
    release_full = threading.Event()
    full_acquired = threading.Event()

    def wait_for_execution():
        lease = acquire_full_analysis(
            repo, owner="full", writer_kind="full_analysis",
            log=lambda message: full_waiting.set() if "Waiting for full analysis lease" in message else None,
            poll_interval=0.01,
        )
        full_acquired.set()
        release_full.wait(timeout=5)
        release_full_analysis(lease)

    thread = threading.Thread(target=wait_for_execution)
    try:
        assert ready.wait(timeout=15)
        assert results.get(timeout=2)["status"] == "acquired"
        thread.start()
        assert full_waiting.wait(timeout=5)
        with pytest.raises(FullAnalysisBusyError):
            acquire_full_analysis(repo, owner="b", writer_kind="live_mutation", timeout=0.05, poll_interval=0.01)
        holder.terminate()
        holder.join(timeout=3)
        assert full_acquired.wait(timeout=5)
        release_full.set()
        thread.join(timeout=5)
        lease = acquire_full_analysis(repo, owner="after", writer_kind="live_mutation", timeout=1)
        release_full_analysis(lease)
    finally:
        release_full.set()
        if holder.is_alive():
            holder.terminate()
        holder.join(timeout=3)
        if thread.ident is not None:
            thread.join(timeout=5)


def test_admission_cancellation_does_not_leak_locks(tmp_path: Path, isolated_dirs):
    repo = tmp_path / "repo_admission_cancel"
    repo.mkdir()
    ctx = multiprocessing.get_context("spawn")
    ready, results = ctx.Event(), ctx.Queue()
    holder = isolated_registry_process(ctx, target=_worker_os_lock_hold, args=(str(repo), "a", ready, results, 30.0))
    full_waiting, full_acquired, release_full = threading.Event(), threading.Event(), threading.Event()

    def wait_for_full():
        lease = acquire_full_analysis(
            repo, owner="full", writer_kind="full_analysis", poll_interval=0.01,
            log=lambda message: full_waiting.set() if "Waiting for full analysis lease" in message else None,
        )
        full_acquired.set()
        release_full.wait(timeout=5)
        release_full_analysis(lease)

    thread = threading.Thread(target=wait_for_full)
    holder.start()
    try:
        assert ready.wait(timeout=15)
        assert results.get(timeout=2)["status"] == "acquired"
        thread.start()
        assert full_waiting.wait(timeout=5)
        cancellation_checks = 0

        def is_cancelled():
            nonlocal cancellation_checks
            cancellation_checks += 1
            return cancellation_checks >= 3

        with pytest.raises(AnalysisCancelled):
            acquire_full_analysis(
                repo, owner="cancelled", writer_kind="live_mutation",
                is_cancelled=is_cancelled, poll_interval=0.01,
            )
        assert cancellation_checks >= 3
    finally:
        if holder.is_alive():
            holder.terminate()
        holder.join(timeout=3)
        assert full_acquired.wait(timeout=5)
        release_full.set()
        thread.join(timeout=5)
    lease = acquire_full_analysis(repo, owner="after", writer_kind="live_mutation", timeout=1)
    release_full_analysis(lease)


def test_cross_process_waiting_full_analysis_precedes_later_live_mutation(tmp_path: Path, isolated_dirs):
    repo = tmp_path / "repo_admission_cross_process"
    repo.mkdir()
    ctx = multiprocessing.get_context("spawn")
    ready, holder_results = ctx.Event(), ctx.Queue()
    holder = isolated_registry_process(ctx, target=_worker_os_lock_hold, args=(str(repo), "a", ready, holder_results, 30.0))
    full_waiting, full_acquired, release_full = ctx.Event(), ctx.Event(), ctx.Event()
    mutation_waiting, mutation_acquired, release_mutation = ctx.Event(), ctx.Event(), ctx.Event()
    results = ctx.Queue()
    full = isolated_registry_process(ctx, target=_worker_acquire_writer_kind, args=(str(repo), "full", "full_analysis", full_waiting, full_acquired, release_full, results))
    mutation = isolated_registry_process(ctx, target=_worker_acquire_writer_kind, args=(str(repo), "mutation_b", "live_mutation", mutation_waiting, mutation_acquired, release_mutation, results))
    holder.start()
    try:
        assert ready.wait(timeout=15)
        assert holder_results.get(timeout=2)["status"] == "acquired"
        full.start()
        assert full_waiting.wait(timeout=5)
        mutation.start()
        holder.terminate()
        holder.join(timeout=3)
        assert full_acquired.wait(timeout=5)
        assert not mutation_acquired.is_set()
        assert results.get(timeout=2)["owner"] == "full"
        release_full.set()
        assert mutation_acquired.wait(timeout=5)
        assert results.get(timeout=2)["owner"] == "mutation_b"
        release_mutation.set()
    finally:
        release_full.set()
        release_mutation.set()
        for process in (holder, full, mutation):
            if process.pid is not None:
                if process.is_alive():
                    process.terminate()
                process.join(timeout=5)
                assert not process.is_alive()
