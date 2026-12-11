import threading
import time
import multiprocessing
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from contextor.core.live_state import CanonicalLiveServer, LiveStateClient
from contextor.core.live_state.ipc import CanonicalMutationCoordinator
from contextor.core.live_state.runtime import _repository_mutation_guard
from contextor.core.live_state.store import SnapshotRevisionConflict
from tests.registry_process_isolation import isolated_python_command, isolated_registry_process


pytestmark = pytest.mark.live


def _diagnostic_state():
    return SimpleNamespace(
        revision=0,
        syntax_diagnostics_state="fresh",
        syntax_diagnostics_by_path={},
        collisions_state="fresh",
        collisions=[],
        cycles_state="fresh",
        cycles=[],
    )


def _hold_full_analysis_lease_process(repo_path, acquired, release, outcome):
    from contextor.core.analysis.full_analysis_coordinator import (
        acquire_full_analysis,
        release_full_analysis,
    )

    lease = None
    try:
        lease = acquire_full_analysis(
            repo_path,
            owner="f1_cross_process_holder",
            timeout=5.0,
            poll_interval=0.01,
        )
        outcome.put("acquired")
        acquired.set()
        if not release.wait(timeout=10.0):
            outcome.put("release_timeout")
    except Exception as exc:
        outcome.put(f"error:{type(exc).__name__}:{exc}")
        acquired.set()
    finally:
        if lease is not None:
            release_full_analysis(lease)


@contextmanager
def _running_server(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield LiveStateClient(server.endpoint)
    finally:
        server.close()
        thread.join(timeout=3)
        assert not thread.is_alive()


def _wait_for_terminal(client, job_id, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = client.mutation_status(job_id)
        if status.get("state") in {"completed", "failed", "cancelled"}:
            return status
        time.sleep(0.01)
    raise AssertionError(f"mutation job did not become terminal: {job_id}")


def _wait_for_coordinator_terminal(coordinator, job_id, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = coordinator.status(job_id)
        if status.get("state") in {"completed", "failed", "cancelled"}:
            return status
        time.sleep(0.01)
    raise AssertionError(f"mutation job did not become terminal: {job_id}")


def test_submit_ack_is_immediate_and_does_not_publish_revision():
    started = threading.Event()
    release = threading.Event()

    def updater(state, path):
        started.set()
        assert release.wait(timeout=3)
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    server = CanonicalLiveServer(SimpleNamespace(files=[], revision=0), updater=updater)
    with _running_server(server) as client:
        assert server._mutation_coordinator._thread is None
        started_at = time.monotonic()
        accepted = client.submit_update_file("blocked.py", origin="test", idempotency_key="blocked")
        elapsed = time.monotonic() - started_at

        assert elapsed < 0.5
        assert accepted["status"] == "accepted"
        assert accepted["accepted"] is True
        assert accepted["state"] == "queued"
        assert accepted["accepted_revision"] == 0
        assert accepted["job_id"].startswith("mu-")
        assert started.wait(timeout=1)
        assert server._revision == 0
        assert server._activity_seq == 0
        assert client.get_events(after_revision=0)["total"] == 0

        release.set()
        terminal = _wait_for_terminal(client, accepted["job_id"])
        assert terminal["state"] == "completed"
        assert terminal["final_revision"] == 1


def test_read_only_ipc_remains_responsive_while_queued_mutation_runs():
    started = threading.Event()
    release = threading.Event()
    authority = {
        "repo_id": "repo-id",
        "root_path": "C:/repo",
        "runtime_domain_id": "domain-id",
        "service_instance_id": "service-id",
        "lease_generation": 3,
        "service_pid": 123,
        "process_start_identity": "start-id",
    }

    def updater(state, path):
        started.set()
        assert release.wait(timeout=3)
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    server = CanonicalLiveServer(
        SimpleNamespace(files=[], revision=0),
        updater=updater,
        authority_identity=authority,
    )
    with _running_server(server) as client:
        accepted = client.submit_update_file("slow.py", origin="test", idempotency_key="slow")
        assert started.wait(timeout=1)
        reader = LiveStateClient(server.endpoint)

        calls = [
            ("ping", reader.ping),
            ("snapshot", reader.snapshot),
            ("authority_status", reader.authority_status),
            ("get_events", lambda: reader.get_events(after_revision=0)),
        ]
        for name, call in calls:
            started_at = time.monotonic()
            response = call()
            elapsed = time.monotonic() - started_at
            assert elapsed < 1.0, name
            assert response["status"] == "ok"
            if name == "snapshot":
                assert response["revision"] == 0
                assert response["state"].files == []
            if name == "get_events":
                assert response["revision"] == 0
                assert response["events"] == []

        release.set()
        terminal = _wait_for_terminal(reader, accepted["job_id"])
        assert terminal["state"] == "completed"
        assert terminal["final_revision"] == 1
        assert reader.snapshot()["state"].files == ["slow.py"]
        assert reader.get_events(after_revision=0)["total"] == 1


def test_queued_mutations_are_fifo_and_strictly_serial():
    first_started = threading.Event()
    release_first = threading.Event()
    active = 0
    max_active = 0
    active_lock = threading.Lock()
    start_order = []

    def updater(state, path):
        nonlocal active, max_active
        with active_lock:
            active += 1
            max_active = max(max_active, active)
            start_order.append(path)
        try:
            if path == "a.py":
                first_started.set()
                assert release_first.wait(timeout=3)
            state.files.append(path)
            return {"status": "UPDATED", "file_path": path}
        finally:
            with active_lock:
                active -= 1

    server = CanonicalLiveServer(SimpleNamespace(files=[], revision=0), updater=updater)
    with _running_server(server) as client:
        first = client.submit_update_file("a.py", origin="test", idempotency_key="a")
        assert first_started.wait(timeout=1)
        second = client.submit_update_file("b.py", origin="test", idempotency_key="b")
        release_first.set()

        first_status = _wait_for_terminal(client, first["job_id"])
        second_status = _wait_for_terminal(client, second["job_id"])
        assert first_status["state"] == "completed"
        assert second_status["state"] == "completed"
        assert start_order == ["a.py", "b.py"]
        assert max_active == 1
        assert first_status["final_revision"] == 1
        assert second_status["final_revision"] == 2
        assert client.snapshot()["state"].files == ["a.py", "b.py"]


def test_duplicate_idempotency_key_reuses_job_and_executes_once():
    started = threading.Event()
    release = threading.Event()
    executions = []

    def executor(request):
        executions.append(request)
        started.set()
        assert release.wait(timeout=3)
        return {"status": "ok", "revision": 1}

    coordinator = CanonicalMutationCoordinator(executor, lambda: 0)
    try:
        first = coordinator.submit(
            {"file_path": "same.py", "idempotency_key": "intent-1"}
        )
        assert started.wait(timeout=1)

        duplicate = coordinator.submit(
            {"file_path": "same.py", "idempotency_key": "intent-1"}
        )
        assert duplicate["status"] == "accepted"
        assert duplicate["job_id"] == first["job_id"]
        assert duplicate["queue_order"] == first["queue_order"]
        assert duplicate["accepted_revision"] == first["accepted_revision"]
        assert duplicate["state"] == "running"

        release.set()
        terminal = _wait_for_coordinator_terminal(coordinator, first["job_id"])
        assert terminal["state"] == "completed"
        assert executions == [
            {
                "file_path": "same.py",
                "idempotency_key": "intent-1",
                "job_id": first["job_id"],
                "queue_order": first["queue_order"],
                "accepted_revision": first["accepted_revision"],
                "started_revision": 0,
            }
        ]
    finally:
        release.set()
        coordinator.close()


def test_executor_receives_authoritative_job_identity_without_mutating_submitted_request():
    executions = []
    submitted_request = {
        "file_path": "same.py",
        "idempotency_key": "intent-authoritative",
        "job_id": "forged-job",
        "queue_order": 999,
        "accepted_revision": 999,
        "started_revision": 999,
    }

    def executor(request):
        executions.append(request)
        return {"status": "ok", "revision": 1}

    coordinator = CanonicalMutationCoordinator(executor, lambda: 0)
    try:
        accepted = coordinator.submit(submitted_request)
        terminal = _wait_for_coordinator_terminal(
            coordinator,
            accepted["job_id"],
        )

        assert terminal["state"] == "completed"
        assert len(executions) == 1

        execution_request = executions[0]
        assert execution_request["file_path"] == "same.py"
        assert execution_request["idempotency_key"] == "intent-authoritative"
        assert execution_request["job_id"] == accepted["job_id"]
        assert execution_request["queue_order"] == accepted["queue_order"]
        assert (
            execution_request["accepted_revision"]
            == accepted["accepted_revision"]
        )
        assert execution_request["started_revision"] == 0

        assert submitted_request == {
            "file_path": "same.py",
            "idempotency_key": "intent-authoritative",
            "job_id": "forged-job",
            "queue_order": 999,
            "accepted_revision": 999,
            "started_revision": 999,
        }
    finally:
        coordinator.close()


def test_queued_mutation_guard_receives_job_identity_and_trace_operation():
    guarded_requests = []

    @contextmanager
    def mutation_guard(request, stop_event):
        assert not stop_event.is_set()
        guarded_requests.append(dict(request))
        yield

    def updater(state, path):
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    server = CanonicalLiveServer(
        SimpleNamespace(files=[], revision=0),
        updater=updater,
        mutation_guard=mutation_guard,
    )

    with _running_server(server) as client:
        accepted = client.submit_update_file(
            "guarded.py",
            origin="desktop_watcher",
            idempotency_key="guarded-intent",
        )
        terminal = _wait_for_terminal(
            client,
            accepted["job_id"],
        )

        assert terminal["state"] == "completed"
        assert terminal["final_revision"] == 1

    assert len(guarded_requests) == 1
    guarded = guarded_requests[0]
    assert guarded["file_path"] == "guarded.py"
    assert guarded["origin"] == "desktop_watcher"
    assert guarded["idempotency_key"] == "guarded-intent"
    assert guarded["job_id"] == accepted["job_id"]
    assert guarded["queue_order"] == accepted["queue_order"]
    assert guarded["accepted_revision"] == accepted["accepted_revision"]
    assert guarded["started_revision"] == 0
    assert isinstance(guarded["trace_op"], str)
    assert guarded["trace_op"]


def test_repository_mutation_guard_forwards_exact_admission_trace_fields(
    tmp_path,
    monkeypatch,
):
    from contextor.core.analysis import full_analysis_coordinator as fac

    acquired = []
    released = []
    lease = object()

    def fake_acquire(repo_path, **kwargs):
        acquired.append((repo_path, kwargs))
        return lease

    def fake_release(value):
        released.append(value)

    monkeypatch.setattr(fac, "acquire_full_analysis", fake_acquire)
    monkeypatch.setattr(fac, "release_full_analysis", fake_release)

    stop_event = threading.Event()
    guard = _repository_mutation_guard(tmp_path)

    request = {
        "trace_op": "u-test-op",
        "file_path": "contextor/example.py",
        "job_id": "mu-test",
        "idempotency_key": "intent-test",
        "queue_order": 7,
        "accepted_revision": 41,
        "started_revision": 42,
        "source": "desktop_watcher",
    }

    with guard(request, stop_event):
        pass

    assert len(acquired) == 1
    repo_path, kwargs = acquired[0]
    assert repo_path == tmp_path
    assert kwargs["owner"] == "live_mutation_worker"
    assert kwargs["writer_kind"] == "live_mutation"
    assert kwargs["timeout"] is None
    assert callable(kwargs["is_cancelled"])
    assert kwargs["is_cancelled"]() is False
    assert kwargs["admission_trace_fields"] == {
        "op": "u-test-op",
        "path": "contextor/example.py",
        "job_id": "mu-test",
        "idempotency_key": "intent-test",
        "queue_order": 7,
        "accepted_revision": 41,
        "started_revision": 42,
        "origin": "desktop_watcher",
    }
    assert released == [lease]


def test_different_idempotency_keys_for_same_path_create_distinct_jobs():
    executions = []

    def executor(request):
        executions.append(request["idempotency_key"])
        return {"status": "ok", "revision": len(executions)}

    coordinator = CanonicalMutationCoordinator(executor, lambda: 0)
    try:
        first = coordinator.submit(
            {"file_path": "same.py", "idempotency_key": "intent-1"}
        )
        second = coordinator.submit(
            {"file_path": "same.py", "idempotency_key": "intent-2"}
        )
        assert first["job_id"] != second["job_id"]
        assert first["queue_order"] == 1
        assert second["queue_order"] == 2

        assert _wait_for_coordinator_terminal(coordinator, first["job_id"])["state"] == "completed"
        assert _wait_for_coordinator_terminal(coordinator, second["job_id"])["state"] == "completed"
        assert executions == ["intent-1", "intent-2"]
    finally:
        coordinator.close()


def test_concurrent_duplicate_submissions_enqueue_only_once():
    submission_count = 8
    barrier = threading.Barrier(submission_count)
    results = [None] * submission_count
    executions = []

    def executor(_request):
        executions.append("executed")
        return {"status": "ok", "revision": 1}

    coordinator = CanonicalMutationCoordinator(executor, lambda: 0)

    def submit(index):
        barrier.wait(timeout=3)
        results[index] = coordinator.submit(
            {"file_path": "same.py", "idempotency_key": "concurrent-intent"}
        )

    threads = [threading.Thread(target=submit, args=(index,)) for index in range(submission_count)]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=3)
            assert not thread.is_alive()

        assert all(result["status"] == "accepted" for result in results)
        assert len({result["job_id"] for result in results}) == 1
        job_id = results[0]["job_id"]
        assert _wait_for_coordinator_terminal(coordinator, job_id)["state"] == "completed"
        assert executions == ["executed"]
    finally:
        coordinator.close()


def test_idempotency_mapping_is_evicted_with_terminal_job_record():
    executions = []

    def executor(request):
        executions.append(request["idempotency_key"])
        return {"status": "ok", "revision": len(executions)}

    coordinator = CanonicalMutationCoordinator(executor, lambda: 0, retention=1)
    try:
        first = coordinator.submit(
            {"file_path": "first.py", "idempotency_key": "first-intent"}
        )
        assert _wait_for_coordinator_terminal(coordinator, first["job_id"])["state"] == "completed"

        second = coordinator.submit(
            {"file_path": "second.py", "idempotency_key": "second-intent"}
        )
        assert _wait_for_coordinator_terminal(coordinator, second["job_id"])["state"] == "completed"
        assert first["job_id"] not in coordinator._jobs
        assert "first-intent" not in coordinator._idempotency_jobs

        replacement = coordinator.submit(
            {"file_path": "first.py", "idempotency_key": "first-intent"}
        )
        assert replacement["job_id"] != first["job_id"]
        assert _wait_for_coordinator_terminal(coordinator, replacement["job_id"])["state"] == "completed"
        assert executions == ["first-intent", "second-intent", "first-intent"]
    finally:
        coordinator.close()


@pytest.mark.parametrize("invalid_key", [None, "", 123, False])
def test_malformed_idempotency_key_is_rejected(invalid_key):
    coordinator = CanonicalMutationCoordinator(lambda _request: {"status": "ok"}, lambda: 0)
    try:
        assert coordinator.submit(
            {"file_path": "bad.py", "idempotency_key": invalid_key}
        ) == {"status": "error", "error": "invalid_idempotency_key"}
    finally:
        coordinator.close()


def test_candidate_is_invisible_during_slow_persistence():
    persist_started = threading.Event()
    release_persist = threading.Event()

    def updater(state, path):
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    def persister(state, revision):
        assert state.files == ["persist.py"]
        assert revision == 1
        persist_started.set()
        assert release_persist.wait(timeout=3)

    server = CanonicalLiveServer(
        SimpleNamespace(files=[], revision=0),
        updater=updater,
        persister=persister,
    )
    with _running_server(server) as client:
        accepted = client.submit_update_file("persist.py", origin="test", idempotency_key="persist")
        assert persist_started.wait(timeout=1)
        snapshot = LiveStateClient(server.endpoint).snapshot()
        assert snapshot["revision"] == 0
        assert snapshot["state"].files == []
        assert server._activity_seq == 0

        release_persist.set()
        terminal = _wait_for_terminal(client, accepted["job_id"])
        assert terminal["state"] == "completed"
        snapshot = client.snapshot()
        assert snapshot["revision"] == 1
        assert snapshot["state"].files == ["persist.py"]


def test_persistence_failure_leaves_canonical_state_revision_journal_and_diagnostics_unchanged(monkeypatch):
    import contextor.core.runtime_trace as runtime_trace

    trace_events = []
    monkeypatch.setattr(
        runtime_trace,
        "trace_event",
        lambda *args, **kwargs: trace_events.append((args, kwargs)),
    )

    initial = _diagnostic_state()

    def updater(state, _path):
        state.syntax_diagnostics_by_path = {
            "bad.py": {
                "status": "checked_with_errors",
                "errors": [{"message": "bad", "line_number": 1, "column_number": 0}],
            }
        }
        return {"status": "UPDATED", "file_path": "bad.py"}

    def persister(_state, revision):
        raise SnapshotRevisionConflict(9, revision)

    server = CanonicalLiveServer(initial, updater=updater, persister=persister)
    with _running_server(server) as client:
        accepted = client.submit_update_file("bad.py", origin="test", idempotency_key="bad")
        terminal = _wait_for_terminal(client, accepted["job_id"])
        assert terminal["state"] == "failed"
        assert terminal["response"]["error"] == "canonical_persistence_revision_conflict"
        assert server._state is initial
        assert server._revision == 0
        assert server._activity_seq == 0
        assert client.get_events(after_revision=0)["events"] == []
        assert not any(
            args[1].startswith("LIVE_DIAGNOSTIC_") for args, _kwargs in trace_events
        )


def test_generic_snapshot_failure_restores_committed_registry_and_old_canonical_state(
    tmp_path, monkeypatch
):
    import copy
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

    import contextor.core.analysis.incremental.engine as incremental_module
    import contextor.core.live_state.runtime as runtime_module
    from contextor.core.analysis.state_manager import RepositoryAnalysisState
    from contextor.core.live_state.runtime import _repository_persister, _repository_updater
    from contextor.core.live_state.store import read_metadata
    from contextor.core.paths import repo_cache_dir
    from contextor.core.reporting_engine.persistent_registry import PersistentIdentityRegistry

    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(tmp_path / "registry"))
    PersistentIdentityRegistry(str(repo))

    seed_path = repo / "seed.py"
    seed_path.write_text("SEED_VALUE = 1\n", encoding="utf-8")
    state = RepositoryAnalysisState()
    holder = {}
    updater = _repository_updater(repo, holder)
    assert updater(state, str(seed_path)).status == "UPDATED"
    state.revision = 1
    assert _repository_persister(repo, holder)(state, 1).revision == 1
    assert "registry" not in holder
    assert "registry_checkpoint" not in holder

    baseline = copy.deepcopy(PersistentIdentityRegistry(str(repo))._state)
    added_path = repo / "added.py"
    added_path.write_text("ADDED_VALUE = 2\n", encoding="utf-8")

    plan_results = []

    def capture_incremental_phase(name, **fields):
        if name == "INCREMENTAL_EXECUTE_PLAN_END":
            plan_results.append(fields.get("result"))

    monkeypatch.setattr(
        incremental_module, "_trace_incremental_phase", capture_incremental_phase
    )

    observed_commit = {}

    def fail_snapshot_save(*_args, **kwargs):
        assert kwargs["exact_revision"] == 2
        committed = PersistentIdentityRegistry(str(repo))
        observed_commit["module_id"] = committed.get_module_id("added")
        observed_commit["artifact_id"] = committed.get_artifact_id(
            "added::ADDED_VALUE"
        )
        assert observed_commit["module_id"] is not None
        assert observed_commit["artifact_id"] is not None
        assert read_metadata(repo_cache_dir(repo)).revision == 1
        raise OSError("controlled cross-store atomicity regression failure")

    monkeypatch.setattr(runtime_module, "save_snapshot", fail_snapshot_save)
    server = CanonicalLiveServer(
        state,
        revision=1,
        updater=updater,
        persister=_repository_persister(repo, holder, previous_state=state),
    )
    with _running_server(server) as client:
        accepted = client.submit_update_file(
            str(added_path), origin="test", idempotency_key="cross-store-rollback"
        )
        terminal = _wait_for_terminal(client, accepted["job_id"])
        assert terminal["state"] == "failed"
        assert terminal["response"] == {
            "status": "error",
            "error": "canonical_persistence_failed",
            "revision": 1,
            "expected_revision": 2,
        }
        assert server._state is state
        assert server._revision == 1
        assert sorted(server._state.modules) == ["seed"]
        assert server._activity_seq == 0
        assert client.get_events(after_revision=1)["events"] == []

    assert any("identity_sync_required=True" in (result or "") for result in plan_results)
    assert observed_commit["module_id"] is not None
    assert observed_commit["artifact_id"] is not None
    assert read_metadata(repo_cache_dir(repo)).revision == 1
    assert "registry" not in holder
    assert "registry_checkpoint" not in holder

    reloaded = PersistentIdentityRegistry(str(repo))
    assert reloaded.get_module_id("seed") == baseline["module_registry"]["path_to_id"]["seed"]
    assert reloaded.get_artifact_id("seed::SEED_VALUE") == baseline["artifact_registry"]["path_to_id"]["seed::SEED_VALUE"]
    assert reloaded.get_module_id("added") is None
    assert reloaded.get_artifact_id("added::ADDED_VALUE") is None
    assert reloaded._state["module_registry"] == baseline["module_registry"]
    assert reloaded._state["artifact_registry"] == baseline["artifact_registry"]
    assert reloaded._state["module_recovery"] == baseline["module_recovery"]
    assert reloaded._state["artifact_recovery"] == baseline["artifact_recovery"]
    assert reloaded._state["module_slots"] == baseline["module_slots"]
    assert reloaded._state["artifact_slots"] == baseline["artifact_slots"]
    assert reloaded._state["output_references"] == baseline["output_references"]

    child_code = """
import json
import sys
from contextor.core.live_state.hydration import hydrate_repository_engine
from contextor.core.reporting_engine.persistent_registry import PersistentIdentityRegistry
root = sys.argv[1]
hydrated = hydrate_repository_engine(root)
registry = PersistentIdentityRegistry(root)
print(json.dumps({
    "source": hydrated.source if hydrated else None,
    "modules": sorted(hydrated.engine.state.modules) if hydrated else None,
    "added_module_id": registry.get_module_id("added"),
    "added_artifact_id": registry.get_artifact_id("added::ADDED_VALUE"),
}))
"""
    child = subprocess.run(
        isolated_python_command(
            [sys.executable, "-c", child_code, str(repo)]
        ),
        cwd=str(Path(__file__).resolve().parents[1]),
        env=os.environ.copy(),
        text=True,
        capture_output=True,
        check=True,
        timeout=10,
    )
    hydrated = json.loads(child.stdout.strip().splitlines()[-1])
    assert hydrated == {
        "source": "snapshot",
        "modules": ["seed"],
        "added_module_id": None,
        "added_artifact_id": None,
    }


def test_worker_survives_failed_job_and_executes_next_job():
    first_started = threading.Event()

    def updater(state, path):
        if path == "bad.py":
            first_started.set()
            raise RuntimeError("first failed")
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    server = CanonicalLiveServer(SimpleNamespace(files=[], revision=0), updater=updater)
    with _running_server(server) as client:
        first = client.submit_update_file("bad.py", origin="test", idempotency_key="bad")
        assert first_started.wait(timeout=1)
        second = client.submit_update_file("good.py", origin="test", idempotency_key="good")
        first_status = _wait_for_terminal(client, first["job_id"])
        second_status = _wait_for_terminal(client, second["job_id"])

        assert first_status["state"] == "failed"
        assert first_status["response"]["error"] == "canonical_mutation_execution_failed"
        assert "first failed" in first_status["error"]
        assert second_status["state"] == "completed"
        assert second_status["final_revision"] == 1
        assert client.snapshot()["state"].files == ["good.py"]


def test_publish_and_queued_update_are_single_writer_serialized():
    update_started = threading.Event()
    release_update = threading.Event()
    publish_done = threading.Event()
    publish_response = []

    def updater(state, path):
        update_started.set()
        assert release_update.wait(timeout=3)
        state.value = 1
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    server = CanonicalLiveServer(
        SimpleNamespace(value=0, files=[], revision=0), updater=updater
    )
    try:
        accepted = server._mutation_coordinator.submit({"file_path": "update.py", "idempotency_key": "update"})
        assert update_started.wait(timeout=1)

        def publish():
            publish_response.append(
                server._execute_publish(
                    {"operation": "publish", "state": SimpleNamespace(value=2, files=[])}
                )
            )
            publish_done.set()

        publish_thread = threading.Thread(target=publish)
        publish_thread.start()
        assert not publish_done.wait(timeout=0.1)

        release_update.set()
        deadline = time.monotonic() + 2
        update_status = server._mutation_coordinator.status(accepted["job_id"])
        while (
            update_status.get("state") not in {"completed", "failed", "cancelled"}
            and time.monotonic() < deadline
        ):
            time.sleep(0.01)
            update_status = server._mutation_coordinator.status(accepted["job_id"])
        publish_thread.join(timeout=2)
        assert not publish_thread.is_alive()
        assert update_status["state"] == "completed"
        assert update_status["final_revision"] == 1
        assert publish_response == [{"status": "ok", "revision": 2, "seq": 2}]
        assert server._revision == 2
        assert server._state.value == 2
    finally:
        server.close()


def test_coordinator_close_cancels_queued_not_active_job():
    first_started = threading.Event()
    release_first = threading.Event()

    def executor(request):
        if request["file_path"] == "first.py":
            first_started.set()
            assert release_first.wait(timeout=3)
        return {"status": "ok", "revision": 1}

    coordinator = CanonicalMutationCoordinator(lambda request: executor(request), lambda: 0)
    first = coordinator.submit({"file_path": "first.py", "idempotency_key": "first"})
    assert first_started.wait(timeout=1)
    second = coordinator.submit({"file_path": "second.py", "idempotency_key": "second"})

    coordinator.close(join_timeout=0.05)
    cancelled = coordinator.status(second["job_id"])
    assert cancelled["state"] == "cancelled"
    assert cancelled["error"] == "canonical_mutation_queue_closed"
    assert cancelled["response"] == {
        "status": "error",
        "error": "canonical_mutation_queue_closed",
        "job_id": second["job_id"],
    }
    assert coordinator.submit({"file_path": "third.py", "idempotency_key": "third"}) == {
        "status": "error",
        "error": "canonical_mutation_queue_closed",
    }

    release_first.set()
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if coordinator.status(first["job_id"]).get("state") == "completed":
            break
        time.sleep(0.01)
    assert coordinator.status(first["job_id"])["state"] == "completed"
    coordinator.close(join_timeout=0.1)


def test_unknown_and_invalid_mutation_job_status_fail_closed():
    coordinator = CanonicalMutationCoordinator(lambda _request: {"status": "ok"}, lambda: 0)
    try:
        assert coordinator.status(None) == {
            "status": "error",
            "error": "invalid_mutation_job_id",
        }
        assert coordinator.status("") == {
            "status": "error",
            "error": "invalid_mutation_job_id",
        }
        assert coordinator.status("mu-missing") == {
            "status": "error",
            "error": "unknown_mutation_job",
            "job_id": "mu-missing",
        }
        assert coordinator.submit({"file_path": ""}) == {
            "status": "error",
            "error": "invalid_file_path",
        }
    finally:
        coordinator.close()


def test_legacy_update_file_contract_remains_synchronous_and_unchanged():
    started = threading.Event()
    release = threading.Event()

    def updater(state, path):
        started.set()
        assert release.wait(timeout=3)
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    server = CanonicalLiveServer(SimpleNamespace(files=[], revision=0), updater=updater)
    with _running_server(server) as client:
        response_box = []
        call_thread = threading.Thread(
            target=lambda: response_box.append(client.update_file("legacy.py"))
        )
        call_thread.start()
        assert started.wait(timeout=1)
        assert not response_box
        assert server._revision == 0
        release.set()
        call_thread.join(timeout=2)
        assert not call_thread.is_alive()
        assert response_box == [{
            "status": "ok",
            "activity_epoch": response_box[0]["activity_epoch"],
            "revision": 1,
            "result": {"status": "UPDATED", "file_path": "legacy.py"},
            "seq": 1,
        }]


def test_queued_executor_enters_mutation_guard_before_canonical_execution():
    order = []
    entered = threading.Event()

    @contextmanager
    def guard(_request, _stop_event):
        order.append("lease")
        try:
            yield
        finally:
            order.append("release")

    def updater(state, path):
        order.append("update")
        state.files.append(path)
        entered.set()
        return {"status": "UPDATED", "file_path": path}

    server = CanonicalLiveServer(
        SimpleNamespace(files=[], revision=0), updater=updater, mutation_guard=guard
    )
    with _running_server(server) as client:
        accepted = client.submit_update_file("guarded.py", origin="test", idempotency_key="guarded")
        terminal = _wait_for_terminal(client, accepted["job_id"])
        assert terminal["state"] == "completed"
        assert entered.is_set()
    assert order == ["lease", "update", "release"]


def test_real_full_analysis_lease_blocks_worker_until_released(tmp_path):
    from contextor.core.analysis.full_analysis_coordinator import (
        acquire_full_analysis,
        release_full_analysis,
    )
    from contextor.core.reporting_engine.persistent_registry import PersistentIdentityRegistry

    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    held_lease = acquire_full_analysis(repo, owner="analysis", timeout=1)
    entered = threading.Event()
    calls = []

    def updater(state, path):
        calls.append(path)
        entered.set()
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    server = CanonicalLiveServer(
        SimpleNamespace(files=[], revision=0),
        updater=updater,
        mutation_guard=_repository_mutation_guard(repo),
    )
    try:
        accepted = server._mutation_coordinator.submit(
            {"file_path": "lease.py", "idempotency_key": "lease-intent"}
        )
        assert not entered.wait(timeout=0.2)

        release_full_analysis(held_lease)
        held_lease = None
        terminal = _wait_for_coordinator_terminal(
            server._mutation_coordinator, accepted["job_id"]
        )
        assert terminal["state"] == "completed"
        assert calls == ["lease.py"]

        released_lease = acquire_full_analysis(repo, owner="after-worker", timeout=1)
        release_full_analysis(released_lease)
    finally:
        if held_lease is not None:
            release_full_analysis(held_lease)
        server.close()


def test_coordinator_close_reports_undrained_active_worker_then_drains():
    started = threading.Event()
    release = threading.Event()

    def executor(_request):
        started.set()
        release.wait(timeout=3)
        return {"status": "ok", "revision": 1}

    coordinator = CanonicalMutationCoordinator(executor, lambda: 0)
    accepted = coordinator.submit({"file_path": "slow.py", "idempotency_key": "slow"})
    assert started.wait(timeout=1)
    assert coordinator.close(join_timeout=0.01) is False
    release.set()
    assert coordinator.close(join_timeout=3.0) is True
    assert coordinator.status(accepted["job_id"])["state"] == "completed"


def test_direct_live_update_enters_guard_before_updater_and_persister():
    order = []

    @contextmanager
    def guard(request, _stop_event):
        order.append(("guard_enter", request.get("operation")))
        try:
            yield
        finally:
            order.append(("guard_exit", request.get("operation")))

    def updater(state, path):
        order.append("updater")
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    def persister(_state, _revision):
        order.append("persister")

    server = CanonicalLiveServer(
        SimpleNamespace(files=[], revision=0),
        updater=updater,
        persister=persister,
        mutation_guard=guard,
    )
    with _running_server(server) as client:
        response = client.update_file("guarded-direct.py", origin="test")

    assert response["status"] == "ok"
    assert order == [
        ("guard_enter", "update_file"),
        "updater",
        "persister",
        ("guard_exit", "update_file"),
    ]


def test_direct_live_update_fails_fast_behind_cross_process_writer(tmp_path):
    import multiprocessing

    from contextor.core.analysis.full_analysis_coordinator import (
        acquire_full_analysis,
        release_full_analysis,
    )
    from contextor.core.reporting_engine.persistent_registry import PersistentIdentityRegistry

    repo = tmp_path / "direct-live-repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))

    context = multiprocessing.get_context("spawn")
    acquired = context.Event()
    release = context.Event()
    outcome = context.Queue()
    holder = isolated_registry_process(
        context,
        target=_hold_full_analysis_lease_process,
        args=(str(repo), acquired, release, outcome),
    )
    holder.start()
    calls = []

    def updater(state, path):
        calls.append("updater")
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    def persister(_state, _revision):
        calls.append("persister")

    server = CanonicalLiveServer(
        SimpleNamespace(files=[], revision=0),
        updater=updater,
        persister=persister,
        mutation_guard=_repository_mutation_guard(repo),
    )
    try:
        assert acquired.wait(timeout=8.0)
        assert outcome.get(timeout=1.0) == "acquired"
        with _running_server(server) as client:
            started = time.monotonic()
            rejected = client.update_file("blocked-direct.py", origin="mcp")
            elapsed = time.monotonic() - started

            assert rejected["status"] == "error"
            assert elapsed < 1.0
            assert calls == []
            assert client.request("ping")["status"] == "ok"
            before_release = client.snapshot()
            assert before_release["revision"] == 0
            assert before_release["state"].files == []

            release.set()
            holder.join(timeout=5.0)
            assert not holder.is_alive()
            assert holder.exitcode == 0

            # A rejected synchronous call has no queued work to run after the
            # competing process releases its OS lease; the subsequent ping is
            # a server-thread barrier before this assertion.
            assert client.request("ping")["status"] == "ok"
            assert calls == []
            after_release = client.update_file("allowed-direct.py", origin="mcp")
            assert after_release["status"] == "ok"
            assert after_release["revision"] == 1
            assert set(after_release) >= {"status", "revision", "result", "seq"}
            assert calls == ["updater", "persister"]
    finally:
        release.set()
        holder.join(timeout=5.0)
        if holder.is_alive():
            holder.terminate()
            holder.join(timeout=2.0)
        server.close()


@pytest.mark.parametrize("failure_stage", ["updater", "persister"])
def test_direct_live_update_releases_guard_after_callback_failure(tmp_path, failure_stage):
    from contextor.core.analysis.full_analysis_coordinator import (
        acquire_full_analysis,
        release_full_analysis,
    )

    repo = tmp_path / f"direct-failure-{failure_stage}"
    repo.mkdir()
    from contextor.core.reporting_engine.persistent_registry import PersistentIdentityRegistry

    PersistentIdentityRegistry(str(repo))
    guard_calls = []
    production_guard = _repository_mutation_guard(repo)

    @contextmanager
    def tracked_guard(request, stop_event):
        guard_calls.append(("enter", request.get("operation")))
        try:
            with production_guard(request, stop_event):
                yield
        finally:
            guard_calls.append(("exit", request.get("operation")))

    def updater(state, path):
        if failure_stage == "updater":
            raise RuntimeError("updater failure")
        state.files.append(path)
        return {"status": "UPDATED", "file_path": path}

    def persister(_state, _revision):
        if failure_stage == "persister":
            raise RuntimeError("persister failure")

    server = CanonicalLiveServer(
        SimpleNamespace(files=[], revision=0),
        updater=updater,
        persister=persister,
        mutation_guard=tracked_guard,
    )
    with _running_server(server) as client:
        response = client.update_file("callback-failure.py", origin="test")
        assert response["status"] == "error"
        assert client.snapshot()["revision"] == 0

    assert guard_calls == [("enter", "update_file"), ("exit", "update_file")]
    lease = acquire_full_analysis(repo, owner="after-direct-failure", timeout=0.5)
    release_full_analysis(lease)
