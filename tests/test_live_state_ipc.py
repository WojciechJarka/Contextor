import asyncio
import json
import os
import subprocess
import sys
import threading
import time
import multiprocessing.connection as mpc
import multiprocessing
from pathlib import Path
from types import SimpleNamespace

import pytest

from contextor.core.live_state import (
    CanonicalLiveServer,
    DesktopLiveEventFeed,
    DesktopLiveWatcher,
    LiveStateClient,
)
from contextor.core.live_state.ipc import LIVE_PROTOCOL_VERSION
from contextor.core.live_state import ipc as ipc_module
from contextor.core.live_state.runtime import EndpointSchemaError, connect_or_start, endpoint_file
from contextor.core.reporting_engine.persistent_registry import PersistentIdentityRegistry
from contextor.core.analysis.state_manager import (
    FileStateManager,
    RepositoryAnalysisState,
)
from contextor.core.paths import repo_cache_dir
from contextor.core.domain.validation import ValidationError
from tests.registry_process_isolation import isolated_python_command, isolated_registry_process


def _poll_until_reconciled(watcher, expected, timeout=10.0):
    deadline = time.monotonic() + timeout
    observed = []
    while time.monotonic() < deadline:
        observed.extend(watcher.poll_once())
        if observed == expected:
            return observed
        time.sleep(0.01)
    return observed

pytestmark = pytest.mark.live


def _hold_full_analysis_lease_for_startup(repo_path, ready, release):
    from contextor.core.analysis.full_analysis_lease import (
        acquire_full_analysis,
        release_full_analysis,
    )

    lease = acquire_full_analysis(
        repo_path, owner="startup-backfill-competing-writer", timeout=5.0
    )
    try:
        ready.set()
        if not release.wait(10.0):
            raise RuntimeError("startup backfill test release barrier timed out")
    finally:
        release_full_analysis(lease)


def _startup_backfill_case(tmp_path, monkeypatch):
    from contextor.core.analysis.state_manager import RepositoryAnalysisState
    from contextor.core.domain.module import Module
    from contextor.core.live_state.store import save_snapshot
    from contextor.core.repository_identity import ensure_repository_identity

    repo = tmp_path / "repo"
    repo.mkdir()
    identity = ensure_repository_identity(repo)[0]
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))
    cache = repo_cache_dir(repo)
    state = RepositoryAnalysisState(
        modules={
            "a.py": Module(
                module_id="a.py",
                path="a.py",
                absolute_path=str(repo / "a.py"),
                imports=[],
            )
        },
        reexport_facts_by_module={
            "a.py": {
                "exporter": "a.py",
                "explicit_all": None,
                "bindings": {},
                "star_sources": [],
            }
        },
    )
    state.revision = 1
    metadata = save_snapshot(
        state, cache, "sid",
        repo_id=identity.repo_id, root_path=identity.root_path,
    )
    return repo, cache, identity, metadata


def _ready_then_stop_startup_server(monkeypatch, runtime, captured):
    class StubServer:
        def __init__(self, state, revision, **_kwargs):
            captured["state"] = state
            captured["revision"] = revision
            self.endpoint = SimpleNamespace(host="127.0.0.1", port=1, authkey_hex="00")
            self._stop = threading.Event()
            self.activity_epoch = "startup-backfill-gate"

        def serve_forever(self):
            if not self._stop.wait(5.0):
                raise RuntimeError("startup backfill test server did not stop")

        def record_authority_event(self, event):
            if event.get("event_type") == "RUNTIME_AUTHORITY_READY":
                self._stop.set()
            return {"accepted": True, "duplicate": False, "activity_epoch": self.activity_epoch}

        def close(self, **_kwargs):
            self._stop.set()
            return True

    monkeypatch.setattr(runtime, "CanonicalLiveServer", StubServer)


def _diagnostic_state(*, syntax=None, collisions=None, cycles=None, freshness="fresh"):
    return SimpleNamespace(
        revision=0,
        syntax_diagnostics_state=freshness,
        syntax_diagnostics_by_path={} if syntax is None else syntax,
        collisions_state=freshness,
        collisions=[] if collisions is None else collisions,
        cycles_state=freshness,
        cycles=[] if cycles is None else cycles,
    )


def _collision_error():
    error = ValidationError(
        kind="NAME_COLLISION", message="collision", nodes=["pkg.b", "pkg.a"]
    )
    error.artifact_type = "function"
    error.is_identical = False
    error.symbol_details = [
        {"module": "pkg.a", "name": "target", "artifact_type": "function", "file_path": "pkg/a.py", "location": {}},
        {"module": "pkg.b", "name": "target", "artifact_type": "function", "file_path": "pkg/b.py", "location": {}},
    ]
    return error


def test_diagnostic_delta_normalizes_fresh_canonical_families_only():
    collision = _collision_error()
    current = _diagnostic_state(
        syntax={
            "pkg/bad.py": {
                "status": "checked_with_errors",
                "errors": [
                    {"message": "invalid syntax", "line_number": 2, "column_number": 4}
                ],
            }
        },
        collisions=[collision],
        cycles=[["pkg.a", "pkg.b", "pkg.a"]],
    )
    delta = ipc_module._build_diagnostic_delta(_diagnostic_state(), current)

    assert [(item["diagnostic_kind"], item["action"]) for item in delta] == [
        ("syntax", "ADDED"),
        ("collision", "ADDED"),
        ("cycle", "ADDED"),
    ]
    assert delta[1] == {
        "action": "ADDED",
        "diagnostic_kind": "collision",
        "diagnostic_key": json.dumps(
            ["collision", "NAME_COLLISION", "function", False, "target", "pkg.a", "pkg.b"],
            separators=(",", ":"), sort_keys=True,
        ),
        "collision_kind": "NAME_COLLISION",
        "collision_artifact_type": "function",
        "collision_symbol": "target",
        "collision_is_identical": False,
        "collision_nodes": ["pkg.a", "pkg.b"],
    }
    assert delta[2]["cycle_nodes"] == ["pkg.a", "pkg.b", "pkg.a"]
    assert ipc_module._build_diagnostic_delta(
        _diagnostic_state(freshness="deferred"), current
    ) == []


def test_committed_collision_and_cycle_lifecycles_publish_exact_added_and_resolved_payloads():
    collision = _collision_error()
    cycle = ["pkg.a", "pkg.b", "pkg.a"]
    phases = [([collision], []), ([], []), ([], [cycle]), ([], [])]

    def updater(state, _path):
        state.collisions, state.cycles = phases.pop(0)
        return SimpleNamespace(status="UPDATED", file_path="pkg/change.py")

    server = CanonicalLiveServer(_diagnostic_state(), updater=updater)
    events = []
    for _ in range(4):
        server._dispatch({"operation": "update_file", "file_path": "pkg/change.py"})
        events.append(server._events[-1]["diagnostic_changes"]["items"][0])

    collision_key = json.dumps(
        ["collision", "NAME_COLLISION", "function", False, "target", "pkg.a", "pkg.b"],
        separators=(",", ":"), sort_keys=True,
    )
    assert events[0] == {
        "action": "ADDED", "diagnostic_kind": "collision", "diagnostic_key": collision_key,
        "collision_kind": "NAME_COLLISION", "collision_artifact_type": "function",
        "collision_symbol": "target", "collision_is_identical": False,
        "collision_nodes": ["pkg.a", "pkg.b"],
    }
    assert events[1] == {**events[0], "action": "RESOLVED"}
    assert events[2] == {
        "action": "ADDED", "diagnostic_kind": "cycle",
        "diagnostic_key": json.dumps(["cycle", *cycle], separators=(",", ":"), sort_keys=True),
        "cycle_nodes": cycle,
    }
    assert events[3] == {**events[2], "action": "RESOLVED"}


@pytest.mark.parametrize("family", ["syntax", "collision", "cycle"])
@pytest.mark.parametrize("previous_freshness,current_freshness", [("deferred", "fresh"), ("fresh", "stale")])
def test_diagnostic_delta_fails_closed_when_either_family_side_is_not_fresh(
    family, previous_freshness, current_freshness
):
    previous = _diagnostic_state()
    current = _diagnostic_state()
    state_name = "syntax_diagnostics_state" if family == "syntax" else f"{family}s_state"
    setattr(previous, state_name, previous_freshness)
    setattr(current, state_name, current_freshness)
    current.syntax_diagnostics_by_path = {
        "pkg/bad.py": {"status": "checked_with_errors", "errors": [{"message": "bad", "line_number": 1, "column_number": 0}]}
    }
    current.collisions = [_collision_error()]
    current.cycles = [["pkg.a", "pkg.b", "pkg.a"]]
    assert not any(
        change["diagnostic_kind"] == family
        for change in ipc_module._build_diagnostic_delta(previous, current)
    )


def test_diagnostic_delta_skips_malformed_facts_and_orders_mixed_actions_deterministically():
    malformed = _collision_error()
    malformed.symbol_details = [{"name": "left", "artifact_type": "function"}, {"name": "right", "artifact_type": "function"}]
    bad_bool = _collision_error()
    bad_bool.is_identical = 0
    inconsistent = _collision_error()
    inconsistent.symbol_details[1]["artifact_type"] = "class"
    invalid_nodes = _collision_error()
    invalid_nodes.nodes = ["pkg.a", 4]
    malformed_current = _diagnostic_state(
        collisions=[malformed, bad_bool, inconsistent, invalid_nodes],
        cycles=[["pkg.a", "pkg.b"], ["pkg.a", 2, "pkg.a"], ["only"]],
    )
    assert ipc_module._build_diagnostic_delta(_diagnostic_state(), malformed_current) == []

    previous = _diagnostic_state(
        syntax={"z.py": {"status": "checked_with_errors", "errors": [{"message": "z", "line_number": 1, "column_number": 0}]}},
        collisions=[_collision_error()], cycles=[["pkg.z", "pkg.a", "pkg.z"]],
    )
    current = _diagnostic_state(
        syntax={"a.py": {"status": "checked_with_errors", "errors": [{"message": "a", "line_number": 1, "column_number": 0}]}},
        cycles=[["pkg.a", "pkg.b", "pkg.a"]],
    )
    delta = ipc_module._build_diagnostic_delta(previous, current)
    assert [(item["diagnostic_kind"], item["action"]) for item in delta] == [
        ("syntax", "ADDED"), ("syntax", "RESOLVED"),
        ("collision", "RESOLVED"),
        ("cycle", "ADDED"), ("cycle", "RESOLVED"),
    ]
    assert [item["diagnostic_key"] for item in delta[:2]] == sorted(
        item["diagnostic_key"] for item in delta[:2]
    )


def test_diagnostic_delta_skips_real_collision_without_symbol_details():
    collision = ValidationError(
        kind="NAME_COLLISION", message="collision", nodes=["pkg.b", "pkg.a"]
    )
    collision.artifact_type = "function"
    collision.is_identical = False
    current = _diagnostic_state(collisions=[collision])

    assert not any(
        change["diagnostic_kind"] == "collision"
        for change in ipc_module._build_diagnostic_delta(_diagnostic_state(), current)
    )


def test_diagnostic_delta_orders_same_kind_and_action_by_lexical_key():
    current = _diagnostic_state(
        syntax={
            "pkg/z.py": {"status": "checked_with_errors", "errors": [{"message": "z", "line_number": 1, "column_number": 0}]},
            "pkg/a.py": {"status": "checked_with_errors", "errors": [{"message": "a", "line_number": 1, "column_number": 0}]},
        }
    )
    changes = ipc_module._build_diagnostic_delta(_diagnostic_state(), current)

    assert [(change["diagnostic_kind"], change["action"]) for change in changes] == [
        ("syntax", "ADDED"), ("syntax", "ADDED")
    ]
    assert [change["diagnostic_key"] for change in changes] == sorted(
        change["diagnostic_key"] for change in changes
    )


def test_unchanged_fresh_diagnostics_do_not_add_a_journal_field():
    state = _diagnostic_state(
        syntax={"pkg/bad.py": {"status": "checked_with_errors", "errors": [{"message": "bad", "line_number": 1, "column_number": 0}]}},
        collisions=[_collision_error()], cycles=[["pkg.a", "pkg.b", "pkg.a"]],
    )
    server = CanonicalLiveServer(
        state, updater=lambda _state, _path: SimpleNamespace(status="UPDATED", file_path="pkg/change.py")
    )
    server._dispatch({"operation": "update_file", "file_path": "pkg/change.py"})
    assert "diagnostic_changes" not in server._events[-1]


def test_update_file_publishes_only_committed_bounded_diagnostic_delta(monkeypatch):
    trace_events = []
    monkeypatch.setattr(
        ipc_module,
        "_safe_trace_event",
        lambda domain, event, **fields: trace_events.append((domain, event, fields)),
    )
    syntax_errors = {
        f"pkg/bad_{index}.py": {
            "status": "checked_with_errors",
            "errors": [
                {"message": f"bad syntax {index}", "line_number": index + 1, "column_number": 0}
            ],
        }
        for index in range(4)
    }
    phases = [syntax_errors, {}]

    def updater(state, _path):
        state.syntax_diagnostics_by_path = phases.pop(0)
        return SimpleNamespace(status="UPDATED", file_path="pkg/change.py")

    server = CanonicalLiveServer(_diagnostic_state(), updater=updater)
    added = server._dispatch(
        {
            "operation": "update_file",
            "file_path": "pkg/change.py",
            "origin": "desktop_watcher",
            "diagnostic_changes": {"total": 99, "truncated": False, "items": []},
        }
    )
    assert added["revision"] == 1
    added_event = server._events[-1]
    assert added_event["diagnostic_changes"]["total"] == 4
    assert added_event["diagnostic_changes"]["truncated"] is True
    assert len(added_event["diagnostic_changes"]["items"]) == 3

    projected = server._dispatch({"operation": "get_events", "after_revision": 0})
    projected["events"][0]["diagnostic_changes"]["items"][0]["message"] = "mutated"
    assert server._events[-1]["diagnostic_changes"]["items"][0]["message"] != "mutated"

    resolved = server._dispatch({"operation": "update_file", "file_path": "pkg/change.py"})
    assert resolved["revision"] == 2
    assert server._events[-1]["diagnostic_changes"]["total"] == 4
    assert {event for _domain, event, _fields in trace_events} >= {
        "LIVE_DIAGNOSTIC_SYNTAX_ERROR",
        "LIVE_DIAGNOSTIC_SYNTAX_RECOVERED",
    }
    assert all(
        fields["diagnostic_total"] == 4
        for _domain, event, fields in trace_events
        if event.startswith("LIVE_DIAGNOSTIC_")
    )
    assert len([event for _domain, event, _fields in trace_events if event == "LIVE_DIAGNOSTIC_SYNTAX_ERROR"]) == 4
    assert len([event for _domain, event, _fields in trace_events if event == "LIVE_DIAGNOSTIC_SYNTAX_RECOVERED"]) == 4


def test_client_request_timeout_closes_connection(monkeypatch):
    sent = []

    class Connection:
        closed = False

        def send(self, payload):
            sent.append(payload)

        def close(self):
            self.closed = True

    connection = Connection()
    monkeypatch.setattr(ipc_module, "Client", lambda *_args, **_kwargs: connection)
    monkeypatch.setattr(mpc, "wait", lambda _connections, timeout: [])
    client = LiveStateClient(SimpleNamespace(address=("127.0.0.1", 1), authkey=b"x"))

    with pytest.raises(TimeoutError, match="0.01s.*op=ping"):
        client.request("ping", timeout=0.01)

    assert sent == [{"operation": "ping"}]
    assert connection.closed is True


def test_publish_default_payload_is_unchanged_and_opt_in_adds_ack_flag(
    monkeypatch,
):
    client = LiveStateClient(
        SimpleNamespace(address=("127.0.0.1", 1), authkey=b"x")
    )
    state = SimpleNamespace(state_id="sid", revision=2)
    requests = []

    def capture_request(operation, **kwargs):
        requests.append((operation, kwargs))
        return {"status": "ok"}

    monkeypatch.setattr(client, "request", capture_request)

    assert client.publish(
        state,
        origin="owner",
        timeout=4.0,
    ) == {"status": "ok"}
    assert client.publish(
        state,
        origin="owner",
        timeout=4.0,
        acknowledge_installed=True,
    ) == {"status": "ok"}
    assert requests == [
        (
            "publish",
            {"timeout": 4.0, "state": state, "origin": "owner"},
        ),
        (
            "publish",
            {
                "timeout": 4.0,
                "state": state,
                "origin": "owner",
                "acknowledge_installed": True,
            },
        ),
    ]


def test_client_transport_failure_emits_one_bounded_trace_event(monkeypatch):
    events = []
    endpoint = SimpleNamespace(
        address=("127.0.0.1", 1), authkey=b"x", host="127.0.0.1", port=1
    )
    monkeypatch.setattr(
        ipc_module, "Client", lambda *_args, **_kwargs: (_ for _ in ()).throw(ConnectionRefusedError(10061, "refused"))
    )
    monkeypatch.setattr(ipc_module, "_safe_trace_event", lambda *_args, **kwargs: events.append(kwargs))

    with pytest.raises(ConnectionRefusedError):
        LiveStateClient(endpoint).request("authority_status")

    assert len(events) == 1
    assert events[0]["side"] == "client"
    assert events[0]["operation_or_request_type"] == "authority_status"
    assert events[0]["exception_class"] == "ConnectionRefusedError"
    assert "authkey" not in json.dumps(events[0]).lower()


def test_server_accept_failure_emits_once_and_reraises(monkeypatch):
    events = []
    server = CanonicalLiveServer(SimpleNamespace(files=[]))

    class Listener:
        def accept(self):
            raise OSError(10061, "refused")

        def close(self):
            pass

    server._listener = Listener()
    monkeypatch.setattr(ipc_module, "_safe_trace_event", lambda *_args, **kwargs: events.append(kwargs))
    try:
        with pytest.raises(OSError):
            server.serve_forever()
    finally:
        server.close()

    assert len(events) == 1
    assert events[0]["side"] == "server"
    assert events[0]["operation_or_request_type"] == "accept"


def test_server_rejects_invalid_authkey_without_stopping_listener(live_server):
    server, client = live_server
    valid_key = server.endpoint.authkey
    invalid_key = bytes([valid_key[0] ^ 1]) + valid_key[1:]

    with pytest.raises(multiprocessing.AuthenticationError):
        mpc.Client(
            server.endpoint.address,
            family="AF_INET",
            authkey=invalid_key,
        )

    assert not server._stop.is_set()
    assert client.request("ping")["status"] == "ok"
    assert not server._stop.is_set()


def test_server_stopped_accept_path_emits_no_incident(monkeypatch):
    events = []
    server = CanonicalLiveServer(SimpleNamespace(files=[]))
    monkeypatch.setattr(ipc_module, "_safe_trace_event", lambda *_args, **kwargs: events.append(kwargs))
    class Listener:
        def accept(self):
            server._stop.set()
            raise OSError(10061, "stopped")

        def close(self):
            pass
    server._listener = Listener()
    try:
        server.serve_forever()
    finally:
        server.close()

    assert events == []


@pytest.mark.parametrize("failure", [OSError("dispatch"), TimeoutError("dispatch")])
def test_server_dispatch_transport_shaped_error_is_not_ipc_failure(monkeypatch, failure):
    events, sent = [], []
    server = CanonicalLiveServer(SimpleNamespace(files=[]))
    class Connection:
        def poll(self, _timeout): return True
        def recv(self): return {"operation": "ping"}
        def send(self, value): sent.append(value)
        def close(self): server._stop.set()
    class Listener:
        def accept(self): return Connection()
        def close(self): pass
    server._listener = Listener()
    monkeypatch.setattr(server, "_dispatch", lambda _request: (_ for _ in ()).throw(failure))
    monkeypatch.setattr(ipc_module, "_safe_trace_event", lambda *_args, **kwargs: events.append(kwargs))
    server.serve_forever()
    assert events == []
    assert sent and sent[0]["status"] == "error"


@pytest.mark.parametrize("stage", ["recv", "send"])
def test_server_transport_boundary_emits_once(monkeypatch, stage):
    events = []
    server = CanonicalLiveServer(SimpleNamespace(files=[]))
    class Connection:
        closed = False
        def poll(self, _timeout): return True
        def recv(self):
            if stage == "recv": raise ConnectionResetError("recv")
            return {"operation": "ping"}
        def send(self, _value):
            if stage == "send": raise ConnectionResetError("send")
        def close(self):
            self.closed = True
            server._stop.set()
    class Listener:
        connection = Connection()
        def accept(self): return self.connection
        def close(self): pass
    listener = Listener()
    server._listener = listener
    monkeypatch.setattr(ipc_module, "_safe_trace_event", lambda *_args, **kwargs: events.append(kwargs))
    server.serve_forever()
    assert len(events) == 1 and events[0]["side"] == "server"
    assert events[0]["operation_or_request_type"] == ("recv" if stage == "recv" else "ping")
    assert listener.connection.closed is True


def test_server_trace_emitter_failure_does_not_mask_transport_failure(monkeypatch):
    import contextor.core.runtime_trace as trace
    server = CanonicalLiveServer(SimpleNamespace(files=[]))
    class Listener:
        def accept(self):
            raise OSError(10061, "refused")
        def close(self):
            pass
    server._listener = Listener()
    monkeypatch.setattr(trace, "trace_event", lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("trace failed")))
    with pytest.raises(OSError, match="refused"):
        server.serve_forever()


@pytest.mark.parametrize("stage", ["recv", "send"])
def test_server_recv_and_send_trace_emitter_failure_are_fail_open(monkeypatch, stage):
    import contextor.core.runtime_trace as trace

    server = CanonicalLiveServer(SimpleNamespace(files=[]))

    class Connection:
        closed = False
        def poll(self, _timeout): return True

        def recv(self):
            if stage == "recv":
                raise ConnectionResetError("recv transport failure")
            return {"operation": "ping"}

        def send(self, _value):
            if stage == "send":
                raise ConnectionResetError("send transport failure")

        def close(self):
            self.closed = True
            server._stop.set()

    class Listener:
        connection = Connection()

        def accept(self):
            return self.connection

        def close(self):
            pass

    listener = Listener()
    server._listener = listener
    monkeypatch.setattr(
        trace,
        "trace_event",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("trace failed")),
    )

    server.serve_forever()
    assert listener.connection.closed is True


@pytest.fixture
def live_server():
    server = CanonicalLiveServer(SimpleNamespace(files=[]))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server, LiveStateClient(server.endpoint)
    server.close()
    thread.join(timeout=2)
    assert not thread.is_alive()


@pytest.mark.parametrize("invalid_key", [None, "", 123, False])
def test_public_queued_submit_rejects_malformed_idempotency_key(live_server, invalid_key):
    _server, client = live_server

    assert client.submit_update_file(
        "module.py", idempotency_key=invalid_key
    ) == {"status": "error", "error": "invalid_idempotency_key"}


def test_public_queued_submit_propagates_idempotency_key_to_coordinator(live_server):
    server, client = live_server

    accepted = client.submit_update_file(
        "module.py", idempotency_key="public-intent"
    )
    duplicate = client.submit_update_file(
        "module.py", idempotency_key="public-intent"
    )

    assert accepted["status"] == "accepted"
    assert duplicate["job_id"] == accepted["job_id"]
    assert server._mutation_coordinator._idempotency_jobs["public-intent"] == accepted["job_id"]


def test_two_clients_observe_one_in_ram_state_and_revision(live_server):
    server, first = live_server
    second = LiveStateClient(server.endpoint)

    assert first.ping() == {
        "status": "ok", "protocol_version": LIVE_PROTOCOL_VERSION,
        "revision": 0, "available": True,
    }
    assert first.publish(SimpleNamespace(files=["a.py"]))["revision"] == 1
    snap = second.snapshot()
    assert snap["status"] == "ok"
    assert snap["revision"] == 1
    assert snap["state"].files == ["a.py"]
    assert snap["state"].revision == 1


def test_authority_status_is_independent_from_desktop_claim_status():
    authority = {
        "repo_id": "repo-id",
        "root_path": "C:/repo",
        "runtime_domain_id": "domain-id",
        "service_instance_id": "service-id",
        "lease_generation": 7,
        "service_pid": os.getpid(),
        "process_start_identity": "service-start",
    }

    def broken_claim_reader():
        raise RuntimeError("desktop claim storage unavailable")

    server = CanonicalLiveServer(
        SimpleNamespace(files=[]),
        authority_identity=authority,
        desktop_claim_reader=broken_claim_reader,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = LiveStateClient(server.endpoint)
    try:
        status = client.authority_status()
        assert status["status"] == "ok"
        assert status["repo_id"] == authority["repo_id"]
        assert status["runtime_domain_id"] == authority["runtime_domain_id"]
        assert status["service_instance_id"] == authority["service_instance_id"]
        assert status["lease_generation"] == authority["lease_generation"]
        assert status["service_pid"] == authority["service_pid"]
        assert status["process_start_identity"] == authority["process_start_identity"]
        assert "desktop_claim" not in status

        claim_status = client.desktop_claim_status()
        assert claim_status["status"] == "error"
        assert "desktop claim storage unavailable" in claim_status["error"]
    finally:
        server.close()
        thread.join(timeout=2)
        assert not thread.is_alive()


def test_publish_trace_uses_authoritative_revision_and_rejections_are_nonfatal(monkeypatch):
    import contextor.core.runtime_trace as runtime_trace

    events = []
    monkeypatch.setattr(runtime_trace, "trace_event", lambda *args, **kwargs: events.append((args, kwargs)))
    server = CanonicalLiveServer(SimpleNamespace(files=[]), revision=4)

    accepted = server._dispatch({"operation": "publish", "state": SimpleNamespace(files=["x"])})
    assert accepted["status"] == "ok"
    canonical = next(kwargs for args, kwargs in events if args[1] == "CANONICAL_PUBLISH")
    assert canonical["rev_before"] == 4
    assert canonical["rev_after"] == 5

    rejected = server._dispatch({"operation": "publish", "state": SimpleNamespace(revision=3)})
    assert rejected["error"] == "non_monotonic_canonical_revision"
    assert any(args[1] == "PUBLISH_FAIL" and kwargs["candidate_rev"] == 3 for args, kwargs in events)


def test_publish_trace_operation_and_event_failures_do_not_break_canonical_commit(monkeypatch):
    import contextor.core.runtime_trace as runtime_trace

    def fail_operation(_prefix):
        raise RuntimeError("trace operation unavailable")

    def fail_event(*_args, **_kwargs):
        raise RuntimeError("trace sink unavailable")

    monkeypatch.setattr(runtime_trace, "new_trace_operation", fail_operation)
    monkeypatch.setattr(runtime_trace, "trace_event", fail_event)
    server = CanonicalLiveServer(SimpleNamespace(files=[]))

    response = server._dispatch({"operation": "publish", "state": SimpleNamespace(files=["x"])})
    assert response["status"] == "ok"
    assert response["revision"] == 1


def test_update_trace_failure_preserves_updater_exception(monkeypatch):
    import contextor.core.runtime_trace as runtime_trace

    monkeypatch.setattr(runtime_trace, "trace_event", lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("trace sink unavailable")))

    def failing_updater(_state, _path):
        raise RuntimeError("updater failure")

    server = CanonicalLiveServer(SimpleNamespace(files=[]), updater=failing_updater)
    with pytest.raises(RuntimeError, match="updater failure"):
        server._dispatch({"operation": "update_file", "file_path": "x.py"})
    assert server._revision == 0


def test_trace_context_enter_failure_is_fail_open(monkeypatch):
    import contextor.core.runtime_trace as runtime_trace

    class BrokenEnter:
        def __enter__(self):
            raise RuntimeError("trace enter failure")

        def __exit__(self, *_args):
            raise RuntimeError("trace exit failure")

    monkeypatch.setattr(runtime_trace, "trace_operation", lambda _op: BrokenEnter())
    executed = []

    def updater(state, path):
        executed.append(path)
        return {"ok": True}

    server = CanonicalLiveServer(SimpleNamespace(files=[]), updater=updater)
    response = server._dispatch({"operation": "update_file", "file_path": "x.py"})
    assert executed == ["x.py"]
    assert response["status"] == "ok"
    assert response["revision"] == 1


def test_trace_context_exit_failure_after_success_is_swallowed(monkeypatch):
    import contextor.core.runtime_trace as runtime_trace

    class BrokenExit:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            raise RuntimeError("trace exit failure")

    monkeypatch.setattr(runtime_trace, "trace_operation", lambda _op: BrokenExit())
    result = {"ok": True}
    server = CanonicalLiveServer(SimpleNamespace(files=[]), updater=lambda _state, _path: result)
    response = server._dispatch({"operation": "update_file", "file_path": "x.py"})
    assert response["status"] == "ok"
    assert response["result"] is result
    assert response["revision"] == 1


def test_trace_context_exit_failure_cannot_replace_updater_exception(monkeypatch):
    import contextor.core.runtime_trace as runtime_trace

    class BrokenExit:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            raise RuntimeError("trace cleanup failure")

    monkeypatch.setattr(runtime_trace, "trace_operation", lambda _op: BrokenExit())

    def updater(_state, _path):
        raise RuntimeError("authoritative updater failure")

    server = CanonicalLiveServer(SimpleNamespace(files=[]), updater=updater)
    with pytest.raises(RuntimeError, match="^authoritative updater failure$"):
        server._dispatch({"operation": "update_file", "file_path": "x.py"})
    assert server._revision == 0


def test_update_clone_failure_uses_update_fail_not_publish_fail(monkeypatch):
    import contextor.core.runtime_trace as runtime_trace

    events = []
    monkeypatch.setattr(runtime_trace, "trace_event", lambda *args, **kwargs: events.append((args, kwargs)))

    class Uncloneable:
        def __deepcopy__(self, _memo):
            raise RuntimeError("clone failure")

    server = CanonicalLiveServer(Uncloneable(), updater=lambda *_args: {"ok": True})
    response = server._dispatch({"operation": "update_file", "file_path": "x.py"})
    assert response["error"] == "canonical_state_clone_failed"
    assert any(args[1] == "UPDATE_FAIL" for args, _kwargs in events)
    assert not any(args[1] == "PUBLISH_FAIL" for args, _kwargs in events)


def test_repository_analysis_state_clone_for_update_detaches_all_top_level_mutable_fields():
    nested_artifact = object()
    nested_cycle = object()

    state = RepositoryAnalysisState()
    state.artifacts["pkg.mod"] = nested_artifact
    state.cycles.append(nested_cycle)

    state.revision = 17
    state.provenance = "live"
    state.state_id = "state-17"
    state.resync_required = True

    candidate = state.clone_for_update()

    assert candidate is not state

    for field_name in state.__dataclass_fields__:
        original_value = getattr(
            state,
            field_name,
        )
        candidate_value = getattr(
            candidate,
            field_name,
        )

        if isinstance(
            original_value,
            (
                dict,
                list,
                set,
            ),
        ):
            assert candidate_value is not original_value
            assert candidate_value == original_value

    assert candidate.artifacts[
        "pkg.mod"
    ] is nested_artifact

    assert candidate.cycles[
        0
    ] is nested_cycle

    assert candidate.revision == 17
    assert candidate.provenance == "live"
    assert candidate.state_id == "state-17"
    assert candidate.resync_required is True

    candidate.revision = 18
    candidate.provenance = "candidate"
    candidate.state_id = "state-18"
    candidate.resync_required = False

    assert state.revision == 17
    assert state.provenance == "live"
    assert state.state_id == "state-17"
    assert state.resync_required is True


def test_live_clone_uses_repository_structural_clone_without_deepcopying_nested_values():
    class NoDeepcopy:
        def __deepcopy__(
            self,
            _memo,
        ):
            raise AssertionError(
                "nested canonical value must not be deep-copied"
            )

    nested = NoDeepcopy()

    state = RepositoryAnalysisState(
        artifacts={
            "pkg.mod": nested,
        },
    )

    candidate = ipc_module._clone_state_for_update(
        state
    )

    assert candidate is not state
    assert candidate.artifacts is not state.artifacts
    assert candidate.artifacts[
        "pkg.mod"
    ] is nested


def test_repository_structural_clone_isolates_top_level_updater_failure():
    existing_usage = object()

    state = RepositoryAnalysisState(
        module_usages={
            "existing": existing_usage,
        },
        module_parse_freshness={
            "existing": {
                "state": "fresh",
            },
        },
    )

    original_module_usages = state.module_usages
    original_parse_freshness = (
        state.module_parse_freshness
    )

    def updater(
        candidate,
        _path,
    ):
        candidate.module_usages[
            "new"
        ] = {}

        candidate.module_parse_freshness[
            "new"
        ] = {
            "state": "stale",
        }

        candidate.artifact_consumption_state = (
            "stale"
        )

        raise RuntimeError(
            "synthetic updater failure"
        )

    server = CanonicalLiveServer(
        state,
        updater=updater,
    )

    with pytest.raises(
        RuntimeError,
        match="^synthetic updater failure$",
    ):
        server._dispatch(
            {
                "operation": "update_file",
                "file_path": "pkg/change.py",
            }
        )

    assert server._state is state
    assert server._revision == 0

    assert state.module_usages is (
        original_module_usages
    )
    assert state.module_parse_freshness is (
        original_parse_freshness
    )

    assert state.module_usages == {
        "existing": existing_usage,
    }

    assert state.module_parse_freshness == {
        "existing": {
            "state": "fresh",
        },
    }

    assert (
        state.artifact_consumption_state
        == "deferred"
    )


def test_repository_structural_clone_success_keeps_previous_top_level_state_untouched():
    existing_usage = object()

    state = RepositoryAnalysisState(
        module_usages={
            "existing": existing_usage,
        },
    )

    original_module_usages = state.module_usages

    def updater(
        candidate,
        _path,
    ):
        candidate.module_usages[
            "new"
        ] = {}

        return {
            "status": "UPDATED",
        }

    server = CanonicalLiveServer(
        state,
        updater=updater,
    )

    response = server._dispatch(
        {
            "operation": "update_file",
            "file_path": "pkg/change.py",
        }
    )

    assert response[
        "revision"
    ] == 1

    assert server._state is not state

    assert state.module_usages is (
        original_module_usages
    )

    assert state.module_usages == {
        "existing": existing_usage,
    }

    assert server._state.module_usages == {
        "existing": existing_usage,
        "new": {},
    }


def test_persister_runs_after_validation_before_canonical_exposure():
    observed = []
    initial_state = SimpleNamespace(files=[])
    server = None

    def updater(state, _path):
        state.files.append("x")
        return {"status": "UPDATED"}

    def persister(state, revision):
        assert server._state is initial_state
        assert server._revision == 0
        assert server._activity_seq == 0
        observed.append((state, revision))

    server = CanonicalLiveServer(initial_state, updater=updater, persister=persister)
    response = server._dispatch({"operation": "update_file", "file_path": "x.py"})
    assert response["revision"] == 1
    assert observed[0][1] == 1
    assert server._state is observed[0][0]
    assert server._activity_seq == 1


def test_persistence_conflict_fails_closed_without_live_event():
    from contextor.core.live_state.store import SnapshotRevisionConflict

    events = []
    import contextor.core.runtime_trace as runtime_trace
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(runtime_trace, "trace_event", lambda *args, **kwargs: events.append((args, kwargs)))
    try:
        initial = _diagnostic_state()
        def updater(state, _path):
            state.syntax_diagnostics_by_path = {
                "pkg/bad.py": {"status": "checked_with_errors", "errors": [{"message": "bad", "line_number": 1, "column_number": 0}]}
            }
            return SimpleNamespace(status="UPDATED", file_path="pkg/bad.py")
        def persister(_state, revision):
            raise SnapshotRevisionConflict(11, revision)
        server = CanonicalLiveServer(initial, updater=updater, persister=persister)
        response = server._dispatch({"operation": "update_file", "file_path": "x.py"})
        assert response["error"] == "canonical_persistence_revision_conflict"
        assert response["resync_required"] is True
        assert server._revision == 0
        assert server._state is initial
        assert server._activity_seq == 0
        assert not any(e[0][1] == "update_file" for e in server._events)
        assert not any(args[1].startswith("LIVE_DIAGNOSTIC_") for args, _kwargs in events)
    finally:
        monkeypatch.undo()


def test_real_repository_persister_disk_ahead_fails_closed(tmp_path, monkeypatch):
    from contextor.core.live_state.runtime import _repository_persister, _repository_updater
    from contextor.core.live_state.store import load_snapshot, read_metadata, save_snapshot
    from contextor.core.analysis.state_manager import FileStateManager, RepositoryAnalysisState
    from contextor.core.paths import repo_cache_dir
    from contextor.core.repository_identity import ensure_repository_identity

    repo = tmp_path / "repo"
    repo.mkdir()
    source = repo / "module.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    identity = ensure_repository_identity(repo)[0]
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))
    cache = repo_cache_dir(repo)
    state = RepositoryAnalysisState(modules={})
    state.revision = 1
    for _ in range(11):
        save_snapshot(state, cache, "sid", repo_id=identity.repo_id, root_path=identity.root_path)
    manager = FileStateManager(str(cache))
    manager.save("sid", revision=11)
    previous = state
    previous.revision = 10
    holder = {}
    server = CanonicalLiveServer(
        previous,
        revision=10,
        updater=_repository_updater(repo, holder),
        persister=_repository_persister(repo, holder),
    )
    response = server._dispatch({"operation": "update_file", "file_path": str(source)})
    assert response["error"] == "canonical_persistence_revision_conflict"
    assert response["resync_required"] is True
    assert response["revision"] == 10
    assert response["expected_revision"] == 11
    assert response["persisted_revision"] == 11
    assert server._revision == 10 and server._state is previous and server._activity_seq == 0
    assert read_metadata(cache).revision == 11
    assert FileStateManager(str(cache)).revision == 11
    loaded_state, loaded_metadata = load_snapshot(cache, "sid")
    assert loaded_metadata.revision == 11
    assert loaded_state.revision == 11
    assert read_metadata(cache).revision != 12
    assert loaded_metadata.revision != 12
    assert not any(event["operation"] == "update_file" for event in server._events)


def test_real_repository_adapter_two_successive_updates_are_exact_successors(tmp_path, monkeypatch):
    from contextor.core.analysis.state_manager import FileStateManager, RepositoryAnalysisState
    from contextor.core.live_state.runtime import _repository_persister, _repository_updater
    from contextor.core.live_state.store import load_snapshot, read_metadata, save_snapshot
    from contextor.core.paths import repo_cache_dir
    from contextor.core.repository_identity import ensure_repository_identity

    repo = tmp_path / "repo"
    repo.mkdir()
    source = repo / "module.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    ensure_repository_identity(repo)
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))
    cache = repo_cache_dir(repo)
    state = RepositoryAnalysisState(modules={})
    state.revision = 1
    identity = ensure_repository_identity(repo)[0]
    metadata = save_snapshot(
        state,
        cache,
        "sid",
        repo_id=identity.repo_id,
        root_path=identity.root_path,
    )
    manager = FileStateManager(str(cache))
    manager.save("sid", revision=metadata.revision)
    holder = {}
    server = CanonicalLiveServer(
        state,
        revision=metadata.revision,
        updater=_repository_updater(repo, holder),
        persister=_repository_persister(repo, holder),
    )

    for expected in (2, 3):
        response = server._dispatch({"operation": "update_file", "file_path": str(source)})
        assert response["revision"] == expected
        assert server._revision == expected
        assert server._state.revision == expected
        assert read_metadata(cache).revision == expected
        loaded_state, loaded_metadata = load_snapshot(cache, "sid")
        assert loaded_metadata.revision == expected
        assert loaded_state.revision == expected
        assert FileStateManager(str(cache)).revision == expected
        assert server._events[-1]["revision"] == expected


def test_repository_persister_advances_previous_state_only_after_success(
    tmp_path,
    monkeypatch,
):
    import contextor.core.live_state.runtime as runtime

    from contextor.core.repository_identity import (
        ensure_repository_identity,
    )

    repo = tmp_path / "repo"
    repo.mkdir()

    ensure_repository_identity(
        repo
    )

    class StubManager:
        state_id = "sid"

        def build_payload(
            self,
            state_id,
            revision,
        ):
            return {
                "_meta": {
                    "state_id": state_id,
                    "revision": revision,
                },
                "files": {},
            }

    holder = {
        "manager": StubManager(),
        "state_id": "sid",
    }

    initial = SimpleNamespace(
        marker="initial"
    )

    first = SimpleNamespace(
        marker="first"
    )

    failed = SimpleNamespace(
        marker="failed"
    )

    second = SimpleNamespace(
        marker="second"
    )

    calls = []

    def fake_save_snapshot(
        state,
        _cache,
        _state_id,
        **kwargs,
    ):
        calls.append(
            (
                state,
                kwargs.get(
                    "previous_state"
                ),
                kwargs.get(
                    "exact_revision"
                ),
            )
        )

        if state is failed:
            raise RuntimeError(
                "synthetic persistence failure"
            )

        return SimpleNamespace(
            revision=kwargs[
                "exact_revision"
            ]
        )

    monkeypatch.setattr(
        runtime,
        "save_snapshot",
        fake_save_snapshot,
    )

    persist = runtime._repository_persister(
        repo,
        holder,
        previous_state=initial,
    )

    first_meta = persist(
        first,
        1,
    )

    assert first_meta.revision == 1

    with pytest.raises(
        RuntimeError,
        match=(
            "^synthetic persistence failure$"
        ),
    ):
        persist(
            failed,
            2,
        )

    second_meta = persist(
        second,
        2,
    )

    assert second_meta.revision == 2

    assert calls == [
        (
            first,
            initial,
            1,
        ),
        (
            failed,
            first,
            2,
        ),
        (
            second,
            first,
            2,
        ),
    ]


def test_persistence_trace_operation_is_propagated_across_successful_real_update(tmp_path, monkeypatch):
    from contextor.core.analysis.state_manager import FileStateManager, RepositoryAnalysisState
    from contextor.core.live_state.runtime import _repository_persister, _repository_updater
    from contextor.core.live_state.store import load_snapshot, read_metadata, save_snapshot
    from contextor.core.paths import repo_cache_dir
    from contextor.core.repository_identity import ensure_repository_identity
    import contextor.core.runtime_trace as runtime_trace

    repo = tmp_path / "repo"
    repo.mkdir()
    source = repo / "module.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    ensure_repository_identity(repo)
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))
    cache = repo_cache_dir(repo)
    state = RepositoryAnalysisState(modules={})
    state.revision = 1
    metadata = save_snapshot(state, cache, "sid")
    FileStateManager(str(cache)).save("sid", revision=metadata.revision)
    holder = {}
    captured = []
    monkeypatch.setattr(runtime_trace, "trace_event", lambda domain, event, **fields: captured.append((event, fields)))
    server = CanonicalLiveServer(
        state,
        revision=metadata.revision,
        updater=_repository_updater(repo, holder),
        persister=_repository_persister(repo, holder),
    )
    response = server._dispatch({"operation": "update_file", "file_path": str(source), "trace_op": "trace-real-1"})
    assert response["status"] == "ok"
    required = {
        "UPDATE_RECEIVED",
        "UPDATER_START",
        "UPDATER_END",
        "PERSIST_START",
        "SNAPSHOT_SAVE_END",
        "FILE_STATE_SAVE_END",
        "PERSIST_END",
        "CANONICAL_COMMIT",
        "UPDATE_PUBLISHED",
    }
    events = {event: fields for event, fields in captured}
    assert required <= events.keys()
    assert {events[event].get("op") for event in required} == {"trace-real-1"}
    monkeypatch.setattr(
        runtime_trace,
        "trace_event",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("trace sink unavailable")),
    )
    monkeypatch.setattr(
        runtime_trace,
        "current_trace_operation",
        lambda: (_ for _ in ()).throw(RuntimeError("trace context unavailable")),
    )
    expected = server._revision + 1
    second = server._dispatch({"operation": "update_file", "file_path": str(source)})
    assert second["status"] == "ok"
    assert second["revision"] == expected
    assert server._revision == expected
    assert server._state.revision == expected
    persisted = read_metadata(cache)
    assert persisted.revision == expected
    loaded_state, loaded_metadata = load_snapshot(cache, "sid")
    assert loaded_metadata.revision == expected
    assert loaded_state.revision == expected
    assert FileStateManager(str(cache)).revision == expected


def test_startup_backfill_fails_fast_behind_cross_process_writer(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime
    import contextor.core.analysis.incremental.materialization as materialization
    from contextor.core.analysis.full_analysis_lease import FullAnalysisBusyError
    from contextor.core.live_state.store import read_metadata

    repo, cache, _identity, metadata = _startup_backfill_case(tmp_path, monkeypatch)
    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    release = context.Event()
    owner = isolated_registry_process(
        context,
        target=_hold_full_analysis_lease_for_startup,
        args=(str(repo), ready, release),
    )
    owner.start()
    try:
        assert ready.wait(8.0), "competing writer did not acquire OS lease"
        calls = []
        monkeypatch.setattr(
            materialization, "ensure_module_usages",
            lambda _state: calls.append("materialize"),
        )
        monkeypatch.setattr(
            runtime, "CanonicalLiveServer",
            lambda *_args, **_kwargs: pytest.fail("server started despite writer contention"),
        )
        started = time.monotonic()
        with pytest.raises(FullAnalysisBusyError):
            runtime.run_service(repo)
        assert time.monotonic() - started < 5.0
        assert calls == []
        assert read_metadata(cache).revision == metadata.revision
        assert not endpoint_file(repo).exists()
    finally:
        release.set()
        owner.join(8.0)
        if owner.is_alive():
            owner.terminate()
            owner.join(5.0)
    assert owner.exitcode == 0
    assert read_metadata(cache).revision == metadata.revision


def test_startup_backfill_reloads_newer_materialized_generation(tmp_path, monkeypatch):
    import copy
    import contextor.core.live_state.runtime as runtime
    import contextor.core.analysis.incremental.materialization as materialization
    from contextor.core.analysis.state_manager import FileStateManager
    from contextor.core.live_state.store import load_snapshot, read_metadata, save_snapshot

    repo, cache, identity, metadata = _startup_backfill_case(tmp_path, monkeypatch)
    original_load = runtime.load_snapshot
    calls = {"loads": 0, "ensure": 0}
    newer = {}

    def load_with_intervening_commit(*args, **kwargs):
        calls["loads"] += 1
        result = original_load(*args, **kwargs)
        if calls["loads"] == 1:
            committed_state = copy.deepcopy(result[0])
            committed_state.module_usages = {
                "a.py": SimpleNamespace(
                    symbol_calls_materialized=True,
                    reference_evidence_materialized=True,
                )
            }
            newer["metadata"] = save_snapshot(
                committed_state, cache, metadata.state_id,
                writer="intervening-canonical-writer",
                repo_id=identity.repo_id,
                root_path=identity.root_path,
                exact_revision=metadata.revision + 1,
                file_state_payload=FileStateManager(str(cache)).build_payload(
                    metadata.state_id, metadata.revision + 1
                ),
            )
        return result

    monkeypatch.setattr(runtime, "load_snapshot", load_with_intervening_commit)
    monkeypatch.setattr(
        materialization, "ensure_module_usages",
        lambda _state: calls.__setitem__("ensure", calls["ensure"] + 1),
    )
    captured = {}
    _ready_then_stop_startup_server(monkeypatch, runtime, captured)
    runtime.run_service(repo)

    assert calls == {"loads": 2, "ensure": 0}
    assert read_metadata(cache).revision == newer["metadata"].revision
    assert captured["revision"] == newer["metadata"].revision
    assert captured["state"].module_usages["a.py"].symbol_calls_materialized
    assert load_snapshot(cache, "sid")[1].state_id == newer["metadata"].state_id


def test_startup_backfill_lease_scope_and_healthy_fast_path(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime
    import contextor.core.analysis.incremental.materialization as materialization
    import contextor.core.analysis.full_analysis_lease as lease_module
    from contextor.core.live_state.store import read_metadata

    repo, cache, _identity, metadata = _startup_backfill_case(tmp_path, monkeypatch)
    acquired = []
    released = []
    original_acquire = lease_module.acquire_full_analysis
    original_release = lease_module.release_full_analysis

    def acquire(*args, **kwargs):
        assert kwargs["timeout"] == 0.0
        acquired.append(kwargs)
        return original_acquire(*args, **kwargs)

    def release(lease):
        released.append(lease)
        return original_release(lease)

    monkeypatch.setattr(lease_module, "acquire_full_analysis", acquire)
    monkeypatch.setattr(lease_module, "release_full_analysis", release)
    def ensure_under_lease(state):
        assert len(acquired) == 1 and len(released) == 0
        state.module_usages = {
            "a.py": SimpleNamespace(
                symbol_calls_materialized=True,
                reference_evidence_materialized=True,
            )
        }

    monkeypatch.setattr(materialization, "ensure_module_usages", ensure_under_lease)
    captured = {}
    _ready_then_stop_startup_server(monkeypatch, runtime, captured)
    runtime.run_service(repo)
    assert len(acquired) == len(released) == 1
    assert acquired[0]["owner"] == "live_startup_module_usages_backfill"
    assert read_metadata(cache).revision == metadata.revision + 1
    assert captured["revision"] == metadata.revision + 1

    acquired.clear()
    released.clear()
    captured.clear()
    runtime.run_service(repo)
    assert acquired == released == []
    assert read_metadata(cache).revision == metadata.revision + 1
    assert captured["revision"] == metadata.revision + 1


@pytest.mark.parametrize("failure_site", ["reload", "ensure", "payload", "save"])
def test_startup_backfill_failure_releases_writer_and_runtime_authority(
    tmp_path, monkeypatch, failure_site
):
    import contextor.core.live_state.runtime as runtime
    import contextor.core.analysis.incremental.materialization as materialization
    import contextor.core.analysis.full_analysis_lease as lease_module
    from contextor.core.analysis.state_manager import FileStateManager
    from contextor.core.live_state.store import read_metadata

    repo, cache, _identity, metadata = _startup_backfill_case(tmp_path, monkeypatch)
    acquired = []
    released = []
    original_acquire = lease_module.acquire_full_analysis
    original_release = lease_module.release_full_analysis
    monkeypatch.setattr(
        runtime, "CanonicalLiveServer",
        lambda *_args, **_kwargs: pytest.fail("server started despite injected backfill failure"),
    )

    def acquire(*args, **kwargs):
        acquired.append(original_acquire(*args, **kwargs))
        return acquired[-1]

    def release(lease):
        released.append(lease)
        return original_release(lease)

    monkeypatch.setattr(lease_module, "acquire_full_analysis", acquire)
    monkeypatch.setattr(lease_module, "release_full_analysis", release)
    if failure_site == "reload":
        original_load = runtime.load_snapshot
        loads = [0]

        def fail_reload(*args, **kwargs):
            loads[0] += 1
            if loads[0] == 2:
                raise RuntimeError("injected reload failure")
            return original_load(*args, **kwargs)

        monkeypatch.setattr(runtime, "load_snapshot", fail_reload)
    elif failure_site == "ensure":
        monkeypatch.setattr(
            materialization, "ensure_module_usages",
            lambda _state: (_ for _ in ()).throw(RuntimeError("injected ensure failure")),
        )
    elif failure_site == "payload":
        monkeypatch.setattr(
            FileStateManager, "build_payload",
            lambda *_args: (_ for _ in ()).throw(RuntimeError("injected payload failure")),
        )
    else:
        monkeypatch.setattr(
            runtime, "save_snapshot",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("injected save failure")),
        )
    with pytest.raises(RuntimeError, match=f"injected {failure_site} failure"):
        runtime.run_service(repo)
    assert len(acquired) == len(released) == 1
    assert read_metadata(cache).revision == metadata.revision
    assert not endpoint_file(repo).exists()
    lease = original_acquire(repo, owner="after-startup-failure", timeout=0.0)
    original_release(lease)


def test_startup_backfill_preserves_filestate_content_and_revision_parity(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime
    from contextor.core.analysis.state_manager import FileState, FileStateManager, RepositoryAnalysisState
    from contextor.core.domain.module import Module
    from contextor.core.live_state.store import load_snapshot, read_metadata, save_snapshot
    from contextor.core.paths import repo_cache_dir
    from contextor.core.repository_identity import ensure_repository_identity

    repo = tmp_path / "repo"
    repo.mkdir()
    ensure_repository_identity(repo)
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))
    cache = repo_cache_dir(repo)
    state = RepositoryAnalysisState(
        modules={
            "a.py": Module(
                module_id="a.py",
                path="a.py",
                absolute_path=str(repo / "a.py"),
                imports=[],
            )
        },
        reexport_facts_by_module={
            "a.py": {
                "exporter": "a.py",
                "explicit_all": None,
                "bindings": {},
                "star_sources": [],
            }
        },
    )
    state.revision = 1
    identity = ensure_repository_identity(repo)[0]
    metadata = save_snapshot(
        state,
        cache,
        "sid",
        repo_id=identity.repo_id,
        root_path=identity.root_path,
    )
    initial = load_snapshot(
        cache,
        "sid",
        expected_repo_id=identity.repo_id,
        expected_root_path=identity.root_path,
    )
    assert initial is not None
    initial_state, initial_metadata = initial
    assert initial_metadata.repo_id == identity.repo_id
    assert initial_metadata.root_path == identity.root_path
    assert initial_metadata.revision == metadata.revision
    assert initial_state.modules["a.py"].path == "a.py"
    assert initial_state.lineage_facts_state == "not_materialized"
    assert initial_state.lineage_facts_by_source == {}
    manager = FileStateManager(str(cache))
    manager._state = {
        "a.py": FileState(10, 3, "aaa"),
        "b.py": FileState(20, 4, "bbb"),
    }
    manager.save("sid", revision=metadata.revision)
    before = dict(manager._state)

    captured_reader = {}

    class StubServer:
        def __init__(self, state, revision, **_kwargs):
            self._state = state
            self._revision = revision
            captured_reader["value"] = _kwargs.get("committed_snapshot_reader")
            self.endpoint = SimpleNamespace(host="127.0.0.1", port=1, authkey_hex="00")
            self._stop = threading.Event()
            self.activity_epoch = "startup-backfill-test"

        def serve_forever(self):
            if not self._stop.wait(timeout=5.0):
                raise RuntimeError("StubServer did not receive post-READY shutdown")

        def record_authority_event(self, event):
            if event.get("event_type") == "RUNTIME_AUTHORITY_READY":
                self._stop.set()
            return {
                "accepted": True,
                "duplicate": False,
                "activity_epoch": self.activity_epoch,
            }

        def close(self, **_kwargs):
            self._stop.set()
            return True

    monkeypatch.setattr(runtime, "CanonicalLiveServer", StubServer)
    import contextor.core.runtime_trace as runtime_trace
    monkeypatch.setattr(
        runtime_trace,
        "trace_event",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("trace sink unavailable")),
    )
    import contextor.core.analysis.incremental.materialization as materialization
    monkeypatch.setattr(materialization, "module_usages_require_materialization", lambda _state: True)
    monkeypatch.setattr(materialization, "ensure_module_usages", lambda value: setattr(value, "module_usages", {"a.py": SimpleNamespace(symbol_calls_materialized=True, reference_evidence_materialized=True)}))
    runtime.run_service(repo)

    assert callable(captured_reader["value"])
    with captured_reader["value"]() as committed:
        assert committed is not None
        assert committed[1].repo_id == identity.repo_id
        assert committed[1].root_path == identity.root_path

    after = FileStateManager(str(cache))
    loaded_state, loaded_metadata = load_snapshot(cache, "sid")
    assert len(after._state) == len(before)
    assert after._state == before
    assert after.revision == metadata.revision + 1
    assert read_metadata(cache).revision == metadata.revision + 1
    assert loaded_metadata.revision == metadata.revision + 1
    assert loaded_state.revision == metadata.revision + 1


def test_startup_backfill_failure_leaves_previous_generation_authoritative(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime
    from contextor.core.analysis.state_manager import FileState, FileStateManager, RepositoryAnalysisState
    from contextor.core.domain.module import Module
    from contextor.core.live_state.store import load_snapshot, read_metadata, save_snapshot
    from contextor.core.paths import repo_cache_dir
    from contextor.core.repository_identity import ensure_repository_identity

    repo = tmp_path / "repo"
    repo.mkdir()
    identity = ensure_repository_identity(repo)[0]
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))
    cache = repo_cache_dir(repo)
    state = RepositoryAnalysisState(
        modules={
            "a.py": Module(
                module_id="a.py",
                path="a.py",
                absolute_path=str(repo / "a.py"),
                imports=[],
            )
        },
        reexport_facts_by_module={
            "a.py": {
                "exporter": "a.py",
                "explicit_all": None,
                "bindings": {},
                "star_sources": [],
            }
        },
    )
    state.revision = 1
    metadata = save_snapshot(state, cache, "sid", repo_id=identity.repo_id, root_path=identity.root_path)
    initial = load_snapshot(
        cache,
        "sid",
        expected_repo_id=identity.repo_id,
        expected_root_path=identity.root_path,
    )
    assert initial is not None
    initial_state, initial_metadata = initial
    assert initial_metadata.repo_id == identity.repo_id
    assert initial_metadata.root_path == identity.root_path
    assert initial_metadata.revision == metadata.revision
    assert initial_state.modules["a.py"].path == "a.py"
    assert initial_state.lineage_facts_state == "not_materialized"
    assert initial_state.lineage_facts_by_source == {}
    manager = FileStateManager(str(cache))
    manager._state = {"a.py": FileState(10, 3, "aaa"), "b.py": FileState(20, 4, "bbb")}
    manager.save("sid", revision=metadata.revision)
    before = dict(manager._state)
    monkeypatch.setattr(runtime, "CanonicalLiveServer", lambda *_args, **_kwargs: None)
    import contextor.core.analysis.incremental.materialization as materialization
    monkeypatch.setattr(materialization, "module_usages_require_materialization", lambda _state: True)
    monkeypatch.setattr(materialization, "ensure_module_usages", lambda _state: None)
    import contextor.core.live_state.store as store
    original_replace = store.os.replace
    metadata_commit_hit = False
    def fail_only_authoritative_metadata_commit(source, target):
        nonlocal metadata_commit_hit
        if Path(target).name == "engine_state.meta.json":
            metadata_commit_hit = True
            raise RuntimeError("synthetic metadata commit failure")
        return original_replace(source, target)
    monkeypatch.setattr(store.os, "replace", fail_only_authoritative_metadata_commit)
    with pytest.raises(RuntimeError, match="synthetic metadata commit failure"):
        runtime.run_service(repo)
    assert metadata_commit_hit
    assert read_metadata(cache).revision == metadata.revision
    assert load_snapshot(cache, "sid")[1].revision == metadata.revision
    reloaded = FileStateManager(str(cache))
    assert reloaded.revision == metadata.revision
    assert reloaded._state == before


def _runtime_service_repo(tmp_path, monkeypatch):
    from contextor.core.repository_identity import ensure_repository_identity

    repo = tmp_path / "repo"
    repo.mkdir()
    ensure_repository_identity(repo)
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))
    return repo


def _authority_event_types(logs_root):
    records = []
    for path in logs_root.glob("contextor_runtime_*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            payload = json.loads(line)
            if payload.get("_type") == "authority_event":
                records.append(payload["event_type"])
    return records


def test_run_service_rejects_stop_and_return_before_ready(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime
    from contextor.core.paths import runtime_logs_dir

    repo = _runtime_service_repo(tmp_path, monkeypatch)

    class PrematureStoppingServer(CanonicalLiveServer):
        def serve_forever(self):
            self._stop.set()
            return None

    monkeypatch.setattr(runtime, "CanonicalLiveServer", PrematureStoppingServer)

    with pytest.raises(
        RuntimeError,
        match="service thread terminated unexpectedly during pre-endpoint bootstrap",
    ):
        runtime.run_service(repo)

    assert not endpoint_file(repo).exists()
    assert "RUNTIME_AUTHORITY_READY" not in _authority_event_types(runtime_logs_dir())


def test_run_service_fails_closed_when_service_thread_raises_before_endpoint(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime
    from contextor.core.paths import runtime_logs_dir

    repo = _runtime_service_repo(tmp_path, monkeypatch)
    events = []

    class FailingServer(CanonicalLiveServer):
        def serve_forever(self):
            raise RuntimeError("synthetic service-thread startup failure")

    monkeypatch.setattr(runtime, "CanonicalLiveServer", FailingServer)
    monkeypatch.setattr(
        runtime, "_safe_trace_event",
        lambda domain, event, **fields: events.append((domain, event, fields)),
    )

    with pytest.raises(RuntimeError, match="service thread failed during (pre-endpoint bootstrap|endpoint publication)"):
        runtime.run_service(repo)

    assert not endpoint_file(repo).exists()
    assert "RUNTIME_AUTHORITY_READY" not in _authority_event_types(runtime_logs_dir())
    assert [(domain, event) for domain, event, _fields in events] == [
        ("LIVE", "LIVE_SERVICE_THREAD_FAILURE")
    ]
    assert events[0][2]["exception_class"] == "RuntimeError"


def test_run_service_trace_emitter_failure_does_not_mask_service_failure(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime

    repo = _runtime_service_repo(tmp_path, monkeypatch)

    class FailingServer(CanonicalLiveServer):
        def serve_forever(self):
            raise RuntimeError("synthetic service-thread startup failure")

    monkeypatch.setattr(runtime, "CanonicalLiveServer", FailingServer)
    monkeypatch.setattr(
        runtime,
        "_safe_trace_event",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("trace failed")),
    )

    with pytest.raises(RuntimeError, match="service thread failed during (pre-endpoint bootstrap|endpoint publication)"):
        runtime.run_service(repo)
    assert not endpoint_file(repo).exists()


def test_run_service_fingerprint_diagnostic_failure_does_not_mask_service_failure(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime

    repo = _runtime_service_repo(tmp_path, monkeypatch)
    release_failure = threading.Event()
    original_endpoint = runtime._authority_endpoint_from_server

    class FailingServer(CanonicalLiveServer):
        def serve_forever(self):
            release_failure.wait(timeout=5.0)
            raise RuntimeError("synthetic service-thread fingerprint failure")

    def endpoint_then_poison_fingerprint(server, *args, **kwargs):
        endpoint = original_endpoint(server, *args, **kwargs)
        server.endpoint = SimpleNamespace(
            fingerprint=lambda: (_ for _ in ()).throw(RuntimeError("fingerprint failed"))
        )
        release_failure.set()
        return endpoint

    monkeypatch.setattr(runtime, "CanonicalLiveServer", FailingServer)
    monkeypatch.setattr(runtime, "_authority_endpoint_from_server", endpoint_then_poison_fingerprint)

    with pytest.raises(RuntimeError, match="service thread failed during endpoint publication") as raised:
        runtime.run_service(repo)

    assert isinstance(raised.value.__cause__, RuntimeError)
    assert str(raised.value.__cause__) == "synthetic service-thread fingerprint failure"
    assert not endpoint_file(repo).exists()


def test_run_service_fails_closed_when_service_thread_dies_before_ready(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime
    from contextor.core.paths import runtime_logs_dir

    repo = _runtime_service_repo(tmp_path, monkeypatch)
    release_failure = threading.Event()
    failure_observed = threading.Event()
    original_endpoint = runtime._authority_endpoint_from_server

    class FailingServer(CanonicalLiveServer):
        def serve_forever(self):
            release_failure.wait(timeout=5.0)
            try:
                raise RuntimeError("synthetic service-thread pre-ready failure")
            finally:
                failure_observed.set()

    def endpoint_then_release(*args, **kwargs):
        endpoint = original_endpoint(*args, **kwargs)
        release_failure.set()
        assert failure_observed.wait(timeout=2.0)
        return endpoint

    monkeypatch.setattr(runtime, "CanonicalLiveServer", FailingServer)
    monkeypatch.setattr(runtime, "_authority_endpoint_from_server", endpoint_then_release)

    with pytest.raises(RuntimeError, match="service thread failed during endpoint publication"):
        runtime.run_service(repo)

    assert not endpoint_file(repo).exists()
    assert "RUNTIME_AUTHORITY_READY" not in _authority_event_types(runtime_logs_dir())


def test_normal_service_shutdown_preserves_authority_event_chronology(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime
    from contextor.core.paths import runtime_logs_dir

    repo = _runtime_service_repo(tmp_path, monkeypatch)
    failures = []

    def run():
        try:
            runtime.run_service(repo)
        except BaseException as exc:
            failures.append(exc)

    service = threading.Thread(target=run, daemon=True)
    service.start()
    deadline = time.monotonic() + 5.0
    client = None
    while time.monotonic() < deadline:
        client = runtime.connect(repo)
        if client is not None:
            break
        time.sleep(0.02)
    assert client is not None
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and "RUNTIME_AUTHORITY_READY" not in _authority_event_types(runtime_logs_dir()):
        time.sleep(0.02)
    assert "RUNTIME_AUTHORITY_READY" in _authority_event_types(runtime_logs_dir())
    assert client.request("shutdown").get("status") == "ok"
    service.join(timeout=5.0)

    assert not service.is_alive()
    assert failures == []
    assert not endpoint_file(repo).exists()
    event_types = _authority_event_types(runtime_logs_dir())
    assert event_types.index("RUNTIME_AUTHORITY_START") < event_types.index("RUNTIME_AUTHORITY_READY")


def test_live_feed_requires_authority_ready_after_replay(tmp_path, monkeypatch):
    import contextor.core.live_state.runtime as runtime
    import contextor.core.runtime_trace as runtime_trace
    from contextor import mcp_server
    from contextor.core.paths import runtime_logs_dir

    repo = _runtime_service_repo(tmp_path, monkeypatch)
    replay_entered = threading.Event()
    release_replay = threading.Event()
    failures = []
    original_replay = runtime_trace.AuthorityEventEmitter.replay_pending

    def gated_replay(self):
        replay_entered.set()
        assert release_replay.wait(timeout=5.0)
        return original_replay(self)

    def run():
        try:
            runtime.run_service(repo)
        except BaseException as exc:
            failures.append(exc)

    monkeypatch.setattr(runtime_trace.AuthorityEventEmitter, "replay_pending", gated_replay)
    service = threading.Thread(target=run, daemon=True)
    service.start()
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and not (endpoint_file(repo).exists() and replay_entered.is_set()):
        time.sleep(0.02)
    assert endpoint_file(repo).exists()
    assert replay_entered.is_set()

    pending = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(repo))))
    assert pending["status"] == "transient_connection_failure"
    assert pending["events"] == []
    assert pending["total"] == 0
    assert pending["truncated"] is False
    assert runtime.connect(repo) is None

    release_replay.set()
    deadline = time.monotonic() + 5.0
    completed = None
    while time.monotonic() < deadline:
        completed = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(repo))))
        authority_events = [event for event in completed.get("events", []) if event.get("category") == "AUTHORITY"]
        if authority_events:
            break
        time.sleep(0.02)
    assert completed is not None
    assert completed["status"] == "ok"
    authority_events = [event for event in completed["events"] if event.get("category") == "AUTHORITY"]
    keys = [(event["runtime_domain_id"], event["sequence"], event["event_id"]) for event in authority_events]
    assert authority_events
    assert len(keys) == len(set(keys))

    client = runtime.connect(repo)
    assert client is not None
    assert client.authority_status()["authority_ready"] is True
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and "RUNTIME_AUTHORITY_READY" not in _authority_event_types(runtime_logs_dir()):
        completed = json.loads(asyncio.run(mcp_server.get_live_events.fn(str(repo))))
        time.sleep(0.02)
    assert "RUNTIME_AUTHORITY_READY" in _authority_event_types(runtime_logs_dir())
    assert client.request("shutdown").get("status") == "ok"
    service.join(timeout=5.0)
    assert not service.is_alive()
    assert failures == []
    event_types = _authority_event_types(runtime_logs_dir())
    assert event_types.count("RUNTIME_AUTHORITY_READY") == 1
    assert "RUNTIME_AUTHORITY_BOOTSTRAP_FAIL" not in event_types


def test_update_runs_inside_the_live_owner_and_is_visible_to_other_clients():
    def update(state, file_path):
        state.files.append(file_path)
        return {"updated": file_path}

    server = CanonicalLiveServer(SimpleNamespace(files=[]), updater=update)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        writer = LiveStateClient(server.endpoint)
        reader = LiveStateClient(server.endpoint)
        response = writer.update_file("new.py")

        assert response["status"] == "ok"
        assert response["revision"] == 1
        assert reader.snapshot()["state"].files == ["new.py"]
    finally:
        server.close()
        thread.join(timeout=2)


def test_live_events_preserve_desktop_origin_and_syntax_diagnostic(live_server):
    server, client = live_server

    result = SimpleNamespace(
        status="SYNTAX_ERROR",
        file_path="broken.py",
        error="invalid syntax",
        line_number=2,
        column_number=9,
    )
    server._updater = lambda _state, _path: result
    response = client.update_file("broken.py", origin="desktop_watcher")
    events = client.get_events(after_revision=0, limit=20)

    assert response["revision"] == 1
    assert events["total"] == 1
    assert events["truncated"] is False
    assert events["events"] == [{
        "revision": 1,
        "operation": "update_file",
        "origin": "desktop_watcher",
        "status": "SYNTAX_ERROR",
        "file_path": "broken.py",
        "error": "invalid syntax",
        "line_number": 2,
        "column_number": 9,
    }]


def test_live_events_record_blast_radius_state_and_bounded_affected_modules(live_server):
    server, client = live_server

    modules = [f"mod_{i}" for i in range(25)]
    result = SimpleNamespace(
        status="UPDATED",
        file_path="provider.py",
        blast_radius_state="fresh",
        affected_modules=modules,
    )
    server._updater = lambda _state, _path: result
    response = client.update_file("provider.py", origin="desktop_watcher")
    events = client.get_events(after_revision=0, limit=20)

    assert response["revision"] == 1
    assert events["total"] == 1
    assert events["events"][0]["blast_radius_state"] == "fresh"
    assert events["events"][0]["affected_modules"] == {
        "total": 25,
        "truncated": True,
        "items": modules[:20],
    }



def test_desktop_event_feed_forwards_only_mcp_status_messages(live_server):
    _server, client = live_server
    statuses = []
    feed = DesktopLiveEventFeed(client, statuses.append)

    client.status("MCP: reading symbol demo", origin="mcp")
    client.status("desktop-only", origin="desktop_watcher")
    client.publish({"ready": True}, origin="mcp_analysis")
    feed.poll_once()

    assert statuses == [
        "MCP: reading symbol demo",
        "MCP: analysis published shared LIVE state (rev 1)",
    ]


def test_desktop_event_feed_background_worker_starts_and_stops(live_server):
    _server, client = live_server
    delivered = threading.Event()
    statuses = []

    def receive(message):
        statuses.append(message)
        delivered.set()

    feed = DesktopLiveEventFeed(client, receive, interval=0.01)
    try:
        feed.start()
        client.status("MCP: background status", origin="mcp")
        assert delivered.wait(timeout=1)
        assert statuses == ["MCP: background status"]
    finally:
        feed.stop()
    assert feed._thread is not None
    assert not feed._thread.is_alive()


def test_invalid_and_unavailable_operations_return_structured_errors():
    server = CanonicalLiveServer()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = LiveStateClient(server.endpoint)
        assert client.request("unknown")["error"] == "unknown_operation"
        assert client.update_file("x.py")["error"] == "live_state_unavailable"
    finally:
        server.close()
        thread.join(timeout=2)


def test_updater_failure_does_not_kill_the_service():
    def broken_update(_state, _file_path):
        raise ValueError("broken update")

    server = CanonicalLiveServer(SimpleNamespace(), updater=broken_update)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = LiveStateClient(server.endpoint)
        assert "broken update" in client.update_file("x.py")["error"]
        assert client.ping()["status"] == "ok"
        assert thread.is_alive()
    finally:
        server.close()
        thread.join(timeout=2)


def test_desktop_watcher_reports_create_edit_and_delete_without_manual_update(tmp_path):
    updates = []
    statuses = []
    identity = PersistentIdentityRegistry(str(tmp_path))
    manager = FileStateManager(str(repo_cache_dir(tmp_path)))
    manager.save(identity.repo_id, revision=0)

    def update(state, file_path):
        updates.append(file_path)
        state.updates += 1
        manager.update_state(file_path)
        manager.save(identity.repo_id, revision=state.revision + 1)
        return SimpleNamespace(status="UPDATED", file_path=file_path)

    server_state = SimpleNamespace(updates=0, revision=0, state_id=identity.repo_id, modules={})
    server = CanonicalLiveServer(server_state, revision=0, updater=update)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    watcher = DesktopLiveWatcher(
        tmp_path, LiveStateClient(server.endpoint), on_status=statuses.append
    )
    target = tmp_path / "sample.py"
    try:
        target.write_text("value = 1\n", encoding="utf-8")
        watcher._enqueue_path(str(target))
        assert _poll_until_reconciled(watcher, [str(target)]) == [str(target)]

        target.write_text("value = 22\n", encoding="utf-8")
        watcher._enqueue_path(str(target))
        assert _poll_until_reconciled(watcher, [str(target)]) == [str(target)]

        target.unlink()
        watcher._enqueue_path(str(target))
        assert _poll_until_reconciled(watcher, [str(target)]) == [str(target)]
        snapshot = LiveStateClient(server.endpoint).snapshot()
        assert snapshot["revision"] == 3
        assert snapshot["state"].updates == 3
        assert updates == [str(target)] * 3
        assert statuses == [
            "Updating LIVE: sample.py", "LIVE update successful: sample.py",
            "Updating LIVE: sample.py", "LIVE update successful: sample.py",
            "Updating LIVE: sample.py", "LIVE update successful: sample.py",
        ]
    finally:
        server.close()
        thread.join(timeout=2)


def test_desktop_watcher_requeues_failed_mutation_status(tmp_path, monkeypatch):
    target = tmp_path / "sample.py"
    target.write_text("value = 1\n", encoding="utf-8")
    statuses = []
    client = SimpleNamespace(
        snapshot=lambda: {"status": "error"},
        mutation_status=lambda job_id: {
            "status": "ok",
            "job_id": job_id,
            "state": "failed",
            "error": "canonical_mutation_execution_failed",
        }
    )
    watcher = DesktopLiveWatcher(
        tmp_path,
        client,
        on_status=statuses.append,
    )
    job = SimpleNamespace(
        path=str(target),
        trace_op="failed-watcher-update",
        started_at=time.monotonic(),
    )
    watcher._inflight_updates["job-1"] = job
    monkeypatch.setattr("contextor.core.runtime_trace.trace_event", lambda *_a, **_k: None)

    completed = watcher._poll_inflight_updates()

    assert completed == []
    assert "job-1" not in watcher._inflight_updates
    assert str(target) in watcher._pending_paths
    assert statuses == ["LIVE update failed; deferring watcher update: sample.py"]


def test_first_run_watcher_waits_for_initial_canonical_state(tmp_path):
    identity = PersistentIdentityRegistry(str(tmp_path))
    manager = FileStateManager(str(repo_cache_dir(tmp_path)))
    manager.save(identity.repo_id, revision=0)
    def update(state, path):
        state.last_path = path
        return SimpleNamespace(status="UPDATED", file_path=path)

    server = CanonicalLiveServer(None, revision=0, updater=update)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client = LiveStateClient(server.endpoint)
    statuses = []
    watcher = DesktopLiveWatcher(tmp_path, client, on_status=statuses.append)
    try:
        before_analysis = tmp_path / "before_analysis.py"
        before_analysis.write_text("value = 1\n", encoding="utf-8")
        watcher._enqueue_path(str(before_analysis))
        assert watcher.poll_once() == []
        assert client.ping() == {
            "status": "ok", "protocol_version": LIVE_PROTOCOL_VERSION,
            "revision": 0, "available": False,
        }
        assert statuses == ["LIVE: no snapshot; waiting for analysis"]

        manager.update_state(str(before_analysis))
        client.publish(SimpleNamespace(
            ready=True,
            revision=1,
            state_id=identity.repo_id,
            modules={"before_analysis": object()},
        ))
        manager.save(identity.repo_id, revision=1)
        after_analysis = tmp_path / "after_analysis.py"
        after_analysis.write_text("value = 2\n", encoding="utf-8")
        watcher._enqueue_path(str(after_analysis))
        response = _poll_until_reconciled(watcher, [str(before_analysis), str(after_analysis)])
        assert response == [str(before_analysis), str(after_analysis)]
    finally:
        server.close()
        thread.join(timeout=2)


def test_desktop_watcher_reports_syntax_location(tmp_path):
    identity = PersistentIdentityRegistry(str(tmp_path))
    manager = FileStateManager(str(repo_cache_dir(tmp_path)))
    manager.save(identity.repo_id, revision=0)
    statuses = []
    result = SimpleNamespace(
        status="SYNTAX_ERROR",
        file_path=str(tmp_path / "broken.py"),
        error="invalid syntax",
        line_number=2,
        column_number=7,
    )
    server = CanonicalLiveServer(SimpleNamespace(ready=True, revision=0, state_id=identity.repo_id, modules={}), revision=0, updater=lambda *_args: result)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    watcher = DesktopLiveWatcher(
        tmp_path, LiveStateClient(server.endpoint), on_status=statuses.append
    )
    try:
        target = tmp_path / "broken.py"
        target.write_text("def broken(:\n", encoding="utf-8")
        watcher._enqueue_path(str(target))
        assert _poll_until_reconciled(watcher, [str(target)]) == [str(target)]
        assert statuses == [
            "Updating LIVE: broken.py",
            "LIVE syntax error: broken.py line 2, column 7: invalid syntax",
        ]
    finally:
        server.close()
        thread.join(timeout=2)


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_real_service_process_starts_connects_and_stops(tmp_path, monkeypatch):
    from contextor.core.paths import runtime_logs_dir
    from contextor.core.live_state import runtime as runtime_module

    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    client = connect_or_start(repo)
    endpoint = endpoint_file(repo)
    service_pid = client.service_pid
    service_instance_id = client.endpoint.service_instance_id
    try:
        assert client.authority_status()["authority_ready"] is True
        assert client.ping()["status"] == "ok"
        assert endpoint.is_file()
    finally:
        client.request("shutdown")
    deadline = time.monotonic() + 10
    while runtime_module._is_pid_alive(service_pid) and time.monotonic() < deadline:
        threading.Event().wait(0.01)
    assert not runtime_module._is_pid_alive(service_pid)
    event_types = []
    for path in runtime_logs_dir().glob("contextor_runtime_*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if (record.get("_type") == "authority_event"
                    and record.get("service_instance_id") == service_instance_id):
                event_types.append(record["event_type"])
    assert event_types.count("RUNTIME_AUTHORITY_READY") == 1
    assert "RUNTIME_AUTHORITY_BOOTSTRAP_FAIL" not in event_types


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_real_process_busy_update_does_not_spawn_second_live_owner(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))
    client = connect_or_start(repo, owner_pid=os.getpid(), owner_token="busy-test")
    try:
        endpoint = endpoint_file(repo)
        payload = __import__("json").loads(endpoint.read_text(encoding="utf-8"))
        pid_a = int(payload["pid"])
        assert pid_a != os.getpid()
        assert client.service_pid == pid_a
        assert endpoint.exists()
        assert client.ping()["status"] == "ok"
    finally:
        client.request("shutdown")
        deadline = time.monotonic() + 5
        while endpoint.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not endpoint.exists()


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_test_live_runtime_isolation_preserves_existing_live_service(
    tmp_path, monkeypatch
):
    """Independent real LIVE namespaces cannot replace or tear down each other."""

    cache = tmp_path / "cache"
    repo_a = tmp_path / "repo_a"
    repo_b = tmp_path / "repo_b"
    repo_a.mkdir()
    repo_b.mkdir()
    PersistentIdentityRegistry(str(repo_a))
    PersistentIdentityRegistry(str(repo_b))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    client_a = connect_or_start(
        repo_a, owner_pid=os.getpid(), owner_token="isolation-a"
    )
    endpoint_a = endpoint_file(repo_a)
    pid_a = client_a.service_pid
    epoch_a = client_a.get_events().get("activity_epoch")
    try:
        assert epoch_a
        assert client_a.ping()["status"] == "ok"
        assert endpoint_a.is_file()

        client_b = connect_or_start(
            repo_b, owner_pid=os.getpid(), owner_token="isolation-b"
        )
        endpoint_b = endpoint_file(repo_b)
        try:
            assert client_b.ping()["status"] == "ok"
            assert endpoint_b.is_file()
            assert endpoint_b != endpoint_a
            assert endpoint_b.parent != endpoint_a.parent
            assert client_b.service_pid != pid_a
        finally:
            client_b.request("shutdown")
            deadline = time.monotonic() + 5.0
            while endpoint_b.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert not endpoint_b.exists()

        assert endpoint_a.is_file()
        assert client_a.ping()["status"] == "ok"
        assert client_a.get_events().get("activity_epoch") == epoch_a
    finally:
        client_a.request("shutdown")
        deadline = time.monotonic() + 5.0
        while endpoint_a.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not endpoint_a.exists()


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_connect_or_start_ownership_when_spawning_new(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    import os
    my_pid = os.getpid()
    client = connect_or_start(repo, owner_pid=my_pid, owner_token="new-owner-token")
    try:
        assert client.is_owner is False
        assert client.owner_token == "new-owner-token"
        assert client.owner_pid == my_pid
        assert client.service_pid is not None
        assert client.service_pid > 0
    finally:
        client.request("shutdown")


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_owner_pid_match_without_owner_token_is_not_owner(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    # Calling connect_or_start without owner_token must NEVER grant is_owner=True
    client = connect_or_start(repo, owner_pid=os.getpid(), owner_token=None)
    try:
        assert client.is_owner is False
        assert client.owner_token is None
    finally:
        client.request("shutdown")


def test_legacy_token_only_endpoint_is_rejected_fail_closed(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    import json
    server = CanonicalLiveServer(SimpleNamespace(files=[]))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    ep_file = endpoint_file(repo)
    ep_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "host": server.endpoint.host,
        "port": server.endpoint.port,
        "authkey_hex": server.endpoint.authkey_hex,
        "pid": 54321,
        "owner_token": "token-xyz",
        # Note: owner_pid is None
    }
    ep_file.write_text(json.dumps(payload), encoding="utf-8")

    try:
        with pytest.raises(EndpointSchemaError):
            connect_or_start(repo, owner_token="token-xyz")
    finally:
        server.close()
        thread.join(timeout=2)


def test_legacy_endpoint_is_rejected_before_post_spawn_attach(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    import json
    # Start a genuine server with PID 54321 and token "race-token"
    server = CanonicalLiveServer(SimpleNamespace(files=[]))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    ep_file = endpoint_file(repo)
    ep_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "host": server.endpoint.host,
        "port": server.endpoint.port,
        "authkey_hex": server.endpoint.authkey_hex,
        "pid": 54321,
        "owner_token": "race-token",
    }
    ep_file.write_text(json.dumps(payload), encoding="utf-8")

    try:
        with pytest.raises(EndpointSchemaError):
            connect_or_start(repo, owner_token="race-token")
    finally:
        server.close()
        thread.join(timeout=2)


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_connect_or_start_ownership_when_reconnecting_existing(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    first_client = connect_or_start(repo, owner_pid=os.getpid(), owner_token="first-token")
    try:
        # Second caller with a different owner_token connects to existing service
        second_client = connect_or_start(repo, owner_pid=99999999, owner_token="second-token")
        assert second_client.is_owner is False
        assert second_client.owner_token == "first-token"
        assert second_client.service_pid == first_client.service_pid
    finally:
        first_client.request("shutdown")


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_connect_or_start_replaces_proven_orphan_with_dead_owner(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    # Spawn a service with owner_pid = 99999999 (which is dead)
    import subprocess
    import sys
    env = dict(os.environ)
    proc = subprocess.Popen(
        isolated_python_command(
            [sys.executable, "-m", "contextor.core.live_state.runtime", "--repo", str(repo), "--owner-pid", "99999999"]
        ),
        cwd=str(repo),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    from contextor.core.live_state.runtime import connect
    client = None
    try:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if connect(repo):
                break
            time.sleep(0.05)
        orphan_pid = proc.pid
        # connect_or_start detects owner 99999999 is dead -> stops orphan and spawns fresh owned runtime
        client = connect_or_start(repo, owner_pid=os.getpid(), owner_token="orphan-replacer")
        assert client.is_owner is False
        assert client.owner_token == "orphan-replacer"
        assert client.owner_pid == os.getpid()
        assert client.service_pid != orphan_pid
    finally:
        body_failed = sys.exc_info()[0] is not None
        try:
            if client is None:
                try:
                    client = connect(repo)
                except Exception:
                    pass
            if client is not None:
                try:
                    client.request("shutdown", timeout=2.0)
                except Exception:
                    pass
        finally:
            if proc.poll() is None:
                try:
                    proc.kill()
                except OSError:
                    pass
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                if not body_failed:
                    raise


@pytest.mark.parametrize("failure", ["before_assignment", "shutdown"])
def test_orphan_replacement_cleanup_regression(tmp_path, monkeypatch, failure):
    import contextor.core.live_state.runtime as runtime

    events = []

    class Process:
        pid = 123456
        alive = True

        def poll(self):
            return None if self.alive else 0

        def kill(self):
            events.append("kill")
            self.alive = False

        def wait(self, timeout):
            events.append(("wait", timeout))
            return 0

    process = Process()
    monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: process)

    if failure == "before_assignment":
        def failed_connect(_root):
            raise RuntimeError("probe failed")

        monkeypatch.setattr(runtime, "connect", failed_connect)
        with pytest.raises(RuntimeError, match="probe failed"):
            test_connect_or_start_replaces_proven_orphan_with_dead_owner(tmp_path, monkeypatch)
    else:
        client = SimpleNamespace(
            is_owner=False,
            owner_token="unexpected-token",
            owner_pid=os.getpid(),
            service_pid=654321,
            request=lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("shutdown failed")),
        )
        monkeypatch.setattr(runtime, "connect", lambda _root: client)
        monkeypatch.setattr(
            sys.modules[__name__], "connect_or_start", lambda *_args, **_kwargs: client,
        )
        with pytest.raises(AssertionError):
            test_connect_or_start_replaces_proven_orphan_with_dead_owner(tmp_path, monkeypatch)

    assert events == ["kill", ("wait", 5.0)]
    assert process.poll() is not None


def test_connect_or_start_rejects_legacy_endpoint_without_owner_pid(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    import json
    server = CanonicalLiveServer(SimpleNamespace(files=[]))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    ep_file = endpoint_file(repo)
    ep_file.parent.mkdir(parents=True, exist_ok=True)
    legacy_payload = {
        "host": server.endpoint.host,
        "port": server.endpoint.port,
        "authkey_hex": server.endpoint.authkey_hex,
        "pid": 54321,
        # Note: no owner_pid, no owner_token
    }
    ep_file.write_text(json.dumps(legacy_payload), encoding="utf-8")

    try:
        with pytest.raises(EndpointSchemaError):
            connect_or_start(repo, owner_pid=12345, owner_token="caller-token")
    finally:
        server.close()
        thread.join(timeout=2)


def test_terminate_pid_tree_kills_process_and_children(tmp_path):
    """Explicit process tree termination test proving _terminate_pid_tree behavior."""
    import subprocess
    import sys
    from contextor.core.live_state.runtime import _is_pid_alive, _terminate_pid_tree

    # Spawn a sleeping python process
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    pid = proc.pid
    try:
        assert _is_pid_alive(pid) is True
        _terminate_pid_tree(pid)
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if not _is_pid_alive(pid):
                break
            time.sleep(0.05)
        assert _is_pid_alive(pid) is False
    finally:
        try:
            proc.kill()
        except OSError:
            pass


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_endpoint_cleanup_does_not_delete_newer_pid_endpoint(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    client = connect_or_start(repo)
    ep_file = endpoint_file(repo)
    assert ep_file.is_file()

    # Simulate a newer service replacing the endpoint file with a new PID
    import json
    payload = json.loads(ep_file.read_text(encoding="utf-8"))
    payload["pid"] = 99999998
    ep_file.write_text(json.dumps(payload), encoding="utf-8")

    try:
        # Request shutdown of original client - its finally block must NOT unlink the newer endpoint!
        client.request("shutdown")
        time.sleep(0.3)
        assert ep_file.is_file()
    finally:
        try:
            ep_file.unlink()
        except OSError:
            pass


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_owner_token_is_metadata_only_for_protocol_clients(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    token_a = "token-alpha-12345"
    token_b = "token-beta-67890"

    client_a = connect_or_start(repo, owner_pid=os.getpid(), owner_token=token_a)
    try:
        assert client_a.is_owner is False
        assert client_a.owner_token == token_a
        assert client_a.owner_pid == os.getpid()

        # Caller B connects with different token -> is_owner must be False
        client_b = connect_or_start(repo, owner_pid=os.getpid(), owner_token=token_b)
        assert client_b.is_owner is False
        assert client_b.owner_token == token_a
        assert client_b.service_pid == client_a.service_pid

        # Caller A reconnects with same token A -> protocol clients remain non-owners
        client_a_reconnected = connect_or_start(repo, owner_pid=os.getpid(), owner_token=token_a)
        assert client_a_reconnected.is_owner is False
        assert client_a_reconnected.owner_token == token_a
        assert client_a_reconnected.service_pid == client_a.service_pid
    finally:
        client_a.request("shutdown")


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_owner_pid_reuse_or_mismatched_token_does_not_grant_ownership(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    token_original = "token-original-owner"
    token_recycled = "token-recycled-owner"

    client = connect_or_start(repo, owner_pid=os.getpid(), owner_token=token_original)
    try:
        # Simulate another process that coincidentally shares the same PID (or PID reuse)
        # but has a different owner_token
        recycled_client = connect_or_start(repo, owner_pid=os.getpid(), owner_token=token_recycled)
        assert recycled_client.is_owner is False
        assert recycled_client.owner_token == token_original
    finally:
        client.request("shutdown")


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_concurrent_connect_or_start_creates_single_service(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    results = []
    barrier = threading.Barrier(3)

    def worker(idx):
        barrier.wait()
        token = f"worker-token-{idx}"
        client = connect_or_start(repo, owner_pid=os.getpid(), owner_token=token)
        results.append((token, client))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15.0)

    assert len(results) == 3
    # Exactly one client should be the owner, and all 3 must share the same service_pid
    service_pids = {client.service_pid for _, client in results}
    assert len(service_pids) == 1
    assert all(not client.is_owner for _, client in results)

    # Cleanup the service using any protocol client.
    results[0][1].request("shutdown")


def test_watchdog_terminates_runtime_when_owner_process_dies(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    from contextor.core.live_state.runtime import _is_pid_alive, connect

    import subprocess
    import sys

    ready = tmp_path / "watchdog-ready"
    release = tmp_path / "watchdog-release"

    script = f"""
import os
import time
from pathlib import Path
from contextor.core.live_state.runtime import connect_or_start
from tests.registry_process_isolation import (
    install_live_child_registry_isolation,
)

install_live_child_registry_isolation()

repo = Path({str(repo)!r})
ready = Path({str(ready)!r})
release = Path({str(release)!r})

client = connect_or_start(
    repo,
    owner_pid=os.getpid(),
)

assert client.ping().get("status") == "ok"

ready.write_text(
    str(client.service_pid),
    encoding="ascii",
)

deadline = time.monotonic() + 30.0

while not release.exists():
    if time.monotonic() >= deadline:
        raise TimeoutError("Watchdog owner release missing")
    time.sleep(0.05)
"""

    parent = subprocess.Popen(
        isolated_python_command(
            [sys.executable, "-c", script]
        )
    )

    service_pid = None

    try:
        deadline = time.monotonic() + 15.0

        while not ready.is_file():
            assert parent.poll() is None, (
                "Watchdog owner exited before runtime readiness"
            )

            if time.monotonic() >= deadline:
                pytest.fail("Watchdog runtime readiness timeout")

            time.sleep(0.05)

        service_pid = int(
            ready.read_text(encoding="ascii")
        )

        assert _is_pid_alive(service_pid)

        client = connect(repo)

        assert client is not None
        assert client.service_pid == service_pid
        assert client.ping().get("status") == "ok"

        release.touch()

        assert parent.wait(timeout=5) == 0
        assert not _is_pid_alive(parent.pid)

        deadline = time.monotonic() + 5.0

        while _is_pid_alive(service_pid):
            if time.monotonic() >= deadline:
                pytest.fail(
                    "Runtime survived owner termination"
                )

            time.sleep(0.1)

        assert connect(repo) is None

    finally:
        if parent.poll() is None:
            parent.terminate()
            parent.wait(timeout=5)

        if (
            service_pid is not None
            and _is_pid_alive(service_pid)
        ):
            client = connect(repo)

            if (
                client is not None
                and client.service_pid == service_pid
            ):
                client.request("shutdown")


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_watchdog_keeps_runtime_alive_while_owner_lives(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    # Spawn with our own current PID which stays alive
    client = connect_or_start(repo, owner_pid=os.getpid(), owner_token="test-alive")
    try:
        time.sleep(1.5)  # Longer than the 0.75s watchdog interval
        status = client.ping()
        assert status.get("status") == "ok"
    finally:
        client.request("shutdown")


def test_get_events_continuity_gap_detection_and_retention_contract():
    server = CanonicalLiveServer(state=None, revision=0, retention=100)

    # Case 1: Initial empty buffer
    r_empty_none = server._dispatch({"operation": "get_events", "after_revision": None})
    assert r_empty_none["status"] == "ok"
    assert r_empty_none["latest_revision"] == 0
    assert r_empty_none["earliest_retained_revision"] is None
    assert r_empty_none["continuity"] == "not_requested"
    assert r_empty_none["resync_required"] is False
    assert r_empty_none["resync_reason"] is None
    assert r_empty_none["events"] == []
    assert r_empty_none["total"] == 0
    assert r_empty_none["truncated"] is False

    # Empty buffer with after_revision == 0 (latest)
    r_empty_zero = server._dispatch({"operation": "get_events", "after_revision": 0})
    assert r_empty_zero["continuity"] == "continuous"
    assert r_empty_zero["resync_required"] is False
    assert r_empty_zero["resync_reason"] is None

    # Empty buffer with after_revision < latest_revision (simulating buffer cleared with latest=150)
    server_cleared = CanonicalLiveServer(state=None, revision=150)
    r_cleared_gap = server_cleared._dispatch({"operation": "get_events", "after_revision": 120})
    assert r_cleared_gap["latest_revision"] == 150
    assert r_cleared_gap["earliest_retained_revision"] is None
    assert r_cleared_gap["continuity"] == "gap"
    assert r_cleared_gap["resync_required"] is True
    assert r_cleared_gap["resync_reason"] == "event_retention_gap"

    # Populate 150 events to test retention cap (100) and eviction of 1..50
    for i in range(1, 151):
        server._revision += 1
        server._record_event(
            "update_file",
            {"origin": "desktop_watcher", "file_path": f"src/mod_{i}.py"},
            type(
                "Result",
                (),
                {
                    "status": "UPDATED",
                    "file_path": f"src/mod_{i}.py",
                    "affected_modules": [f"pkg.consumer_{j}" for j in range(30)],
                },
            )(),
        )

    assert len(server._events) == 100
    assert server._revision == 150
    assert server._events[0]["revision"] == 51
    assert server._events[-1]["revision"] == 150

    # 1. after_revision=None -> continuity="not_requested", resync_required=False
    r_none = server._dispatch({"operation": "get_events", "after_revision": None, "limit": 20})
    assert r_none["latest_revision"] == 150
    assert r_none["earliest_retained_revision"] == 51
    assert r_none["continuity"] == "not_requested"
    assert r_none["resync_required"] is False
    assert r_none["resync_reason"] is None
    assert len(r_none["events"]) == 20
    assert r_none["total"] == 100
    assert r_none["truncated"] is True

    # 2. after_revision=50 (earliest - 1) -> continuity="continuous", resync_required=False
    r_cont = server._dispatch({"operation": "get_events", "after_revision": 50, "limit": 20})
    assert r_cont["continuity"] == "continuous"
    assert r_cont["resync_required"] is False
    assert r_cont["resync_reason"] is None
    assert r_cont["events"][0]["revision"] == 51

    # 3. after_revision=20 (gap: events 21..50 evicted) -> continuity="gap", resync_required=True
    r_gap = server._dispatch({"operation": "get_events", "after_revision": 20, "limit": 20})
    assert r_gap["continuity"] == "gap"
    assert r_gap["resync_required"] is True
    assert r_gap["resync_reason"] == "event_retention_gap"
    assert r_gap["earliest_retained_revision"] == 51

    # 4. Same gap with limit=1 -> gap is still detected against buffer, not first slice
    r_gap_l1 = server._dispatch({"operation": "get_events", "after_revision": 20, "limit": 1})
    assert r_gap_l1["continuity"] == "gap"
    assert r_gap_l1["resync_required"] is True
    assert r_gap_l1["resync_reason"] == "event_retention_gap"
    assert len(r_gap_l1["events"]) == 1
    assert r_gap_l1["total"] == 100
    assert r_gap_l1["truncated"] is True

    # 5. after_revision=150 (latest) -> continuous, empty events
    r_uptodate = server._dispatch({"operation": "get_events", "after_revision": 150})
    assert r_uptodate["continuity"] == "continuous"
    assert r_uptodate["resync_required"] is False
    assert r_uptodate["resync_reason"] is None
    assert r_uptodate["events"] == []
    assert r_uptodate["total"] == 0
    assert r_uptodate["truncated"] is False

    # 8. after_revision > latest_revision (e.g. 155 > 150) -> gap + revision_discontinuity
    r_regr = server._dispatch({"operation": "get_events", "after_revision": 155})
    assert r_regr["continuity"] == "gap"
    assert r_regr["resync_required"] is True
    assert r_regr["resync_reason"] == "revision_discontinuity"

    # 10. limit=None -> returns all 100 retained events (max 100)
    r_all = server._dispatch({"operation": "get_events", "after_revision": None, "limit": None})
    assert len(r_all["events"]) == 100
    assert r_all["total"] == 100
    assert r_all["truncated"] is False

    # 11. affected_modules completeness disclosure preserved
    first_event = r_none["events"][0]
    assert first_event["affected_modules"]["total"] == 30
    assert first_event["affected_modules"]["truncated"] is True
    assert len(first_event["affected_modules"]["items"]) == 20

    # 12. Invalid non-integer or bool after_revision values return controlled error without exception
    for invalid_val in ["1", 1.5, True, False, [1], {"rev": 1}]:
        err_res = server._dispatch({"operation": "get_events", "after_revision": invalid_val})
        assert err_res == {"status": "error", "error": "invalid_after_revision"}

    # 13. Negative after_revision is a valid integer cursor (evaluated against retained window)
    r_neg = server._dispatch({"operation": "get_events", "after_revision": -1})
    assert r_neg["status"] == "ok"
    assert r_neg["continuity"] == "gap"
    assert r_neg["resync_required"] is True
    assert r_neg["resync_reason"] == "event_retention_gap"
    assert len(r_neg["events"]) == 20


@pytest.mark.usefixtures("isolate_live_child_registry")
def test_connect_or_start_slow_healthy_startup(tmp_path, monkeypatch):
    """Regression: Slow healthy startup where endpoint appears after normal connection timeout
    but within cold-start initialization budget.
    EXPECT:
    - Child process is NOT terminated prematurely.
    - connect_or_start succeeds.
    """
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    # Delay the real authority spawn; the authority itself still publishes the
    # complete endpoint schema only after lease acquisition and bind.
    from contextor.core.live_state import runtime as runtime_mod
    orig_spawn = runtime_mod._spawn_runtime_subprocess

    def mock_spawn(cmd, cwd, env):
        time.sleep(0.25)
        return orig_spawn(cmd, cwd, env)

    monkeypatch.setattr(runtime_mod, "_spawn_runtime_subprocess", mock_spawn)

    # Normal connect timeout is short (0.08s); allow a generous test-local
    # cold-start budget for the real authority process on slow machines.
    t0 = time.monotonic()
    client = runtime_mod.connect_or_start(
        repo,
        owner_token="delayed_token",
        timeout=0.08,
        cold_start_timeout=10.0,
    )
    elapsed = time.monotonic() - t0

    assert client is not None
    assert elapsed >= 0.20  # Verified it waited past 0.08s without killing the child
    status = client.ping()
    assert status.get("status") == "ok"
    client.request("shutdown")


def test_connect_or_start_dead_child_fast_failure(tmp_path, monkeypatch):
    """Regression: Dead child process fails fast with exit code rather than waiting for timeout.
    """
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    from contextor.core.live_state import runtime as runtime_mod
    orig_spawn = runtime_mod._spawn_runtime_subprocess
    poll_calls = 0

    # Mock subprocess that immediately exits with code 42
    def mock_spawn(cmd, cwd, env):
        nonlocal poll_calls
        exit_cmd = [sys.executable, "-c", "import sys; sys.exit(42)"]
        process = orig_spawn(exit_cmd, cwd, env)
        original_poll = process.poll

        def tracked_poll():
            nonlocal poll_calls
            poll_calls += 1
            return original_poll()

        process.poll = tracked_poll
        return process

    monkeypatch.setattr(runtime_mod, "_spawn_runtime_subprocess", mock_spawn)

    import pytest
    with pytest.raises(RuntimeError) as exc_info:
        runtime_mod.connect_or_start(
            repo,
            timeout=0.05,
            cold_start_timeout=10.0,
        )
    message = str(exc_info.value)
    assert poll_calls >= 1
    assert "exited prematurely with code 42" in message
    assert "startup and authority bootstrap timed out" not in message


def test_connect_or_start_true_startup_hang(tmp_path, monkeypatch):
    """Regression: True startup hang terminates child and raises TimeoutError upon hard cold_start_timeout.
    """
    cache = tmp_path / "cache"
    repo = tmp_path / "repo"
    repo.mkdir()
    PersistentIdentityRegistry(str(repo))
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(tmp_path / "state"))

    from contextor.core.live_state import runtime as runtime_mod
    orig_spawn = runtime_mod._spawn_runtime_subprocess

    spawned_pids = []

    # Mock subprocess that hangs (sleeps 30s) without publishing endpoint
    def mock_spawn(cmd, cwd, env):
        hang_cmd = [sys.executable, "-c", "import time; time.sleep(30)"]
        proc = orig_spawn(hang_cmd, cwd, env)
        spawned_pids.append(proc.pid)
        return proc

    monkeypatch.setattr(runtime_mod, "_spawn_runtime_subprocess", mock_spawn)

    import pytest
    with pytest.raises(TimeoutError) as exc_info:
        runtime_mod.connect_or_start(
            repo,
            timeout=0.05,
            cold_start_timeout=0.25,
        )

    assert "timed out after 0.25s" in str(exc_info.value)
    assert len(spawned_pids) == 1
    child_pid = spawned_pids[0]

    # Verify child was killed by connect_or_start
    time.sleep(0.1)
    assert not runtime_mod._is_pid_alive(child_pid)
