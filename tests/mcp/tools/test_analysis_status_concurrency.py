import asyncio
import json
import os
import sys
import threading
from pathlib import Path

import pytest

from contextor import mcp_server
from contextor.mcp import analysis_jobs, documentation
from contextor.mcp.tools.get_analysis_status import get_analysis_status


@pytest.fixture
def held_analysis_worker(tmp_path, monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    calls = []

    async def worker(operation, root, target, exclude_paths, log=None):
        calls.append((operation, root, target, exclude_paths))
        entered.set()
        assert release.wait(timeout=5)
        return {}

    monkeypatch.setattr(analysis_jobs, "_run_analysis_worker", worker)
    yield tmp_path, entered, release, calls
    release.set()
    with analysis_jobs._analysis_job_lock:
        tasks = tuple(analysis_jobs._analysis_tasks.values())
    for task in tasks:
        task.join(timeout=5)


def test_analysis_admission__identical_request_reuses_one_worker(held_analysis_worker):
    root, entered, _, calls = held_analysis_worker
    first = analysis_jobs._start_analysis_job("layer", root, root / "pkg", ["a", "b"])
    assert entered.wait(timeout=5)
    second = analysis_jobs._start_analysis_job("layer", root, root / "pkg", ["a", "b"])
    assert second["reused"] is True
    assert second["job_id"] == first["job_id"]
    assert len(calls) == 1


@pytest.mark.parametrize(
    "operation,target,excludes",
    [
        ("project", None, ["a", "b"]),
        ("layer", Path("other"), ["a", "b"]),
        ("layer", Path("pkg"), ["b", "a"]),
        ("layer", Path("pkg"), ["a", "b", "b"]),
    ],
)
def test_analysis_admission__different_request_rejected(
    held_analysis_worker, operation, target, excludes
):
    root, entered, _, calls = held_analysis_worker
    first = analysis_jobs._start_analysis_job("layer", root, root / "pkg", ["a", "b"])
    assert entered.wait(timeout=5)
    before = list(analysis_jobs._analysis_job_dir(root).glob("*.json"))
    result = analysis_jobs._start_analysis_job(
        operation, root, root / target if target else None, excludes
    )
    assert result["status"] == "rejected"
    assert result["reason"] == "another_analysis_active"
    assert result["active_job_id"] == first["job_id"]
    assert result["reused"] is False
    assert len(calls) == 1
    assert list(analysis_jobs._analysis_job_dir(root).glob("*.json")) == before


def test_analysis_admission__none_and_empty_exclusions_reuse(held_analysis_worker):
    root, entered, _, calls = held_analysis_worker
    first = analysis_jobs._start_analysis_job("project", root, exclude_paths=None)
    assert entered.wait(timeout=5)
    second = analysis_jobs._start_analysis_job("project", root, exclude_paths=[])
    assert second["job_id"] == first["job_id"]
    assert second["reused"] is True
    assert len(calls) == 1


@pytest.mark.parametrize("record", [None, {"job_id": "wrong"}])
def test_analysis_admission__unreadable_or_inconsistent_active_record_rejected(
    held_analysis_worker, monkeypatch, record
):
    root, entered, _, calls = held_analysis_worker
    first = analysis_jobs._start_analysis_job("project", root)
    assert entered.wait(timeout=5)
    monkeypatch.setattr(analysis_jobs, "_read_analysis_job", lambda *_: record)
    result = analysis_jobs._start_analysis_job("project", root)
    assert result["status"] == "rejected"
    assert result["active_job_id"] == first["job_id"]
    assert analysis_jobs._analysis_jobs_by_repo[str(root)] == first["job_id"]
    assert first["job_id"] in analysis_jobs._analysis_tasks
    assert len(calls) == 1
    assert len(list(analysis_jobs._analysis_job_dir(root).glob("*.json"))) == 1


@pytest.mark.parametrize("failed_write", [False, True])
def test_analysis_admission__start_failure_rolls_back_and_preserves_exception(
    tmp_path, monkeypatch, failed_write
):
    original_write = analysis_jobs._write_analysis_job

    def write(root, job):
        if failed_write and job["status"] == "failed":
            raise OSError("failed write")
        original_write(root, job)

    def start_failure(self):
        raise RuntimeError("start failed")

    monkeypatch.setattr(analysis_jobs, "_write_analysis_job", write)
    monkeypatch.setattr(threading.Thread, "start", start_failure)
    with pytest.raises(RuntimeError, match="start failed"):
        analysis_jobs._start_analysis_job("project", tmp_path)
    assert str(tmp_path) not in analysis_jobs._analysis_jobs_by_repo
    assert not analysis_jobs._analysis_tasks
    assert not analysis_jobs._analysis_requests
    record_path, = analysis_jobs._analysis_job_dir(tmp_path).glob("*.json")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["status"] == ("queued" if failed_write else "failed")
    if not failed_write:
        assert record["error"] == "RuntimeError: start failed"


def test_analysis_admission__initial_queued_write_failure_starts_nothing(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        analysis_jobs, "_write_analysis_job", lambda *_: (_ for _ in ()).throw(OSError("queued"))
    )
    with pytest.raises(OSError, match="queued"):
        analysis_jobs._start_analysis_job("project", tmp_path)
    assert not analysis_jobs._analysis_tasks
    assert not analysis_jobs._analysis_requests
    assert str(tmp_path) not in analysis_jobs._analysis_jobs_by_repo


def test_analysis_admission__input_list_mutation_does_not_change_worker_or_identity(
    held_analysis_worker
):
    root, entered, _, calls = held_analysis_worker
    excludes = ["a"]
    first = analysis_jobs._start_analysis_job("project", root, exclude_paths=excludes)
    excludes.append("b")
    assert entered.wait(timeout=5)
    assert calls[0][3] == ["a"]
    same = analysis_jobs._start_analysis_job("project", root, exclude_paths=["a"])
    assert same["job_id"] == first["job_id"]
    assert same["reused"] is True


def test_analysis_admission__worker_completion_clears_request_identity(held_analysis_worker):
    root, entered, release, _ = held_analysis_worker
    first = analysis_jobs._start_analysis_job("project", root)
    assert entered.wait(timeout=5)
    job_id = first["job_id"]
    with analysis_jobs._analysis_job_lock:
        task = analysis_jobs._analysis_tasks[job_id]

    release.set()
    task.join(timeout=5)

    assert not task.is_alive()

    with analysis_jobs._analysis_job_lock:
        assert job_id not in analysis_jobs._analysis_requests
        assert job_id not in analysis_jobs._analysis_tasks
        assert str(root) not in analysis_jobs._analysis_jobs_by_repo


def test_analysis_admission__shutdown_rejects_all_operations(tmp_path, monkeypatch):
    shutdown = threading.Event()
    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)

    def unexpected_start(*args, **kwargs):
        pytest.fail("Shutdown admission started a worker.")

    monkeypatch.setattr(threading.Thread, "start", unexpected_start)

    assert analysis_jobs.request_analysis_shutdown() == 0
    assert shutdown.is_set()

    for operation, target in (
        ("project", None),
        ("layer", tmp_path / "pkg"),
        ("single_file", tmp_path / "module.py"),
    ):
        result = analysis_jobs._start_analysis_job(operation, tmp_path, target)
        assert result["status"] == "rejected"
        assert result["reason"] == "analysis_shutdown_requested"
        assert result["reused"] is False
        assert "job_id" not in result

    assert not analysis_jobs._analysis_job_dir(tmp_path).exists()

    with analysis_jobs._analysis_job_lock:
        assert str(tmp_path) not in analysis_jobs._analysis_jobs_by_repo
        assert not analysis_jobs._analysis_tasks
        assert not analysis_jobs._analysis_requests


def test_analysis_admission__shutdown_rejects_reuse(held_analysis_worker, monkeypatch):
    root, entered, release, calls = held_analysis_worker

    shutdown = threading.Event()
    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)

    first = analysis_jobs._start_analysis_job("project", root)
    assert entered.wait(timeout=5)

    job_id = first["job_id"]

    with analysis_jobs._analysis_job_lock:
        task = analysis_jobs._analysis_tasks[job_id]

    try:
        assert analysis_jobs.request_analysis_shutdown(timeout=0) == 1
        assert shutdown.is_set()

        result = analysis_jobs._start_analysis_job("project", root)

        assert result["status"] == "rejected"
        assert result["reason"] == "analysis_shutdown_requested"
        assert result["reused"] is False
        assert len(calls) == 1

        with analysis_jobs._analysis_job_lock:
            assert analysis_jobs._analysis_tasks[job_id] is task
            assert analysis_jobs._analysis_jobs_by_repo[str(root)] == job_id
            assert job_id in analysis_jobs._analysis_requests

        assert len(list(analysis_jobs._analysis_job_dir(root).glob("*.json"))) == 1

    finally:
        release.set()
        task.join(timeout=5)

    assert not task.is_alive()


@pytest.mark.parametrize("operation", ["project", "layer", "single_file"])
def test_analysis_execution__cancellation_is_terminal(tmp_path, monkeypatch, operation):
    from contextor.core.errors import AnalysisCancelled

    async def worker(*args, **kwargs):
        raise AnalysisCancelled("Cancelled before commit.")

    monkeypatch.setattr(analysis_jobs, "_run_analysis_worker", worker)

    target = None
    if operation == "layer":
        target = tmp_path / "pkg"
    elif operation == "single_file":
        target = tmp_path / "module.py"

    with analysis_jobs._analysis_job_lock:
        accepted = analysis_jobs._start_analysis_job(operation, tmp_path, target)
        job_id = accepted["job_id"]
        task = analysis_jobs._analysis_tasks[job_id]

    task.join(timeout=5)
    assert not task.is_alive()

    record = analysis_jobs._read_analysis_job(tmp_path, job_id)

    assert record["status"] == "cancelled"
    assert record["completed_at"] is not None
    assert record["error"] is None
    assert record["message"] == "Cancelled before commit."
    assert record["live_publish_status"] == (
        "not_attempted" if operation == "project" else "not_applicable"
    )
    assert analysis_jobs._active_analysis_jobs(tmp_path) == []

    result = json.loads(get_analysis_status(str(tmp_path), job_id=job_id))
    assert result["status"] == "cancelled"
    assert result["error"] is None

    with analysis_jobs._analysis_job_lock:
        assert job_id not in analysis_jobs._analysis_tasks
        assert job_id not in analysis_jobs._analysis_requests
        assert str(tmp_path) not in analysis_jobs._analysis_jobs_by_repo


@pytest.mark.parametrize("operation", ["project", "layer", "single_file"])
def test_analysis_worker__shutdown_prevents_execution(tmp_path, monkeypatch, operation):
    from contextor.core.errors import AnalysisCancelled

    shutdown = threading.Event()
    shutdown.set()
    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)

    def unexpected_execution(*args, **kwargs):
        pytest.fail("Analysis executed after shutdown.")

    monkeypatch.setattr(analysis_jobs, "run_full_analysis_exclusive", unexpected_execution)
    monkeypatch.setattr(analysis_jobs.ContextorFacade, "analyze_layer", unexpected_execution)
    monkeypatch.setattr(analysis_jobs.ContextorFacade, "analyze_single_file", unexpected_execution)
    monkeypatch.setattr(analysis_jobs, "_mcp_cache_root", unexpected_execution)

    with pytest.raises(AnalysisCancelled):
        asyncio.run(
            analysis_jobs._run_analysis_worker(
                operation, tmp_path, target=tmp_path / "target"
            )
        )


def test_analysis_execution__serializes_workers(monkeypatch):
    shutdown = threading.Event()
    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)

    waiting = threading.Event()
    entered = threading.Event()
    original_wait = analysis_jobs._analysis_lock.wait

    def observed_wait(*args, **kwargs):
        waiting.set()
        return original_wait(*args, **kwargs)

    monkeypatch.setattr(analysis_jobs._analysis_lock, "wait", observed_wait)

    def worker():
        with analysis_jobs._analysis_execution():
            entered.set()

    task = threading.Thread(target=worker, daemon=True)

    try:
        with analysis_jobs._analysis_execution():
            task.start()
            assert waiting.wait(timeout=5)
            assert not entered.is_set()
    finally:
        task.join(timeout=5)

    assert not task.is_alive()
    assert entered.is_set()
    assert not analysis_jobs._analysis_execution_active


def test_analysis_execution__shutdown_wakes_waiter(monkeypatch):
    from contextor.core.errors import AnalysisCancelled

    shutdown = threading.Event()
    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)

    waiting = threading.Event()
    entered = threading.Event()
    cancelled = threading.Event()

    original_wait = analysis_jobs._analysis_lock.wait

    def observed_wait(*args, **kwargs):
        waiting.set()
        return original_wait(*args, **kwargs)

    monkeypatch.setattr(analysis_jobs._analysis_lock, "wait", observed_wait)

    def worker():
        try:
            with analysis_jobs._analysis_execution():
                entered.set()
        except AnalysisCancelled:
            cancelled.set()

    task = threading.Thread(target=worker, daemon=True)

    try:
        with analysis_jobs._analysis_execution():
            task.start()
            assert waiting.wait(timeout=5)

            analysis_jobs.request_analysis_shutdown(timeout=0)

            task.join(timeout=5)

            assert not task.is_alive()
            assert cancelled.is_set()
            assert not entered.is_set()

            assert analysis_jobs._analysis_execution_active
    finally:
        task.join(timeout=5)

    assert not analysis_jobs._analysis_execution_active


def test_analysis_shutdown__waiting_job_is_cancelled_before_active_job_finishes(
    tmp_path, monkeypatch, isolated_dirs
):
    shutdown = threading.Event()
    entered = threading.Event()
    release = threading.Event()
    waiting = threading.Event()
    calls = []

    monkeypatch.setattr(analysis_jobs, "_analysis_shutdown_event", shutdown)

    first_root = tmp_path / "first_repo"
    second_root = tmp_path / "second_repo"
    first_target = first_root / "pkg"
    second_target = second_root / "pkg"
    first_target.mkdir(parents=True)
    second_target.mkdir(parents=True)

    original_wait = analysis_jobs._analysis_lock.wait

    def observed_wait(*args, **kwargs):
        waiting.set()
        return original_wait(*args, **kwargs)

    monkeypatch.setattr(analysis_jobs._analysis_lock, "wait", observed_wait)

    def held_layer_analysis(
        root_dir,
        layer_dir,
        log=None,
        progress_callback=None,
        additional_excludes=None,
        *,
        is_cancelled=None,
    ):
        calls.append((root_dir, layer_dir))
        entered.set()
        if not release.wait(timeout=10):
            raise RuntimeError("Test did not release active analysis.")
        return str(Path(root_dir) / "report.json")

    monkeypatch.setattr(
        analysis_jobs.ContextorFacade,
        "analyze_layer",
        staticmethod(held_layer_analysis),
    )

    tasks = []
    try:
        with analysis_jobs._analysis_job_lock:
            first = analysis_jobs._start_analysis_job(
                "layer", first_root, first_target
            )
            first_id = first["job_id"]
            first_task = analysis_jobs._analysis_tasks[first_id]
            tasks.append(first_task)

        assert entered.wait(timeout=5)

        with analysis_jobs._analysis_job_lock:
            second = analysis_jobs._start_analysis_job(
                "layer", second_root, second_target
            )
            second_id = second["job_id"]
            second_task = analysis_jobs._analysis_tasks[second_id]
            tasks.append(second_task)

        assert first_id != second_id
        assert waiting.wait(timeout=5)
        assert len(calls) == 1

        analysis_jobs.request_analysis_shutdown(timeout=0)
        second_task.join(timeout=5)

        assert not second_task.is_alive()
        assert first_task.is_alive()
        assert not release.is_set()
        assert calls == [(str(first_root), str(first_target))]

        second_record = analysis_jobs._read_analysis_job(second_root, second_id)
        assert second_record["status"] == "cancelled"
        assert second_record["completed_at"] is not None
        assert second_record["error"] is None
        assert second_record["live_publish_status"] == "not_applicable"

        second_status = json.loads(
            get_analysis_status(str(second_root), job_id=second_id)
        )
        assert second_status["status"] == "cancelled"

        with analysis_jobs._analysis_job_lock:
            assert second_id not in analysis_jobs._analysis_tasks
            assert second_id not in analysis_jobs._analysis_requests
            assert str(second_root) not in analysis_jobs._analysis_jobs_by_repo
            assert analysis_jobs._analysis_tasks[first_id] is first_task
            assert first_id in analysis_jobs._analysis_requests
            assert analysis_jobs._analysis_jobs_by_repo[str(first_root)] == first_id

        with analysis_jobs._analysis_lock:
            assert analysis_jobs._analysis_execution_active

        release.set()
        first_task.join(timeout=5)
        assert not first_task.is_alive()

        first_record = analysis_jobs._read_analysis_job(first_root, first_id)
        assert first_record["status"] == "completed"
        assert first_record["error"] is None

        with analysis_jobs._analysis_job_lock:
            assert first_id not in analysis_jobs._analysis_tasks
            assert first_id not in analysis_jobs._analysis_requests
            assert str(first_root) not in analysis_jobs._analysis_jobs_by_repo

        with analysis_jobs._analysis_lock:
            assert not analysis_jobs._analysis_execution_active
    finally:
        release.set()
        for task in tasks:
            task.join(timeout=5)


def test_analysis_execution__exception_releases_execution(monkeypatch):
    monkeypatch.setattr(
        analysis_jobs, "_analysis_shutdown_event", threading.Event()
    )

    with pytest.raises(RuntimeError, match="execution failed"):
        with analysis_jobs._analysis_execution():
            raise RuntimeError("execution failed")

    with analysis_jobs._analysis_lock:
        assert not analysis_jobs._analysis_execution_active

    with analysis_jobs._analysis_execution():
        with analysis_jobs._analysis_lock:
            assert analysis_jobs._analysis_execution_active

    assert not analysis_jobs._analysis_execution_active


def _create_job(
    root: Path,
    job_id_suffix: int,
    *,
    status: str = "completed",
    operation: str = "project",
    target: str | None = None,
    owner_pid: int | None = None,
    created_at: str = "2026-08-26T12:00:00Z",
    started_at: str | None = "2026-08-26T12:00:01Z",
    completed_at: str | None = "2026-08-26T12:00:10Z",
    message: str | None = "Done",
    error: str | None = None,
    live_publish_status: str = "success",
    live_publish_revision: int = 1,
    live_publish_warning: str | None = None,
    mtime_ns: int | None = None,
) -> dict:
    job_id = f"{job_id_suffix:032x}"
    effective_owner_pid = os.getpid() if owner_pid is None else owner_pid
    payload = {
        "job_id": job_id,
        "operation": operation,
        "repo_path": str(root),
        "target": target,
        "status": status,
        "created_at": created_at,
        "started_at": started_at,
        "completed_at": completed_at,
        "updated_at": completed_at or created_at,
        "message": message,
        "error": error,
        "live_publish_status": live_publish_status,
        "live_publish_revision": live_publish_revision,
        "live_publish_warning": live_publish_warning,
        "owner_pid": effective_owner_pid,
    }
    analysis_jobs._write_analysis_job(root, payload)

    job_file = analysis_jobs._job_path(root, job_id)
    if mtime_ns is not None:
        os.utime(job_file, ns=(mtime_ns, mtime_ns))

    return payload


def _pending_publication_job(root: Path, suffix: int = 980) -> dict:
    from contextor.core.live_state.publication_receipt import committed_publication_key

    job = _create_job(
        root,
        suffix,
        live_publish_status="pending_verification",
        live_publish_revision=None,
    )
    job.update({
        "live_publish_job_id": None,
        "live_publish_idempotency_key": committed_publication_key(
            "repo-id", "sid", 7
        ),
        "live_publish_service_instance_id": "service",
        "live_publish_process_start_identity": "process",
        "live_publish_expected_state_id": "sid",
        "live_publish_expected_revision": 7,
    })
    analysis_jobs._write_analysis_job(root, job)
    return job


def _patch_reconciliation_diagnostics(monkeypatch) -> None:
    import contextor.mcp.tools.get_analysis_status as status_module

    monkeypatch.setattr(status_module, "diagnostics_summary", lambda _root: {})
    monkeypatch.setattr(
        status_module,
        "diagnostics_summary_for_completed_job",
        lambda _summary, _job: {"attention_required": False},
    )


def _status_response(root: Path, job: dict) -> dict:
    return json.loads(get_analysis_status(str(root), job_id=job["job_id"]))


def _r3_reconcile(
    tmp_path, monkeypatch, *,
    authority_sequence, receipt_state="completed", response=None,
    durable_job_id="mu-exact", lookup_job_id="mu-exact",
):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module

    _patch_reconciliation_diagnostics(monkeypatch)
    job = _pending_publication_job(tmp_path)
    job["live_publish_job_id"] = durable_job_id
    analysis_jobs._write_analysis_job(tmp_path, job)
    calls = []
    replies = iter(authority_sequence)
    expected_authority = {
        "status": "ok", "service_instance_id": "service",
        "process_start_identity": "process", "repo_id": "repo-id",
    }

    class Client:
        endpoint = SimpleNamespace(
            service_instance_id="service", process_start_identity="process"
        )

        def authority_status(self):
            calls.append("authority")
            reply = next(replies)
            if isinstance(reply, BaseException):
                raise reply
            return expected_authority if reply == "same" else reply

        def lookup_committed_publish(self, **kwargs):
            calls.append("lookup")
            assert kwargs == {
                "idempotency_key": job["live_publish_idempotency_key"],
                "state_id": "sid", "revision": 7,
            }
            return {
                "status": "ok", "job_id": lookup_job_id,
                "requested_state_id": "sid", "requested_revision": 7,
            }

        def mutation_status(self, mutation_job_id):
            calls.append("mutation")
            assert mutation_job_id == "mu-exact"
            return {
                "status": "ok", "job_id": mutation_job_id,
                "requested_state_id": "sid", "requested_revision": 7,
                "state": receipt_state,
                "response": response if response is not None else {
                    "status": "ok", "revision": 7,
                },
            }

        def submit_committed_publish(self, **kwargs):
            raise AssertionError("read-only reconciliation must not publish")

    monkeypatch.setattr(
        live_state_module, "connect",
        lambda _root, *, reconcile_missing_endpoint_binding=False: Client(),
    )
    result = _status_response(tmp_path, job)
    stored = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    return job, result, stored, calls


def _r3_assert_identity_preserved(job, stored):
    assert stored["live_publish_idempotency_key"] == job["live_publish_idempotency_key"]
    assert stored["live_publish_service_instance_id"] == "service"
    assert stored["live_publish_process_start_identity"] == "process"
    assert stored["live_publish_expected_state_id"] == "sid"
    assert stored["live_publish_expected_revision"] == 7


def test_r3_t01_matching_final_authority_allows_success(tmp_path, monkeypatch):
    job, result, stored, calls = _r3_reconcile(
        tmp_path, monkeypatch, authority_sequence=["same", "same"]
    )
    assert calls == ["authority", "mutation", "authority"]
    assert result["live_publish_status"] == stored["live_publish_status"] == "success"
    assert result["live_publish_revision"] == stored["live_publish_revision"] == 7
    _r3_assert_identity_preserved(job, stored)


def test_r3_t02_final_service_replacement_fences_success(tmp_path, monkeypatch):
    replacement = {
        "status": "ok", "service_instance_id": "other",
        "process_start_identity": "process",
    }
    job, result, stored, calls = _r3_reconcile(
        tmp_path, monkeypatch, authority_sequence=["same", replacement]
    )
    assert calls == ["authority", "mutation", "authority"]
    assert result["live_publish_status"] == "unverified_authority_changed"
    assert result["live_publish_revision"] is None
    assert stored["live_publish_status"] == "pending_verification"
    assert stored["live_publish_revision"] is None
    _r3_assert_identity_preserved(job, stored)


def test_r3_t03_final_process_replacement_fences_success(tmp_path, monkeypatch):
    replacement = {
        "status": "ok", "service_instance_id": "service",
        "process_start_identity": "other",
    }
    job, result, stored, calls = _r3_reconcile(
        tmp_path, monkeypatch, authority_sequence=["same", replacement]
    )
    assert calls == ["authority", "mutation", "authority"]
    assert result["live_publish_status"] == "unverified_authority_changed"
    assert result["live_publish_revision"] is None
    assert stored["live_publish_status"] == "pending_verification"
    assert stored["live_publish_revision"] is None
    _r3_assert_identity_preserved(job, stored)


def test_r3_t04_final_authority_timeout_stays_pending(tmp_path, monkeypatch):
    job, result, stored, calls = _r3_reconcile(
        tmp_path, monkeypatch, authority_sequence=["same", TimeoutError("timeout")]
    )
    assert calls == ["authority", "mutation", "authority"]
    assert result["live_publish_status"] == stored["live_publish_status"] == "pending_verification"
    assert result["live_publish_revision"] is None
    assert stored["live_publish_revision"] is None
    _r3_assert_identity_preserved(job, stored)


@pytest.mark.parametrize("final_authority", [
    None, "malformed", {"status": "ok", "service_instance_id": "service"},
    {"status": "unavailable"},
], ids=["none", "malformed", "missing-identity", "not-ok"])
def test_r3_t05_unknown_final_authority_stays_pending(
    tmp_path, monkeypatch, final_authority
):
    job, result, stored, calls = _r3_reconcile(
        tmp_path, monkeypatch, authority_sequence=["same", final_authority]
    )
    assert calls == ["authority", "mutation", "authority"]
    assert result["live_publish_status"] == stored["live_publish_status"] == "pending_verification"
    assert result["live_publish_revision"] is None
    assert stored["live_publish_revision"] is None
    _r3_assert_identity_preserved(job, stored)


@pytest.mark.parametrize("receipt_state,response,expected", [
    ("failed", None, "failed"),
    ("completed", {"status": "ok", "revision": 7, "resync_required": True}, "recovery_required"),
])
@pytest.mark.parametrize("final_authority,accepted", [
    ("same", True),
    ({"status": "ok", "service_instance_id": "other",
      "process_start_identity": "process"}, False),
    (None, False),
])
def test_r3_t06_other_terminal_states_require_final_authority(
    tmp_path, monkeypatch, receipt_state, response, expected, final_authority, accepted
):
    job, result, stored, calls = _r3_reconcile(
        tmp_path, monkeypatch, authority_sequence=["same", final_authority],
        receipt_state=receipt_state, response=response,
    )
    assert calls == ["authority", "mutation", "authority"]
    if accepted:
        assert result["live_publish_status"] == stored["live_publish_status"] == expected
    else:
        assert result["live_publish_status"] == (
            "pending_verification" if final_authority is None
            else "unverified_authority_changed"
        )
        assert stored["live_publish_status"] == "pending_verification"
        assert stored["live_publish_revision"] is None
    _r3_assert_identity_preserved(job, stored)


def test_r3_t07_empty_durable_job_id_recovers_by_lookup(tmp_path, monkeypatch):
    job, result, stored, calls = _r3_reconcile(
        tmp_path, monkeypatch, authority_sequence=["same", "same"], durable_job_id=""
    )
    assert calls == ["authority", "lookup", "mutation", "authority"]
    assert result["live_publish_status"] == stored["live_publish_status"] == "success"
    assert result["live_publish_job_id"] == stored["live_publish_job_id"] == "mu-exact"
    _r3_assert_identity_preserved(job, stored)


def test_r3_t08_whitespace_durable_job_id_recovers_by_lookup(tmp_path, monkeypatch):
    job, result, stored, calls = _r3_reconcile(
        tmp_path, monkeypatch, authority_sequence=["same", "same"], durable_job_id="  "
    )
    assert calls == ["authority", "lookup", "mutation", "authority"]
    assert result["live_publish_status"] == stored["live_publish_status"] == "success"
    assert result["live_publish_job_id"] == stored["live_publish_job_id"] == "mu-exact"
    _r3_assert_identity_preserved(job, stored)


@pytest.mark.parametrize("lookup_job_id", ["", "  "], ids=["empty", "whitespace"])
def test_r3_t09_invalid_lookup_job_id_is_not_persisted(
    tmp_path, monkeypatch, lookup_job_id
):
    job, result, stored, calls = _r3_reconcile(
        tmp_path, monkeypatch, authority_sequence=["same"],
        durable_job_id="", lookup_job_id=lookup_job_id,
    )
    assert calls == ["authority", "lookup"]
    assert result["live_publish_status"] == stored["live_publish_status"] == "pending_verification"
    assert result["live_publish_job_id"] == stored["live_publish_job_id"] == ""
    _r3_assert_identity_preserved(job, stored)


def test_r3_t10_later_read_only_recovery_after_final_timeout(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module

    _patch_reconciliation_diagnostics(monkeypatch)
    job = _pending_publication_job(tmp_path)
    job["live_publish_job_id"] = "mu-exact"
    analysis_jobs._write_analysis_job(tmp_path, job)
    calls = []
    replies = iter(["same", TimeoutError("timeout"), "same", "same"])

    class Client:
        endpoint = SimpleNamespace(
            service_instance_id="service", process_start_identity="process"
        )

        def authority_status(self):
            calls.append("authority")
            reply = next(replies)
            if isinstance(reply, BaseException):
                raise reply
            return {
                "status": "ok", "service_instance_id": "service",
                "process_start_identity": "process", "repo_id": "repo-id",
            }

        def mutation_status(self, mutation_job_id):
            calls.append("mutation")
            assert mutation_job_id == "mu-exact"
            return {
                "status": "ok", "job_id": mutation_job_id, "state": "completed",
                "requested_state_id": "sid", "requested_revision": 7,
                "response": {"status": "ok", "revision": 7},
            }

        def submit_committed_publish(self, **kwargs):
            raise AssertionError("status must never publish")

        def lookup_committed_publish(self, **kwargs):
            raise AssertionError("valid durable job ID needs no lookup")

    monkeypatch.setattr(
        live_state_module, "connect",
        lambda _root, *, reconcile_missing_endpoint_binding=False: Client(),
    )
    first = _status_response(tmp_path, job)
    first_stored = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    assert first["live_publish_status"] == first_stored["live_publish_status"] == "pending_verification"
    assert first["live_publish_revision"] is None
    _r3_assert_identity_preserved(job, first_stored)

    second = _status_response(tmp_path, job)
    stored = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    assert calls == ["authority", "mutation", "authority", "authority", "mutation", "authority"]
    assert second["live_publish_status"] == stored["live_publish_status"] == "success"
    assert second["live_publish_revision"] == stored["live_publish_revision"] == 7
    _r3_assert_identity_preserved(job, stored)


@pytest.mark.parametrize(
    "authority_result",
    [
        TimeoutError("authority timeout"),
        ConnectionError("authority transport failed"),
        None,
        {"status": "unavailable"},
        {"status": "error", "error": "authority_unavailable"},
    ],
    ids=["timeout", "transport-error", "non-object", "unavailable", "error-status"],
)
def test_authority_status_uncertainty_retains_pending_without_lookup(
    tmp_path, monkeypatch, authority_result
):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module

    _patch_reconciliation_diagnostics(monkeypatch)
    job = _pending_publication_job(tmp_path)
    calls = []

    class Client:
        endpoint = SimpleNamespace(
            service_instance_id="service", process_start_identity="process"
        )

        def authority_status(self):
            if isinstance(authority_result, BaseException):
                raise authority_result
            return authority_result

        def lookup_committed_publish(self, **kwargs):
            calls.append(("lookup", kwargs))
            raise AssertionError("uncertain authority must not trigger lookup")

        def mutation_status(self, job_id):
            calls.append(("status", job_id))
            raise AssertionError("uncertain authority must not trigger status")

    monkeypatch.setattr(
        live_state_module,
        "connect",
        lambda _root, *, reconcile_missing_endpoint_binding=True: Client(),
    )

    result = _status_response(tmp_path, job)
    stored = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    assert result["live_publish_status"] == "pending_verification"
    assert stored["live_publish_status"] == "pending_verification"
    assert stored["live_publish_job_id"] is None
    assert calls == []


def test_missing_client_retains_pending_without_mutation_lookup(tmp_path, monkeypatch):
    import contextor.core.live_state as live_state_module

    _patch_reconciliation_diagnostics(monkeypatch)
    job = _pending_publication_job(tmp_path)
    connect_calls = []

    def connect(_root, *, reconcile_missing_endpoint_binding=True):
        connect_calls.append(reconcile_missing_endpoint_binding)
        return None

    monkeypatch.setattr(live_state_module, "connect", connect)
    result = _status_response(tmp_path, job)
    stored = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    assert connect_calls == [False]
    assert result["live_publish_status"] == "pending_verification"
    assert stored["live_publish_status"] == "pending_verification"
    assert stored["live_publish_job_id"] is None


def test_missing_authority_identity_is_uncertain_not_replacement(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module

    _patch_reconciliation_diagnostics(monkeypatch)
    job = _pending_publication_job(tmp_path)
    lookup_calls = []

    class Client:
        endpoint = SimpleNamespace(
            service_instance_id="service", process_start_identity="process"
        )

        def authority_status(self):
            return {"status": "ok", "repo_id": "repo-id"}

        def lookup_committed_publish(self, **kwargs):
            lookup_calls.append(kwargs)

    monkeypatch.setattr(
        live_state_module,
        "connect",
        lambda _root, *, reconcile_missing_endpoint_binding=True: Client(),
    )
    result = _status_response(tmp_path, job)
    assert result["live_publish_status"] == "pending_verification"
    assert lookup_calls == []


def test_explicit_authority_service_mismatch_is_unverified(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module

    _patch_reconciliation_diagnostics(monkeypatch)
    job = _pending_publication_job(tmp_path)
    lookup_calls = []

    class Client:
        endpoint = SimpleNamespace(
            service_instance_id="service", process_start_identity="process"
        )

        def authority_status(self):
            return {
                "status": "ok",
                "service_instance_id": "replacement",
                "process_start_identity": "process",
                "repo_id": "repo-id",
            }

        def lookup_committed_publish(self, **kwargs):
            lookup_calls.append(kwargs)

    monkeypatch.setattr(
        live_state_module,
        "connect",
        lambda _root, *, reconcile_missing_endpoint_binding=True: Client(),
    )
    result = _status_response(tmp_path, job)
    assert result["live_publish_status"] == "unverified_authority_changed"
    assert lookup_calls == []


@pytest.mark.parametrize(
    "lookup_result",
    [
        {"status": "ok", "job_id": "mu-bad", "requested_state_id": "other",
         "requested_revision": 7},
        {"status": "ok", "job_id": "mu-bad", "requested_state_id": "sid",
         "requested_revision": 8},
        {"status": "ok", "job_id": "mu-bad", "requested_state_id": "sid",
         "requested_revision": True},
    ],
    ids=["wrong-state-id", "wrong-revision", "boolean-revision"],
)
def test_invalid_lookup_identity_is_not_persisted(
    tmp_path, monkeypatch, lookup_result
):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module

    _patch_reconciliation_diagnostics(monkeypatch)
    job = _pending_publication_job(tmp_path)
    calls = []

    class Client:
        endpoint = SimpleNamespace(
            service_instance_id="service", process_start_identity="process"
        )

        def authority_status(self):
            return {
                "status": "ok",
                "service_instance_id": "service",
                "process_start_identity": "process",
                "repo_id": "repo-id",
            }

        def lookup_committed_publish(self, **kwargs):
            calls.append(("lookup", kwargs))
            return lookup_result

        def mutation_status(self, mutation_job_id):
            calls.append(("status", mutation_job_id))
            raise AssertionError("invalid lookup must not reach mutation status")

        def submit_committed_publish(self, **kwargs):
            calls.append(("submit", kwargs))
            raise AssertionError("status recovery must never submit")

        def publish(self, **kwargs):
            calls.append(("publish", kwargs))
            raise AssertionError("status recovery must never publish")

        def update_file(self, **kwargs):
            calls.append(("update_file", kwargs))
            raise AssertionError("status recovery must never update_file")

        def analyze_project(self, **kwargs):
            calls.append(("full", kwargs))
            raise AssertionError("status recovery must never run FULL")

    monkeypatch.setattr(
        live_state_module,
        "connect",
        lambda _root, *, reconcile_missing_endpoint_binding=True: Client(),
    )
    result = _status_response(tmp_path, job)
    stored = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    assert result["live_publish_status"] == "pending_verification"
    assert result["live_publish_job_id"] is None
    assert stored["live_publish_status"] == "pending_verification"
    assert stored["live_publish_job_id"] is None
    assert stored["live_publish_idempotency_key"] == job[
        "live_publish_idempotency_key"
    ]
    assert [name for name, _ in calls] == ["lookup"]


def test_invalid_lookup_then_valid_lookup_recovers_original_publication(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module

    _patch_reconciliation_diagnostics(monkeypatch)
    job = _pending_publication_job(tmp_path)
    calls = []

    class Client:
        endpoint = SimpleNamespace(
            service_instance_id="service", process_start_identity="process"
        )

        def authority_status(self):
            return {
                "status": "ok",
                "service_instance_id": "service",
                "process_start_identity": "process",
                "repo_id": "repo-id",
            }

        def lookup_committed_publish(self, **kwargs):
            calls.append(("lookup", kwargs))
            if sum(name == "lookup" for name, _ in calls) == 1:
                return {
                    "status": "ok", "job_id": "mu-wrong",
                    "requested_state_id": "other", "requested_revision": 7,
                }
            return {
                "status": "ok", "job_id": "mu-exact",
                "requested_state_id": "sid", "requested_revision": 7,
            }

        def mutation_status(self, mutation_job_id):
            calls.append(("status", mutation_job_id))
            return {
                "status": "ok", "job_id": mutation_job_id, "state": "completed",
                "requested_state_id": "sid", "requested_revision": 7,
                "response": {"status": "ok", "revision": 7},
            }

        def submit_committed_publish(self, **kwargs):
            raise AssertionError("recovery retry must never submit")

        def publish(self, **kwargs):
            raise AssertionError("recovery retry must never publish")

        def update_file(self, **kwargs):
            raise AssertionError("recovery retry must never update_file")

        def analyze_project(self, **kwargs):
            raise AssertionError("recovery retry must never run FULL")

    connect_flags = []

    def connect(_root, *, reconcile_missing_endpoint_binding=True):
        connect_flags.append(reconcile_missing_endpoint_binding)
        return Client()

    monkeypatch.setattr(live_state_module, "connect", connect)
    first = _status_response(tmp_path, job)
    after_invalid = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    assert first["live_publish_status"] == "pending_verification"
    assert after_invalid["live_publish_job_id"] is None
    assert after_invalid["live_publish_idempotency_key"] == job[
        "live_publish_idempotency_key"
    ]

    second = _status_response(tmp_path, job)
    stored = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    assert second["live_publish_status"] == "success"
    assert second["live_publish_job_id"] == "mu-exact"
    assert stored["live_publish_status"] == "success"
    assert stored["live_publish_job_id"] == "mu-exact"
    assert [name for name, _ in calls] == ["lookup", "lookup", "status"]
    assert connect_flags == [False, False]


def test_pending_publication_reconciles_only_exact_job_on_same_authority(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module

    root = tmp_path
    job = _create_job(root, 990, live_publish_status="pending_verification",
                      live_publish_revision=None)
    job.update({
        "live_publish_job_id": "mu-exact",
        "live_publish_service_instance_id": "service",
        "live_publish_process_start_identity": "process",
        "live_publish_expected_state_id": "sid",
        "live_publish_expected_revision": 7,
    })
    analysis_jobs._write_analysis_job(root, job)
    calls = []

    class Client:
        endpoint = SimpleNamespace(service_instance_id="replacement",
                                   process_start_identity="process")

        def authority_status(self):
            return {"status": "ok", "service_instance_id": self.endpoint.service_instance_id,
                    "process_start_identity": self.endpoint.process_start_identity,
                    "repo_id": "repo-id"}

        def mutation_status(self, job_id):
            calls.append(job_id)
            return {"status": "ok", "job_id": job_id, "state": "completed",
                    "requested_state_id": "sid", "requested_revision": 7,
                    "response": {"status": "ok", "revision": 7}}

    def connect(_root, *, reconcile_missing_endpoint_binding=True):
        if reconcile_missing_endpoint_binding:
            return None
        return Client()

    monkeypatch.setattr(live_state_module, "connect", connect)
    result = json.loads(get_analysis_status(str(root), job_id=job["job_id"]))
    assert result["live_publish_status"] == "unverified_authority_changed"
    assert result["live_publish_revision"] is None
    assert calls == []
    assert analysis_jobs._read_analysis_job(root, job["job_id"])["live_publish_status"] == "pending_verification"

    Client.endpoint.service_instance_id = "service"
    result = json.loads(get_analysis_status(str(root), job_id=job["job_id"]))
    assert result["live_publish_status"] == "success"
    assert result["live_publish_revision"] == 7
    assert calls == ["mu-exact"]
    assert analysis_jobs._read_analysis_job(root, job["job_id"])["live_publish_status"] == "success"


def test_pending_publication_without_job_id_recovers_by_canonical_key_read_only(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module
    from contextor.core.live_state.publication_receipt import committed_publication_key

    root = tmp_path
    import contextor.mcp.tools.get_analysis_status as status_module
    monkeypatch.setattr(status_module, "diagnostics_summary", lambda _root: {})
    monkeypatch.setattr(status_module, "diagnostics_summary_for_completed_job",
                        lambda _summary, _job: {"attention_required": False})
    job = _create_job(root, 991, live_publish_status="pending_verification",
                      live_publish_revision=None)
    key = committed_publication_key("repo-id", "sid", 7)
    job.update({
        "live_publish_job_id": None,
        "live_publish_idempotency_key": key,
        "live_publish_service_instance_id": "service",
        "live_publish_process_start_identity": "process",
        "live_publish_expected_state_id": "sid",
        "live_publish_expected_revision": 7,
    })
    analysis_jobs._write_analysis_job(root, job)
    calls = []

    class Client:
        endpoint = SimpleNamespace(service_instance_id="service",
                                   process_start_identity="process")

        def authority_status(self):
            return {"status": "ok", "service_instance_id": "service",
                    "process_start_identity": "process", "repo_id": "repo-id"}

        def lookup_committed_publish(self, *, idempotency_key, state_id, revision):
            calls.append(("lookup", idempotency_key, state_id, revision))
            return {"status": "ok", "job_id": "mu-recovered", "state": "completed",
                    "requested_state_id": "sid", "requested_revision": 7,
                    "response": {"status": "ok", "revision": 7}}

        def mutation_status(self, recovered_job_id):
            calls.append(("status", recovered_job_id))
            return {"status": "ok", "job_id": recovered_job_id, "state": "completed",
                    "requested_state_id": "sid", "requested_revision": 7,
                    "response": {"status": "ok", "revision": 7}}

    def connect(_root, *, reconcile_missing_endpoint_binding=True):
        assert reconcile_missing_endpoint_binding is False
        return Client()

    monkeypatch.setattr(live_state_module, "connect", connect)
    result = json.loads(get_analysis_status(str(root), job_id=job["job_id"]))
    assert calls == [("lookup", key, "sid", 7), ("status", "mu-recovered")]
    assert result["live_publish_status"] == "success"
    assert result["live_publish_job_id"] == "mu-recovered"
    stored = analysis_jobs._read_analysis_job(root, job["job_id"])
    assert stored["live_publish_job_id"] == "mu-recovered"
    assert stored["live_publish_idempotency_key"] == key


def test_pending_publication_missing_or_replaced_authority_stays_unverified(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module
    from contextor.core.live_state.publication_receipt import committed_publication_key

    root = tmp_path
    import contextor.mcp.tools.get_analysis_status as status_module
    monkeypatch.setattr(status_module, "diagnostics_summary", lambda _root: {})
    monkeypatch.setattr(status_module, "diagnostics_summary_for_completed_job",
                        lambda _summary, _job: {"attention_required": False})
    job = _create_job(root, 992, live_publish_status="pending_verification",
                      live_publish_revision=None)
    job.update({
        "live_publish_job_id": None,
        "live_publish_idempotency_key": committed_publication_key("repo-id", "sid", 7),
        "live_publish_service_instance_id": "service",
        "live_publish_process_start_identity": "process",
        "live_publish_expected_state_id": "sid",
        "live_publish_expected_revision": 7,
    })
    analysis_jobs._write_analysis_job(root, job)
    lookup_calls = []

    class Client:
        endpoint = SimpleNamespace(service_instance_id="replacement",
                                   process_start_identity="process")

        def authority_status(self):
            return {"status": "ok", "service_instance_id": "replacement",
                    "process_start_identity": "process", "repo_id": "repo-id"}

        def lookup_committed_publish(self, **kwargs):
            lookup_calls.append(kwargs)
            return {"status": "error", "error": "unknown_publication_job"}

    monkeypatch.setattr(
        live_state_module, "connect",
        lambda _root, *, reconcile_missing_endpoint_binding=False: Client(),
    )
    result = json.loads(get_analysis_status(str(root), job_id=job["job_id"]))
    assert result["live_publish_status"] == "unverified_authority_changed"
    assert result["live_publish_revision"] is None
    assert lookup_calls == []
    assert analysis_jobs._read_analysis_job(root, job["job_id"])["live_publish_status"] == "pending_verification"


def test_pending_publication_unknown_key_lookup_remains_pending(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module
    from contextor.core.live_state.publication_receipt import committed_publication_key

    root = tmp_path
    import contextor.mcp.tools.get_analysis_status as status_module
    monkeypatch.setattr(status_module, "diagnostics_summary", lambda _root: {})
    monkeypatch.setattr(status_module, "diagnostics_summary_for_completed_job",
                        lambda _summary, _job: {"attention_required": False})
    job = _create_job(root, 993, live_publish_status="pending_verification",
                      live_publish_revision=None)
    job.update({
        "live_publish_job_id": None,
        "live_publish_idempotency_key": committed_publication_key("repo-id", "sid", 7),
        "live_publish_service_instance_id": "service",
        "live_publish_process_start_identity": "process",
        "live_publish_expected_state_id": "sid",
        "live_publish_expected_revision": 7,
    })
    analysis_jobs._write_analysis_job(root, job)

    class Client:
        endpoint = SimpleNamespace(service_instance_id="service",
                                   process_start_identity="process")

        def authority_status(self):
            return {"status": "ok", "service_instance_id": "service",
                    "process_start_identity": "process", "repo_id": "repo-id"}

        def lookup_committed_publish(self, **kwargs):
            return {"status": "error", "error": "unknown_publication_job"}

    monkeypatch.setattr(
        live_state_module, "connect",
        lambda _root, *, reconcile_missing_endpoint_binding=False: Client(),
    )
    result = json.loads(get_analysis_status(str(root), job_id=job["job_id"]))
    assert result["live_publish_status"] == "pending_verification"
    assert result["live_publish_job_id"] is None
    assert result["live_publish_revision"] is None
    stored = analysis_jobs._read_analysis_job(root, job["job_id"])
    assert stored["live_publish_status"] == "pending_verification"
    assert stored["live_publish_job_id"] is None


def test_running_publication_recovery_persists_job_id_and_stays_pending(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import contextor.core.live_state as live_state_module
    import contextor.mcp.tools.get_analysis_status as status_module
    from contextor.core.live_state.publication_receipt import committed_publication_key

    root = tmp_path
    monkeypatch.setattr(status_module, "diagnostics_summary", lambda _root: {})
    monkeypatch.setattr(status_module, "diagnostics_summary_for_completed_job",
                        lambda _summary, _job: {"attention_required": False})
    job = _create_job(root, 994, live_publish_status="pending_verification",
                      live_publish_revision=None)
    job.update({
        "live_publish_job_id": None,
        "live_publish_idempotency_key": committed_publication_key("repo-id", "sid", 7),
        "live_publish_service_instance_id": "service",
        "live_publish_process_start_identity": "process",
        "live_publish_expected_state_id": "sid",
        "live_publish_expected_revision": 7,
    })
    analysis_jobs._write_analysis_job(root, job)

    class Client:
        endpoint = SimpleNamespace(service_instance_id="service",
                                   process_start_identity="process")

        def authority_status(self):
            return {"status": "ok", "service_instance_id": "service",
                    "process_start_identity": "process", "repo_id": "repo-id"}

        def lookup_committed_publish(self, **kwargs):
            return {"status": "ok", "job_id": "mu-running", "state": "running",
                    "requested_state_id": "sid", "requested_revision": 7}

        def mutation_status(self, mutation_job_id):
            assert mutation_job_id == "mu-running"
            return {"status": "ok", "job_id": mutation_job_id, "state": "running",
                    "requested_state_id": "sid", "requested_revision": 7}

    monkeypatch.setattr(
        live_state_module, "connect",
        lambda _root, *, reconcile_missing_endpoint_binding=False: Client(),
    )
    result = json.loads(get_analysis_status(str(root), job_id=job["job_id"]))
    assert result["live_publish_status"] == "pending_verification"
    assert result["live_publish_job_id"] == "mu-running"
    assert result["live_publish_revision"] is None
    stored = analysis_jobs._read_analysis_job(root, job["job_id"])
    assert stored["live_publish_status"] == "pending_verification"
    assert stored["live_publish_job_id"] == "mu-running"


def test_analysis_status_concurrency__multiple_active_without_job_id_returns_ambiguity(tmp_path, monkeypatch):
    registry = analysis_jobs.mcp_process_registry
    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda pid: registry.ProcessIdentityProbe("alive", None, None),
    )
    root = tmp_path
    foreign_owner = os.getpid() + 100000
    _create_job(root, 1, status="queued", owner_pid=foreign_owner, mtime_ns=1_000_000_000)
    _create_job(root, 2, status="running", owner_pid=foreign_owner, mtime_ns=2_000_000_000)

    raw = get_analysis_status(str(root), job_id=None)
    res = json.loads(raw)

    assert res["status"] == "ambiguous_job"
    assert res["job_id"] is None
    assert res["repo_path"] == str(root)
    assert res["active_job_count"] == 2
    assert len(res["active_jobs"]) == 2
    assert res["truncated"] is False
    assert "Multiple queued/running analysis jobs exist." in res["message"]
    assert "analysis_coverage" not in res


def test_analysis_status_concurrency__explicit_job_id_bypasses_ambiguity(tmp_path, monkeypatch):
    root = tmp_path
    j1 = _create_job(root, 1, status="queued", mtime_ns=1_000_000_000)
    _create_job(root, 2, status="running", mtime_ns=2_000_000_000)

    def fail_if_active_called(*_args, **_kwargs):
        raise AssertionError("_active_analysis_jobs MUST NOT be called when explicit job_id is passed!")

    monkeypatch.setattr(analysis_jobs, "_active_analysis_jobs", fail_if_active_called)
    monkeypatch.setattr(
        analysis_jobs,
        "_is_current_process_analysis_task_active",
        lambda _job_id: True,
    )

    raw = get_analysis_status(str(root), job_id=j1["job_id"])
    res = json.loads(raw)

    assert res["status"] == "queued"
    assert res["job_id"] == j1["job_id"]


def test_analysis_status_concurrency__single_active_is_preferred_over_newer_completed(tmp_path, monkeypatch):
    registry = analysis_jobs.mcp_process_registry
    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda _pid: registry.ProcessIdentityProbe("alive", None, None),
    )
    root = tmp_path
    _create_job(
        root,
        1,
        status="running",
        owner_pid=os.getpid() + 100000,
        mtime_ns=1_000_000_000,
    )
    j2 = _create_job(root, 2, status="completed", mtime_ns=2_000_000_000)

    raw = get_analysis_status(str(root), job_id=None)
    res = json.loads(raw)

    assert res["status"] == "running"
    assert res["job_id"] == "00000000000000000000000000000001"
    assert res["error"] is None


def test_analysis_status_concurrency__zero_active_preserves_latest_terminal(tmp_path):
    root = tmp_path
    _create_job(root, 1, status="failed", mtime_ns=1_000_000_000)
    j2 = _create_job(root, 2, status="completed", mtime_ns=2_000_000_000)

    raw = get_analysis_status(str(root), job_id=None)
    res = json.loads(raw)

    assert res["status"] == "completed"
    assert res["job_id"] == j2["job_id"]


def test_analysis_status_concurrency__single_queued_job_is_preferred_over_terminal_jobs(tmp_path, monkeypatch):
    registry = analysis_jobs.mcp_process_registry
    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda _pid: registry.ProcessIdentityProbe("alive", None, None),
    )
    root = tmp_path
    _create_job(
        root,
        1,
        status="queued",
        owner_pid=os.getpid() + 100000,
        mtime_ns=1_000_000_000,
    )
    _create_job(root, 2, status="failed", mtime_ns=2_000_000_000)
    j3 = _create_job(root, 3, status="completed", mtime_ns=3_000_000_000)

    raw = get_analysis_status(str(root), job_id=None)
    res = json.loads(raw)

    assert res["status"] == "queued"
    assert res["job_id"] == "00000000000000000000000000000001"
    assert res["error"] is None


def test_analysis_status_concurrency__active_candidates_are_deterministic_newest_first(tmp_path, monkeypatch):
    registry = analysis_jobs.mcp_process_registry
    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda pid: registry.ProcessIdentityProbe("alive", None, None),
    )
    root = tmp_path
    foreign_owner = os.getpid() + 100000
    j1 = _create_job(
        root,
        1,
        status="queued",
        owner_pid=foreign_owner,
        mtime_ns=1_000_000_000,
    )
    j2 = _create_job(
        root,
        2,
        status="running",
        owner_pid=foreign_owner,
        mtime_ns=3_000_000_000,
    )
    j3 = _create_job(
        root,
        3,
        status="running",
        owner_pid=foreign_owner,
        mtime_ns=2_000_000_000,
    )

    raw = get_analysis_status(str(root), job_id=None)
    res = json.loads(raw)

    assert res["status"] == "ambiguous_job"
    returned_ids = [item["job_id"] for item in res["active_jobs"]]
    assert returned_ids == [j2["job_id"], j3["job_id"], j1["job_id"]]


def test_analysis_status_concurrency__equal_mtime_uses_job_id_tiebreak(tmp_path, monkeypatch):
    registry = analysis_jobs.mcp_process_registry
    monkeypatch.setattr(
        registry,
        "sys_platform_is_windows",
        lambda: True,
    )
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda _pid: registry.ProcessIdentityProbe("alive", None, None),
    )
    root = tmp_path
    foreign_owner = os.getpid() + 100000
    j1 = _create_job(
        root,
        1,
        status="queued",
        owner_pid=foreign_owner,
        mtime_ns=1_000_000_000,
    )
    j2 = _create_job(
        root,
        2,
        status="running",
        owner_pid=foreign_owner,
        mtime_ns=1_000_000_000,
    )

    raw = get_analysis_status(str(root), job_id=None)
    res = json.loads(raw)

    assert res["status"] == "ambiguous_job"
    returned_ids = [item["job_id"] for item in res["active_jobs"]]
    assert returned_ids == [j1["job_id"], j2["job_id"]]


def test_analysis_status_concurrency__candidate_list_is_bounded_to_five(tmp_path, monkeypatch):
    registry = analysis_jobs.mcp_process_registry
    monkeypatch.setattr(
        registry,
        "sys_platform_is_windows",
        lambda: True,
    )
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda _pid: registry.ProcessIdentityProbe("alive", None, None),
    )
    root = tmp_path
    foreign_owner = os.getpid() + 100000
    for i in range(1, 8):
        _create_job(
            root,
            i,
            status="running",
            owner_pid=foreign_owner,
            mtime_ns=i * 1_000_000_000,
        )

    raw = get_analysis_status(str(root), job_id=None)
    res = json.loads(raw)

    assert res["status"] == "ambiguous_job"
    assert res["active_job_count"] == 7
    assert len(res["active_jobs"]) == 5
    assert res["truncated"] is True
    # Newest first: jobs 7, 6, 5, 4, 3
    assert res["active_jobs"][0]["job_id"] == f"{7:032x}"
    assert res["active_jobs"][4]["job_id"] == f"{3:032x}"


def test_analysis_status_concurrency__ambiguity_response_does_not_mutate_jobs(tmp_path, monkeypatch):
    registry = analysis_jobs.mcp_process_registry
    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda pid: registry.ProcessIdentityProbe("alive", None, None),
    )
    root = tmp_path
    j1 = _create_job(root, 1, status="queued", owner_pid=999999, mtime_ns=1_000_000_000)
    j2 = _create_job(root, 2, status="running", owner_pid=999999, mtime_ns=2_000_000_000)

    before_1 = analysis_jobs._read_analysis_job(root, j1["job_id"])
    before_2 = analysis_jobs._read_analysis_job(root, j2["job_id"])

    raw = get_analysis_status(str(root), job_id=None)
    res = json.loads(raw)
    assert res["status"] == "ambiguous_job"

    after_1 = analysis_jobs._read_analysis_job(root, j1["job_id"])
    after_2 = analysis_jobs._read_analysis_job(root, j2["job_id"])

    assert before_1 == after_1
    assert before_2 == after_2


def test_analysis_status_concurrency__explicit_stale_owner_interruption_is_preserved(tmp_path, monkeypatch):
    registry = analysis_jobs.mcp_process_registry
    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda _pid: registry.ProcessIdentityProbe("dead", None, None),
    )
    root = tmp_path
    stale_pid = os.getpid() + 100000
    j1 = _create_job(root, 1, status="running", owner_pid=stale_pid, mtime_ns=1_000_000_000)

    raw = get_analysis_status(str(root), job_id=j1["job_id"])
    res = json.loads(raw)

    assert res["status"] == "interrupted"
    assert res["error"] == "owner_process_changed"

    persisted = analysis_jobs._read_analysis_job(root, j1["job_id"])
    assert persisted["status"] == "interrupted"
    assert persisted["error"] == "owner_process_changed"


@pytest.mark.parametrize(
    ("owner_state", "expected_status", "expected_error"),
    [
        ("ALIVE_MATCH", "running", None),
        ("UNKNOWN", "running", None),
        ("DEAD", "interrupted", "owner_process_changed"),
        ("IDENTITY_MISMATCH", "interrupted", "owner_process_changed"),
    ],
)
def test_analysis_status__foreign_owner_classification(
    tmp_path, monkeypatch, owner_state, expected_status, expected_error
):
    registry = analysis_jobs.mcp_process_registry
    foreign_pid = os.getpid() + 1
    job = _create_job(
        tmp_path, 201, status="running", owner_pid=foreign_pid,
        completed_at=None, error=None,
    )
    job.update(owner_creation_time=123456789, owner_executable=sys.executable)
    analysis_jobs._write_analysis_job(tmp_path, job)
    before = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    observed = []

    def classify(record):
        observed.append(record)
        return owner_state

    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(registry, "classify_registered_windows_process", classify)

    result = json.loads(get_analysis_status(str(tmp_path), job_id=job["job_id"]))
    assert result["status"] == expected_status
    assert result["error"] == expected_error
    assert observed == [{
        "pid": foreign_pid,
        "creation_time": job["owner_creation_time"],
        "executable": job["owner_executable"],
    }]

    after = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    if expected_status == "running":
        assert after == before
    else:
        assert after["status"] == "interrupted"
        assert after["error"] == expected_error
        assert after["completed_at"] is not None


def test_analysis_status__reconciliation_preserves_newer_terminal_record(
    tmp_path, monkeypatch
):
    registry = analysis_jobs.mcp_process_registry
    job = _create_job(
        tmp_path, 202, status="running", owner_pid=os.getpid() + 1,
        completed_at=None, error=None,
    )

    def classify(record):
        analysis_jobs._write_analysis_job(
            tmp_path,
            {
                **job,
                "status": "completed",
                "completed_at": analysis_jobs._utc_now(),
                "message": "Analysis complete.",
                "error": None,
            },
        )
        return "DEAD"

    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(registry, "classify_registered_windows_process", classify)

    result = json.loads(get_analysis_status(str(tmp_path), job_id=job["job_id"]))
    assert result["status"] == "completed"
    assert result["error"] is None
    persisted = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
    assert persisted["status"] == "completed"
    assert persisted["error"] is None


def test_analysis_status__legacy_foreign_owner_is_not_assumed_dead(
    tmp_path, monkeypatch
):
    registry = analysis_jobs.mcp_process_registry
    job = _create_job(
        tmp_path, 203, status="queued", owner_pid=os.getpid() + 1,
        completed_at=None, error=None,
    )
    before = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])

    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda _pid: registry.ProcessIdentityProbe(
            "alive", sys.executable, 123456789
        ),
    )

    result = json.loads(get_analysis_status(str(tmp_path), job_id=job["job_id"]))
    assert result["status"] == "queued"
    assert result["error"] is None
    assert analysis_jobs._read_analysis_job(tmp_path, job["job_id"]) == before


@pytest.mark.skipif(
    os.name != "nt",
    reason="Requires Windows process creation identity.",
)
def test_analysis_status__real_foreign_owner_lifecycle(tmp_path):
    import queue
    import subprocess

    registry = analysis_jobs.mcp_process_registry

    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import sys; "
                "print('READY', flush=True); "
                "sys.stdin.readline()"
            ),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    ready = queue.Queue()

    def read_ready():
        ready.put(process.stdout.readline())

    reader = threading.Thread(target=read_ready, daemon=True)
    reader.start()

    try:
        assert ready.get(timeout=10).strip() == "READY"
        assert process.poll() is None

        identity = registry.probe_process_identity(process.pid)
        assert identity.state == "alive"
        assert identity.creation_time is not None
        assert identity.image

        job = _create_job(
            tmp_path,
            221,
            status="running",
            owner_pid=process.pid,
            completed_at=None,
            error=None,
        )
        job.update(
            owner_creation_time=identity.creation_time,
            owner_executable=identity.image,
        )
        analysis_jobs._write_analysis_job(tmp_path, job)

        before = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])

        explicit = json.loads(
            get_analysis_status(str(tmp_path), job_id=job["job_id"])
        )
        assert explicit["status"] == "running"
        assert explicit["error"] is None

        implicit = json.loads(get_analysis_status(str(tmp_path)))
        assert implicit["status"] == "running"
        assert implicit["job_id"] == job["job_id"]
        assert analysis_jobs._read_analysis_job(tmp_path, job["job_id"]) == before
        assert process.poll() is None

        process.stdin.write("\n")
        process.stdin.flush()
        assert process.wait(timeout=10) == 0

        explicit = json.loads(
            get_analysis_status(str(tmp_path), job_id=job["job_id"])
        )
        assert explicit["status"] == "interrupted"
        assert explicit["error"] == "owner_process_changed"
        assert explicit["completed_at"] is not None

        persisted = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
        assert persisted["status"] == "interrupted"
        assert persisted["error"] == "owner_process_changed"
        assert persisted["owner_pid"] == process.pid
        assert persisted["owner_creation_time"] == identity.creation_time
        assert persisted["owner_executable"] == identity.image
        assert analysis_jobs._active_analysis_jobs(tmp_path) == []
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

        reader.join(timeout=5)
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                stream.close()


@pytest.mark.parametrize("owner_state", ["DEAD", "IDENTITY_MISMATCH"])
def test_analysis_status__interrupted_owner_does_not_create_ambiguity(
    tmp_path, monkeypatch, owner_state
):
    registry = analysis_jobs.mcp_process_registry
    interrupted_pid = os.getpid() + 1
    active_pid = os.getpid() + 2
    interrupted = _create_job(
        tmp_path, 211, status="running", owner_pid=interrupted_pid,
        completed_at=None, mtime_ns=2_000_000_000,
    )
    active = _create_job(
        tmp_path, 212, status="running", owner_pid=active_pid,
        completed_at=None, mtime_ns=1_000_000_000,
    )
    before = analysis_jobs._read_analysis_job(tmp_path, interrupted["job_id"])

    def classify(record):
        return {
            interrupted_pid: owner_state,
            active_pid: "ALIVE_MATCH",
        }[record["pid"]]

    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(registry, "classify_registered_windows_process", classify)

    result = json.loads(get_analysis_status(str(tmp_path)))
    assert result["status"] == "running"
    assert result["job_id"] == active["job_id"]
    assert analysis_jobs._read_analysis_job(tmp_path, interrupted["job_id"]) == before

    explicit = json.loads(
        get_analysis_status(str(tmp_path), job_id=interrupted["job_id"])
    )
    assert explicit["status"] == "interrupted"
    assert explicit["error"] == "owner_process_changed"
    persisted = analysis_jobs._read_analysis_job(tmp_path, interrupted["job_id"])
    assert persisted["status"] == "interrupted"


def test_analysis_status__dead_owners_do_not_hide_latest_completed(
    tmp_path, monkeypatch
):
    registry = analysis_jobs.mcp_process_registry
    dead_pid = os.getpid() + 1
    first = _create_job(
        tmp_path, 213, status="queued", owner_pid=dead_pid,
        completed_at=None, mtime_ns=1_000_000_000,
    )
    second = _create_job(
        tmp_path, 214, status="running", owner_pid=dead_pid,
        completed_at=None, mtime_ns=2_000_000_000,
    )
    completed = _create_job(
        tmp_path, 215, status="completed", mtime_ns=3_000_000_000
    )
    before = {
        job["job_id"]: analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
        for job in (first, second)
    }

    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda _pid: registry.ProcessIdentityProbe("dead", None, None),
    )

    result = json.loads(get_analysis_status(str(tmp_path)))
    assert result["status"] == "completed"
    assert result["job_id"] == completed["job_id"]
    for job_id, record in before.items():
        assert analysis_jobs._read_analysis_job(tmp_path, job_id) == record


def test_analysis_status__unknown_owner_remains_ambiguity_candidate(
    tmp_path, monkeypatch
):
    registry = analysis_jobs.mcp_process_registry
    unknown_pid = os.getpid() + 1
    active_pid = os.getpid() + 2
    unknown = _create_job(
        tmp_path, 216, status="queued", owner_pid=unknown_pid,
        completed_at=None, mtime_ns=1_000_000_000,
    )
    active = _create_job(
        tmp_path, 217, status="running", owner_pid=active_pid,
        completed_at=None, mtime_ns=2_000_000_000,
    )
    before = {
        job["job_id"]: analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
        for job in (unknown, active)
    }

    def classify(record):
        return {
            unknown_pid: "UNKNOWN",
            active_pid: "ALIVE_MATCH",
        }[record["pid"]]

    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(registry, "classify_registered_windows_process", classify)

    result = json.loads(get_analysis_status(str(tmp_path)))
    assert result["status"] == "ambiguous_job"
    assert result["active_job_count"] == 2
    assert {item["job_id"] for item in result["active_jobs"]} == {
        unknown["job_id"], active["job_id"]
    }
    for job_id, record in before.items():
        assert analysis_jobs._read_analysis_job(tmp_path, job_id) == record


def test_analysis_status_concurrency__no_jobs_still_returns_not_found(tmp_path):
    root = tmp_path
    raw = get_analysis_status(str(root), job_id=None)
    res = json.loads(raw)

    assert res["status"] == "not_found"
    assert res["job_id"] is None
    assert res["repo_path"] == str(root)


def test_analysis_status_concurrency__runtime_description_is_index_backed():
    tool = mcp_server.mcp._tool_manager._tools["get_analysis_status"]
    index = documentation.load_documentation_index()
    entry = next(
        item for item in index["tools"]
        if item["tool"] == "get_analysis_status"
    )

    assert tool.description == entry["short_description"]
    assert tool.fn.__doc__ is None

    description = tool.description.lower()
    assert "explicit job_id" in description
    assert "multiple" in description
    assert "queued/running" in description
    assert "ambiguous_job" in description


def test_analysis_job_write__retries_permission_error_only_on_replace(
    tmp_path, monkeypatch
):
    real_replace = analysis_jobs.os.replace
    replace_calls = []
    sleep_calls = []

    def flaky_replace(source, target):
        replace_calls.append((source, target))
        if len(replace_calls) < 3:
            raise PermissionError("replace temporarily blocked")
        real_replace(source, target)

    monkeypatch.setattr(analysis_jobs.os, "replace", flaky_replace)
    monkeypatch.setattr(analysis_jobs.time, "sleep", sleep_calls.append)

    job_id = f"{101:032x}"
    analysis_jobs._write_analysis_job(
        tmp_path,
        {"job_id": job_id, "status": "queued"},
    )

    assert len(replace_calls) == 3
    assert sleep_calls == [
        analysis_jobs._ANALYSIS_JOB_REPLACE_RETRY_SECONDS,
        analysis_jobs._ANALYSIS_JOB_REPLACE_RETRY_SECONDS,
    ]
    persisted = analysis_jobs._read_analysis_job(tmp_path, job_id)
    assert persisted is not None
    assert persisted["status"] == "queued"


def test_analysis_job_write__does_not_retry_generic_oserror(
    tmp_path, monkeypatch
):
    replace_calls = []
    sleep_calls = []

    def failing_replace(source, target):
        replace_calls.append((source, target))
        raise OSError("replace failed")

    monkeypatch.setattr(analysis_jobs.os, "replace", failing_replace)
    monkeypatch.setattr(analysis_jobs.time, "sleep", sleep_calls.append)

    with pytest.raises(OSError, match="replace failed"):
        analysis_jobs._write_analysis_job(
            tmp_path,
            {"job_id": f"{102:032x}", "status": "queued"},
        )

    assert len(replace_calls) == 1
    assert sleep_calls == []


def test_analysis_job_execution__progress_persistence_failure_does_not_abort(
    tmp_path, monkeypatch, capsys
):
    job = _create_job(
        tmp_path,
        103,
        status="queued",
        operation="layer",
        started_at=None,
        completed_at=None,
        live_publish_status="not_applicable",
        live_publish_revision=None,
    )
    writes = []

    async def fake_worker(
        operation,
        root,
        target=None,
        exclude_paths=None,
        log=None,
    ):
        assert operation == "layer"
        assert log is not None
        log("progress")
        return {}

    def flaky_write(root, payload):
        writes.append(dict(payload))
        if payload.get("message") == "progress":
            raise OSError("progress persistence failed")

    monkeypatch.setattr(analysis_jobs, "_run_analysis_worker", fake_worker)
    monkeypatch.setattr(analysis_jobs, "_write_analysis_job", flaky_write)

    asyncio.run(
        analysis_jobs._execute_analysis_job(
            tmp_path,
            job,
            None,
            None,
        )
    )

    assert any(item.get("status") == "completed" for item in writes)
    stderr = capsys.readouterr().err
    assert "[analysis-job-persistence] phase=progress" in stderr
    assert "progress persistence failed" in stderr


def test_analysis_job_execution__primary_failure_survives_failed_persistence(
    tmp_path, monkeypatch, capsys
):
    job = _create_job(
        tmp_path,
        104,
        status="queued",
        operation="layer",
        started_at=None,
        completed_at=None,
        live_publish_status="not_applicable",
        live_publish_revision=None,
    )
    job_id = job["job_id"]
    writes = []

    async def failing_worker(*args, **kwargs):
        raise ValueError("primary boom")

    def flaky_write(root, payload):
        writes.append(dict(payload))
        if payload.get("status") == "failed":
            raise OSError("secondary persistence boom")

    monkeypatch.setattr(analysis_jobs, "_run_analysis_worker", failing_worker)
    monkeypatch.setattr(analysis_jobs, "_write_analysis_job", flaky_write)
    monkeypatch.setitem(analysis_jobs._analysis_tasks, job_id, object())
    monkeypatch.setitem(
        analysis_jobs._analysis_jobs_by_repo,
        str(tmp_path),
        job_id,
    )

    asyncio.run(
        analysis_jobs._execute_analysis_job(
            tmp_path,
            job,
            None,
            None,
        )
    )

    failed_payloads = [
        item for item in writes if item.get("status") == "failed"
    ]
    assert len(failed_payloads) == 1
    assert failed_payloads[0]["error"] == "ValueError: primary boom"
    assert job_id not in analysis_jobs._analysis_tasks
    assert str(tmp_path) not in analysis_jobs._analysis_jobs_by_repo

    stderr = capsys.readouterr().err
    assert "[analysis-job-persistence] phase=failed" in stderr
    assert "secondary persistence boom" in stderr


def test_analysis_status_concurrency__same_process_dead_worker_is_interrupted(
    tmp_path, monkeypatch
):
    job = _create_job(
        tmp_path,
        105,
        status="running",
        owner_pid=os.getpid(),
    )
    monkeypatch.delitem(
        analysis_jobs._analysis_tasks,
        job["job_id"],
        raising=False,
    )

    res = json.loads(
        get_analysis_status(str(tmp_path), job_id=job["job_id"])
    )

    assert res["status"] == "interrupted"
    assert res["error"] == "worker_not_active"

    persisted = analysis_jobs._read_analysis_job(
        tmp_path,
        job["job_id"],
    )
    assert persisted["status"] == "interrupted"
    assert persisted["error"] == "worker_not_active"


def test_analysis_status_concurrency__reconciliation_write_failure_returns_interrupted(
    tmp_path, monkeypatch
):
    job = _create_job(
        tmp_path,
        106,
        status="running",
        owner_pid=os.getpid(),
    )
    monkeypatch.delitem(
        analysis_jobs._analysis_tasks,
        job["job_id"],
        raising=False,
    )

    def fail_write(*args, **kwargs):
        raise OSError("cannot persist reconciliation")

    monkeypatch.setattr(
        analysis_jobs,
        "_write_analysis_job",
        fail_write,
    )

    res = json.loads(
        get_analysis_status(str(tmp_path), job_id=job["job_id"])
    )

    assert res["status"] == "interrupted"
    assert res["error"] == "worker_not_active"
    assert "Durable reconciliation persistence failed" in res["message"]
    assert "cannot persist reconciliation" in res["message"]


def test_active_analysis_jobs__excludes_dead_same_process_worker(
    tmp_path, monkeypatch
):
    registry = analysis_jobs.mcp_process_registry
    monkeypatch.setattr(registry, "sys_platform_is_windows", lambda: True)
    monkeypatch.setattr(
        registry,
        "probe_process_identity",
        lambda pid: registry.ProcessIdentityProbe("alive", None, None),
    )
    current = _create_job(
        tmp_path,
        107,
        status="running",
        owner_pid=os.getpid(),
        mtime_ns=2_000_000_000,
    )
    foreign = _create_job(
        tmp_path,
        108,
        status="running",
        owner_pid=os.getpid() + 100000,
        mtime_ns=1_000_000_000,
    )
    monkeypatch.delitem(
        analysis_jobs._analysis_tasks,
        current["job_id"],
        raising=False,
    )

    active = analysis_jobs._active_analysis_jobs(tmp_path)

    assert [job["job_id"] for job in active] == [foreign["job_id"]]


def test_durable_read_t01_completed_job(tmp_path):
    job = _create_job(tmp_path, 201)
    assert analysis_jobs._read_analysis_job(tmp_path, job["job_id"])["status"] == "completed"
    assert analysis_jobs._read_analysis_job(tmp_path, job["job_id"])["operation"] == "project"


def test_durable_read_t02_missing_job(tmp_path):
    job_id = f"{202:032x}"
    assert analysis_jobs._read_analysis_job(tmp_path, job_id) is None
    assert json.loads(get_analysis_status(str(tmp_path), job_id=job_id))["status"] == "not_found"


def test_durable_read_t03_malformed_json(tmp_path):
    job_id = f"{203:032x}"
    path = analysis_jobs._job_path(tmp_path, job_id)
    path.parent.mkdir(parents=True)
    path.write_text("{malformed", encoding="utf-8")
    assert analysis_jobs._read_analysis_job(tmp_path, job_id) is None
    assert json.loads(get_analysis_status(str(tmp_path), job_id=job_id))["status"] == "not_found"


def _read_during_replace(tmp_path, monkeypatch, job, next_status):
    target = analysis_jobs._job_path(tmp_path, job["job_id"])
    replace_entered = threading.Event()
    allow_replace = threading.Event()
    read_entered = threading.Event()
    reader_started = threading.Event()
    original_replace = analysis_jobs.os.replace
    original_read_text = Path.read_text
    results = {}

    def held_replace(source, destination):
        if Path(destination) == target:
            replace_entered.set()
            assert allow_replace.wait(5), "writer was not released"
        return original_replace(source, destination)

    def observed_read_text(path, *args, **kwargs):
        if path == target:
            read_entered.set()
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(analysis_jobs.os, "replace", held_replace)
    monkeypatch.setattr(Path, "read_text", observed_read_text)
    updated = {**job, "status": next_status}

    def write_job():
        try:
            analysis_jobs._write_analysis_job(tmp_path, updated)
        except BaseException as exc:
            results["writer_error"] = exc

    def read_job():
        reader_started.set()
        try:
            results["read"] = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])
        except BaseException as exc:
            results["reader_error"] = exc

    writer = threading.Thread(target=write_job)
    reader = threading.Thread(target=read_job)
    writer.start()
    try:
        assert replace_entered.wait(5), "writer did not enter replacement"
        reader.start()
        assert reader_started.wait(5)
        assert not read_entered.wait(0.3), "filesystem read entered writer critical section"
    finally:
        allow_replace.set()
        writer.join(timeout=5)
        if reader.ident is not None:
            reader.join(timeout=5)
    assert not writer.is_alive() and not reader.is_alive()
    assert "writer_error" not in results and "reader_error" not in results, results
    assert read_entered.is_set()
    assert results["read"]["status"] == next_status
    assert results["read"]["job_id"] == job["job_id"]
    return updated


def test_durable_read_t04_waits_for_writer_critical_section(tmp_path, monkeypatch):
    job = _create_job(tmp_path, 204, status="queued")
    _read_during_replace(tmp_path, monkeypatch, job, "completed")


def test_durable_read_t05_reentrant_under_existing_job_lock(tmp_path):
    job = _create_job(tmp_path, 205)
    result = {}

    def nested_read():
        with analysis_jobs._analysis_job_lock:
            result["job"] = analysis_jobs._read_analysis_job(tmp_path, job["job_id"])

    thread = threading.Thread(target=nested_read, daemon=True)
    thread.start()
    thread.join(timeout=5)
    assert not thread.is_alive(), "nested read deadlocked"
    assert result["job"]["job_id"] == job["job_id"]


def test_durable_read_t06_successive_writes_never_not_found(tmp_path, monkeypatch):
    job = _create_job(tmp_path, 206, status="queued")
    for status in ("running", "completed"):
        job = _read_during_replace(tmp_path, monkeypatch, job, status)
        assert analysis_jobs._read_analysis_job(tmp_path, job["job_id"])["status"] == status
