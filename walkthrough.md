# MCP-15-I4C2-I2E — LIVE READINESS BARRIER

## READINESS_CONTRACT

- CODE_PATH_PROVED: `CanonicalLiveServer._dispatch` odczytuje `authority_ready_reader` przed obsługą operacji z wyjątkiem wewnętrznego `_recovery_lifecycle_wake`; gdy wynik nie jest literalnym `True`, dopuszcza tylko `authority_status`, a pozostałym zwraca `{"status":"error","error":"authority_not_ready"}`. Domyślne `None` zachowuje działanie serwerów in-memory.
- CODE_PATH_PROVED: `run_service` przekazuje reader oparty na istniejącym `service_ready_committed`, stanie wątku i `_stop`. Nie zmieniono kolejności publikacji endpointu, bind, parity, event handoff ani commit READY.
- CODE_PATH_PROVED: `_verified_existing_client` wymaga `authority_ready is True` po weryfikacji tożsamości; brak gotowości zwraca `None` z powodem `AUTHORITY_NOT_READY`.

## LIVENESS_PRESERVED

- CODE_PATH_PROVED: `_status_matches_endpoint` i `AuthorityLivenessVerifier` pozostały bez zmian. `authority_status` zwraca pola tożsamości także przed READY. Test z rzeczywistym lease i `authority_ready=False` został dodany, ale jego wykonanie zatrzymał wcześniejszy błąd DPAPI.
- CONTRACT_PROVED: cztery warianty `False`, brak pola, `1`, `"true"` odrzuciły attach; mock gotowego autorytetu używa `True`. Testy liveness nie były zmieniane.

## DETERMINISTIC_REGRESSION

- Dodano test oparty na rzeczywistym `run_service`, `RuntimeLeaseManager.bind_endpoint`, `threading.Event` i bezpośrednim `LiveStateClient`. Sprawdza odmowę sześciu operacji przed READY, zachowanie lease i fingerprint oraz działanie po READY i cleanup.
- TEST_RESULT: test zatrzymał się przed `bind_endpoint`: `BackendSecretError('CryptProtectData failed with WinError 2')`. `bound.wait(timeout=10)` zwróciło `False`. Wymaganego dowodu runtime READY nie uzyskano. Nie zmieniano DPAPI.

## REAL_RUNTIME_VERIFICATION

- Wzmocniony test wymaga `authority_ready is True`, zakończenia konkretnego `service_pid`, oraz eventów READY i braku BOOTSTRAP_FAIL dla `service_instance_id`.
- TEST_RESULT: `connect_or_start` zgłosił `RuntimeError: Canonical LIVE service process exited prematurely with code 1`; nie uzyskano klienta. Dokładna przyczyna tego osobnego procesu nie została uchwycona w tym przebiegu. Nie utożsamiam jej z błędem DPAPI z testu wątkowego bez tracebacku dziecka.

## TEST_RESULTS

- `pytest -q tests/test_live_authority_bootstrap.py::test_runtime_rejects_requests_until_authority_ready tests/test_live_authority_bootstrap.py::test_verified_existing_rejects_unready_authority tests/test_live_authority_bootstrap.py::test_verified_existing_read_only_rejects_missing_binding_without_generation_write tests/test_live_state_ipc.py::test_real_service_process_starts_connects_and_stops` → **2 failed, 5 passed**. Pierwszy failure: DPAPI WinError 2 przed bind. Drugi: rzeczywisty proces LIVE exit code 1 przed attach.
- Powtórzenie tylko kontraktów dostępnych bez startu usługi oraz istniejącego statusu in-memory: **6 passed**.
- `git diff --check` dla czterech zmienionych plików: exit 0. Nie uruchomiono pełnych dwóch modułów testowych, ponieważ wymagany wstępny subset nie przeszedł.

## UNKNOWN

- Czy test bariery przechodzi po usunięciu środowiskowej odmowy DPAPI.
- Czy proces potomny LIVE kończy się z tej samej przyczyny co test wątkowy.
- Czy wszystkie testy `test_live_authority_bootstrap.py` i `test_live_state_ipc.py` przechodzą.

## FILES_CHANGED

- `contextor/core/live_state/ipc.py`
- `contextor/core/live_state/runtime.py`
- `tests/test_live_authority_bootstrap.py`
- `tests/test_live_state_ipc.py`
- `walkthrough.md` — tylko raport; nie jest liczony jako diff produkcyjny/testowy.

## EXACT_DIFFS

Poniższy pełny diff Git obejmuje aktualny working tree tych czterech plików. W plikach testowych zawiera także niezacommitowane zmiany istniejące przed I2E; zakres I2E opisują powyższe sekcje.

```diff
diff --git a/contextor/core/live_state/ipc.py b/contextor/core/live_state/ipc.py
index 2185db1..7d2e0fa 100644
--- a/contextor/core/live_state/ipc.py
+++ b/contextor/core/live_state/ipc.py
@@ -814,6 +814,7 @@ class CanonicalLiveServer:
         mutation_guard: Callable[[Mapping[str, Any], threading.Event], Any] | None = None,
         recovery_verification_guard: Callable[[], Any] | None = None,
         repository_identity_reader: Callable[[], Any] | None = None,
+        authority_ready_reader: Callable[[], bool] | None = None,
     ):
         if revision is not None and (
             isinstance(revision, bool)
@@ -867,6 +868,7 @@ class CanonicalLiveServer:
         self._mutation_guard = mutation_guard
         self._recovery_verification_guard = recovery_verification_guard
         self._repository_identity_reader = repository_identity_reader
+        self._authority_ready_reader = authority_ready_reader
         self._recovery_verification_context = None
         self._pending_recovery_certificate: dict[str, Any] | None = None
         self._recovery_certificate_deadline: float | None = None
@@ -2333,6 +2335,10 @@ class CanonicalLiveServer:
                 "seq": committed_seq,
             }
 
+    def _authority_is_ready(self) -> bool:
+        reader = self._authority_ready_reader
+        return reader is None or reader() is True
+
     def _dispatch(self, request: Any) -> dict[str, Any]:
         if not isinstance(request, dict) or not isinstance(request.get("operation"), str):
             return {"status": "error", "error": "invalid_request"}
@@ -2348,6 +2354,10 @@ class CanonicalLiveServer:
             self._expire_recovery_certificate()
             return {"status": "ok"}
 
+        authority_ready = self._authority_is_ready()
+        if not authority_ready and operation != "authority_status":
+            return {"status": "error", "error": "authority_not_ready"}
+
         # Desktop authority callbacks cross the RuntimeLease/observability
         # boundary and may synchronously emit back into record_authority_event.
         # Dispatch them outside the server state lock.
@@ -2711,6 +2721,7 @@ class CanonicalLiveServer:
                     return {"status": "error", "error": "authority_identity_unavailable"}
                 return {
                     "status": "ok",
+                    "authority_ready": authority_ready,
                     "protocol_version": LIVE_PROTOCOL_VERSION,
                     "revision": self._revision,
                     "repo_id": self._authority_identity.get("repo_id"),
diff --git a/contextor/core/live_state/runtime.py b/contextor/core/live_state/runtime.py
index be41bbf..4bf4982 100644
--- a/contextor/core/live_state/runtime.py
+++ b/contextor/core/live_state/runtime.py
@@ -651,6 +651,9 @@ def _verified_existing_client(
     if not _status_matches_endpoint(status, endpoint):
         reject("AUTHORITY_STATUS_MISMATCH", endpoint, pid_alive=True)
         return None
+    if status.get("authority_ready") is not True:
+        reject("AUTHORITY_NOT_READY", endpoint, pid_alive=True)
+        return None
     try:
         lease = manager.read_live_lease()
         record = manager.read_generation()
@@ -1466,6 +1469,15 @@ def run_service(
     authority_emitter = None
     ownership_resolved = False
 
+    def _authority_is_ready() -> bool:
+        with service_state_lock:
+            return (
+                service_ready_committed
+                and not service_terminated.is_set()
+                and server is not None
+                and not server._stop.is_set()
+            )
+
     def _raise_if_service_terminated(stage: str) -> None:
         with service_state_lock:
             failure = service_failure[0] if service_failure else None
@@ -1699,6 +1711,7 @@ def run_service(
             recovery_verification_guard=_repository_recovery_verification_guard(root),
             repository_identity_reader=lambda: read_repository_identity(root),
             authority_identity=authority_identity,
+            authority_ready_reader=_authority_is_ready,
             desktop_claim=desktop_claim,
             desktop_claim_reader=lambda: manager.read_desktop_claim(lease),
             desktop_claim_acquirer=lambda desktop_id, desktop_pid, desktop_start: manager.claim_desktop(
diff --git a/tests/test_live_authority_bootstrap.py b/tests/test_live_authority_bootstrap.py
index 887bffc..1bd7964 100644
--- a/tests/test_live_authority_bootstrap.py
+++ b/tests/test_live_authority_bootstrap.py
@@ -13,6 +13,7 @@ from contextor.core.live_state import (
     CanonicalLiveServer,
     EndpointSchemaError,
     LiveEndpoint,
+    LiveStateClient,
     SecondDesktopActive,
     connect,
     connect_or_start,
@@ -35,6 +36,9 @@ from contextor.core.repository_identity import read_repository_identity
 from contextor.core.reporting_engine.persistent_registry import PersistentIdentityRegistry
 
 
+pytestmark = pytest.mark.usefixtures("isolate_live_child_registry")
+
+
 def test_connect_preserves_default_reconciliation_and_forwards_strict_opt_out(
     tmp_path: Path, monkeypatch: pytest.MonkeyPatch
 ):
@@ -84,7 +88,7 @@ def test_verified_existing_read_only_rejects_missing_binding_without_generation_
         def __init__(self, endpoint, **kwargs):
             self.endpoint = endpoint
         def authority_status(self):
-            return {"status": "ok"}
+            return {"status": "ok", "authority_ready": True}
         def ping(self):
             return {"status": "ok", "revision": 4}
     monkeypatch.setattr(runtime_module, "_read_endpoint", lambda *a, **k: endpoint)
@@ -121,6 +125,50 @@ def test_verified_existing_read_only_rejects_missing_binding_without_generation_
     assert not generation_file.exists()
 
 
+@pytest.mark.parametrize("readiness", [False, None, 1, "true"])
+def test_verified_existing_rejects_unready_authority(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, readiness
+) -> None:
+    endpoint = SimpleNamespace(
+        service_instance_id="service", lease_generation=3, pid=123,
+        process_start_identity="start", owner_pid=None, owner_token=None,
+        fingerprint=lambda: "fingerprint",
+    )
+    lease = SimpleNamespace(
+        service_instance_id="service", lease_generation=3, service_pid=123,
+        process_start_identity="start", endpoint_fingerprint="fingerprint",
+    )
+    record = SimpleNamespace(
+        status="active", endpoint_fingerprint="fingerprint",
+        last_service_instance_id="service", last_lease_generation=3,
+    )
+    class Manager:
+        def read_live_lease(self):
+            return lease
+        def read_generation(self):
+            return record
+    class Client:
+        def __init__(self, endpoint, **kwargs):
+            pass
+        def authority_status(self):
+            status = {"status": "ok"}
+            if readiness is not None:
+                status["authority_ready"] = readiness
+            return status
+    events = []
+    monkeypatch.setattr(runtime_module, "_read_endpoint", lambda *a, **k: endpoint)
+    monkeypatch.setattr(runtime_module, "_endpoint_matches_domain", lambda *a: True)
+    monkeypatch.setattr(runtime_module, "_process_identity", lambda _: ("image", "start", True))
+    monkeypatch.setattr(runtime_module, "_status_matches_endpoint", lambda *a: True)
+    monkeypatch.setattr(runtime_module, "_safe_trace_event", lambda *a, **k: events.append((a, k)))
+    monkeypatch.setattr(runtime_module, "LiveStateClient", Client)
+    assert runtime_module._verified_existing_client(
+        tmp_path, object(), object(), Manager(),
+        reconcile_missing_endpoint_binding=False,
+    ) is None
+    assert any(fields.get("reason_code") == "AUTHORITY_NOT_READY" for _, fields in events)
+
+
 def _repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str = "repo") -> Path:
     repo = tmp_path / name
     repo.mkdir()
@@ -152,6 +200,93 @@ def _authority_event_types(logs_root: Path) -> list[str]:
     return records
 
 
+def test_runtime_rejects_requests_until_authority_ready(
+    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+) -> None:
+    repo = _repo(tmp_path, monkeypatch)
+    bound = threading.Event()
+    release = threading.Event()
+    original_bind = RuntimeLeaseManager.bind_endpoint
+    errors: list[BaseException] = []
+
+    def blocked_bind(self, lease, fingerprint):
+        result = original_bind(self, lease, fingerprint)
+        bound.set()
+        if not release.wait(timeout=10):
+            raise TimeoutError("test did not release endpoint bind")
+        return result
+
+    monkeypatch.setattr(RuntimeLeaseManager, "bind_endpoint", blocked_bind)
+    before_events = _authority_event_types(runtime_logs_dir())
+
+    def run() -> None:
+        try:
+            runtime_module.run_service(repo)
+        except BaseException as exc:
+            errors.append(exc)
+
+    thread = threading.Thread(target=run, daemon=True)
+    thread.start()
+    client = None
+    try:
+        assert bound.wait(timeout=10), repr(errors)
+        endpoint = runtime_module._read_endpoint(repo, strict=True)
+        assert endpoint is not None
+        fingerprint = endpoint.fingerprint()
+        client = LiveStateClient(endpoint)
+        status = client.authority_status()
+        assert status["status"] == "ok"
+        assert status["authority_ready"] is False
+        assert connect(repo) is None
+        for operation, payload in (
+            ("ping", {}), ("snapshot", {}),
+            ("canonical_query", {}), ("submit_update_file", {}),
+            ("claim_desktop", {}), ("shutdown", {}),
+        ):
+            assert client.request(operation, **payload) == {
+                "status": "error", "error": "authority_not_ready",
+            }
+        identity = read_repository_identity(repo)
+        assert identity is not None
+        domain = RuntimeDomain.from_identity(identity, mode="production")
+        manager = RuntimeLeaseManager(domain)
+        lease = manager.read_live_lease()
+        assert lease is not None
+        assert manager.read_generation().status == "active"
+        assert AuthorityLivenessVerifier(domain).verify(lease).status is LivenessStatus.LIVE
+        assert runtime_module._read_endpoint(repo, strict=True).fingerprint() == fingerprint
+
+        release.set()
+        deadline = time.monotonic() + 10
+        attached = None
+        while time.monotonic() < deadline:
+            attached = connect(repo)
+            if attached is not None:
+                break
+            threading.Event().wait(0.01)
+        assert attached is not None
+        assert attached.authority_status()["authority_ready"] is True
+        assert attached.ping()["status"] == "ok"
+        assert attached.request("snapshot")["status"] == "ok"
+        assert attached.request("shutdown")["status"] == "ok"
+        thread.join(timeout=10)
+        assert not thread.is_alive()
+        assert errors == []
+        new_events = _authority_event_types(runtime_logs_dir())[len(before_events):]
+        assert new_events.count("RUNTIME_AUTHORITY_READY") == 1
+        assert "RUNTIME_AUTHORITY_BOOTSTRAP_FAIL" not in new_events
+        assert manager.read_live_lease() is None
+        assert not endpoint_file(repo).exists()
+    finally:
+        release.set()
+        if client is not None:
+            try:
+                client.request("shutdown", timeout=1)
+            except Exception:
+                pass
+        thread.join(timeout=10)
+
+
 def test_bootstrap_publishes_exact_lease_endpoint_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
     repo = _repo(tmp_path, monkeypatch)
     client = connect_or_start(
diff --git a/tests/test_live_state_ipc.py b/tests/test_live_state_ipc.py
index 3bb59e0..c6aa7bb 100644
--- a/tests/test_live_state_ipc.py
+++ b/tests/test_live_state_ipc.py
@@ -28,6 +28,7 @@ from contextor.core.analysis.state_manager import (
 )
 from contextor.core.paths import repo_cache_dir
 from contextor.core.domain.validation import ValidationError
+from tests.registry_process_isolation import isolated_python_command
 
 
 def _poll_until_reconciled(watcher, expected, timeout=10.0):
@@ -2397,7 +2398,11 @@ def test_desktop_watcher_reports_syntax_location(tmp_path):
         thread.join(timeout=2)
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_real_service_process_starts_connects_and_stops(tmp_path, monkeypatch):
+    from contextor.core.paths import runtime_logs_dir
+    from contextor.core.live_state import runtime as runtime_module
+
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
     repo.mkdir()
@@ -2407,13 +2412,30 @@ def test_real_service_process_starts_connects_and_stops(tmp_path, monkeypatch):
 
     client = connect_or_start(repo)
     endpoint = endpoint_file(repo)
+    service_pid = client.service_pid
+    service_instance_id = client.endpoint.service_instance_id
     try:
+        assert client.authority_status()["authority_ready"] is True
         assert client.ping()["status"] == "ok"
         assert endpoint.is_file()
     finally:
         client.request("shutdown")
+    deadline = time.monotonic() + 10
+    while runtime_module._is_pid_alive(service_pid) and time.monotonic() < deadline:
+        threading.Event().wait(0.01)
+    assert not runtime_module._is_pid_alive(service_pid)
+    event_types = []
+    for path in runtime_logs_dir().glob("contextor_runtime_*.jsonl"):
+        for line in path.read_text(encoding="utf-8").splitlines():
+            record = json.loads(line)
+            if (record.get("_type") == "authority_event"
+                    and record.get("service_instance_id") == service_instance_id):
+                event_types.append(record["event_type"])
+    assert event_types.count("RUNTIME_AUTHORITY_READY") == 1
+    assert "RUNTIME_AUTHORITY_BOOTSTRAP_FAIL" not in event_types
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_real_process_busy_update_does_not_spawn_second_live_owner(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -2438,6 +2460,7 @@ def test_real_process_busy_update_does_not_spawn_second_live_owner(tmp_path, mon
         assert not endpoint.exists()
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_test_live_runtime_isolation_preserves_existing_live_service(
     tmp_path, monkeypatch
 ):
@@ -2492,6 +2515,7 @@ def test_test_live_runtime_isolation_preserves_existing_live_service(
         assert not endpoint_a.exists()
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_connect_or_start_ownership_when_spawning_new(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -2513,6 +2537,7 @@ def test_connect_or_start_ownership_when_spawning_new(tmp_path, monkeypatch):
         client.request("shutdown")
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_owner_pid_match_without_owner_token_is_not_owner(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -2596,6 +2621,7 @@ def test_legacy_endpoint_is_rejected_before_post_spawn_attach(tmp_path, monkeypa
         thread.join(timeout=2)
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_connect_or_start_ownership_when_reconnecting_existing(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -2615,6 +2641,7 @@ def test_connect_or_start_ownership_when_reconnecting_existing(tmp_path, monkeyp
         first_client.request("shutdown")
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_connect_or_start_replaces_proven_orphan_with_dead_owner(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -2628,7 +2655,9 @@ def test_connect_or_start_replaces_proven_orphan_with_dead_owner(tmp_path, monke
     import sys
     env = dict(os.environ)
     proc = subprocess.Popen(
-        [sys.executable, "-m", "contextor.core.live_state.runtime", "--repo", str(repo), "--owner-pid", "99999999"],
+        isolated_python_command(
+            [sys.executable, "-m", "contextor.core.live_state.runtime", "--repo", str(repo), "--owner-pid", "99999999"]
+        ),
         cwd=str(repo),
         env=env,
         stdin=subprocess.DEVNULL,
@@ -2788,6 +2817,7 @@ def test_terminate_pid_tree_kills_process_and_children(tmp_path):
             pass
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_endpoint_cleanup_does_not_delete_newer_pid_endpoint(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -2818,6 +2848,7 @@ def test_endpoint_cleanup_does_not_delete_newer_pid_endpoint(tmp_path, monkeypat
             pass
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_owner_token_is_metadata_only_for_protocol_clients(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -2850,6 +2881,7 @@ def test_owner_token_is_metadata_only_for_protocol_clients(tmp_path, monkeypatch
         client_a.request("shutdown")
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_owner_pid_reuse_or_mismatched_token_does_not_grant_ownership(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -2872,6 +2904,7 @@ def test_owner_pid_reuse_or_mismatched_token_does_not_grant_ownership(tmp_path,
         client.request("shutdown")
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_concurrent_connect_or_start_creates_single_service(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -2915,33 +2948,116 @@ def test_watchdog_terminates_runtime_when_owner_process_dies(tmp_path, monkeypat
 
     from contextor.core.live_state.runtime import _is_pid_alive, connect
 
-    # Spawn a short-lived parent process that starts the live runtime with its own PID
-    script = (
-        "import sys, os, time, subprocess; "
-        f"repo = {repr(str(repo))}; "
-        f"cache = {repr(str(cache))}; "
-        "os.environ['CONTEXTOR_CACHE_DIR'] = cache; "
-        "cmd = [sys.executable, '-m', 'contextor.core.live_state.runtime', '--repo', repo, '--owner-pid', str(os.getpid())]; "
-        "proc = subprocess.Popen(cmd, cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
-        "time.sleep(1.0); "
-        "sys.exit(0)"
-    )
-    parent = subprocess.Popen([sys.executable, "-c", script])
-    parent.wait(timeout=5)
-    assert not _is_pid_alive(parent.pid)
-
-    # Watchdog inside runtime.py should detect owner parent is dead and terminate itself within bounded time
-    deadline = time.monotonic() + 5.0
-    terminated = False
-    while time.monotonic() < deadline:
-        if connect(repo) is None:
-            terminated = True
-            break
-        time.sleep(0.1)
+    import subprocess
+    import sys
+
+    ready = tmp_path / "watchdog-ready"
+    release = tmp_path / "watchdog-release"
+
+    script = f"""
+import os
+import time
+from pathlib import Path
+from contextor.core.live_state.runtime import connect_or_start
+from tests.registry_process_isolation import (
+    install_live_child_registry_isolation,
+)
+
+install_live_child_registry_isolation()
+
+repo = Path({str(repo)!r})
+ready = Path({str(ready)!r})
+release = Path({str(release)!r})
+
+client = connect_or_start(
+    repo,
+    owner_pid=os.getpid(),
+)
+
+assert client.ping().get("status") == "ok"
+
+ready.write_text(
+    str(client.service_pid),
+    encoding="ascii",
+)
+
+deadline = time.monotonic() + 30.0
+
+while not release.exists():
+    if time.monotonic() >= deadline:
+        raise TimeoutError("Watchdog owner release missing")
+    time.sleep(0.05)
+"""
+
+    parent = subprocess.Popen(
+        isolated_python_command(
+            [sys.executable, "-c", script]
+        )
+    )
+
+    service_pid = None
+
+    try:
+        deadline = time.monotonic() + 15.0
+
+        while not ready.is_file():
+            assert parent.poll() is None, (
+                "Watchdog owner exited before runtime readiness"
+            )
+
+            if time.monotonic() >= deadline:
+                pytest.fail("Watchdog runtime readiness timeout")
+
+            time.sleep(0.05)
+
+        service_pid = int(
+            ready.read_text(encoding="ascii")
+        )
+
+        assert _is_pid_alive(service_pid)
+
+        client = connect(repo)
+
+        assert client is not None
+        assert client.service_pid == service_pid
+        assert client.ping().get("status") == "ok"
+
+        release.touch()
+
+        assert parent.wait(timeout=5) == 0
+        assert not _is_pid_alive(parent.pid)
+
+        deadline = time.monotonic() + 5.0
+
+        while _is_pid_alive(service_pid):
+            if time.monotonic() >= deadline:
+                pytest.fail(
+                    "Runtime survived owner termination"
+                )
+
+            time.sleep(0.1)
+
+        assert connect(repo) is None
+
+    finally:
+        if parent.poll() is None:
+            parent.terminate()
+            parent.wait(timeout=5)
+
+        if (
+            service_pid is not None
+            and _is_pid_alive(service_pid)
+        ):
+            client = connect(repo)
 
-    assert terminated is True
+            if (
+                client is not None
+                and client.service_pid == service_pid
+            ):
+                client.request("shutdown")
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_watchdog_keeps_runtime_alive_while_owner_lives(tmp_path, monkeypatch):
     cache = tmp_path / "cache"
     repo = tmp_path / "repo"
@@ -3087,6 +3203,7 @@ def test_get_events_continuity_gap_detection_and_retention_contract():
     assert len(r_neg["events"]) == 20
 
 
+@pytest.mark.usefixtures("isolate_live_child_registry")
 def test_connect_or_start_slow_healthy_startup(tmp_path, monkeypatch):
     """Regression: Slow healthy startup where endpoint appears after normal connection timeout
     but within cold-start initialization budget.
```
