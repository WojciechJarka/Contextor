# MCP-15-I7 — ORPHANED TEST RUNTIME CLEANUP

## CAUSE

- CODE_PATH_PROVED: poprzedni test używał `connect_or_start` podczas startu własnego `run_service`. Gdy klient nie mógł jeszcze dołączyć, ścieżka mogła uruchomić drugi proces LIVE. Nowy test używa `connect` oraz zamienia `_spawn_runtime_subprocess` na fail-fast, więc nie dopuszcza drugiego właściciela.

## CLEANUP_CONTRACT

- Test ma dwa warianty: normalny oraz syntetyczny wyjątek po dołączeniu. `running_protocol` zawsze wysyła `shutdown`, czeka na własny wątek, a gdy potrzeba zamyka przechwycony serwer. Sprawdza brak endpointu, brak aktywnego lease i `generation.status=released`.
- DIRECT_EVIDENCE: `git diff --check -- tests/test_live_authority_bootstrap.py` zakończył się kodem 0; Git wypisał tylko ostrzeżenie LF/CRLF.

## VALIDATION_PENDING_USER_CONSOLE

- Testu nie uruchomiono w Codexie zgodnie z poleceniem i znaną blokadą DPAPI. Oba warianty wymagają walidacji w zwykłym CMD.
- UNKNOWN: wynik runtime obu wariantów po zmianie.

## FILES_CHANGED

- `tests/test_live_authority_bootstrap.py`
- `walkthrough.md` — sam raport, poza diffem pliku testowego.

## EXACT_DIFFS

```diff
diff --git a/tests/test_live_authority_bootstrap.py b/tests/test_live_authority_bootstrap.py
index 1bd7964..bfecb04 100644
--- a/tests/test_live_authority_bootstrap.py
+++ b/tests/test_live_authority_bootstrap.py
@@ -493,9 +493,14 @@ def test_concurrent_cold_start_has_one_real_live_authority(
     assert not endpoint_file(repo).exists()
 
 
+@pytest.mark.parametrize("abort_after_attach", [False, True])
 def test_protocol_attach_ignores_broken_desktop_claim_storage_and_desktop_admission_fails(
-    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
+    tmp_path: Path,
+    monkeypatch: pytest.MonkeyPatch,
+    abort_after_attach: bool,
 ):
+    from contextlib import contextmanager
+
     repo = _repo(tmp_path, monkeypatch)
 
     def broken_claim_reader(_manager, *_args, **_kwargs):
@@ -506,7 +511,31 @@ def test_protocol_attach_ignores_broken_desktop_claim_storage_and_desktop_admiss
         "read_desktop_claim",
         broken_claim_reader,
     )
+
+    def unexpected_spawn(*args, **kwargs):
+        pytest.fail("Test must not spawn a second LIVE owner")
+
+    monkeypatch.setattr(
+        runtime_module,
+        "_spawn_runtime_subprocess",
+        unexpected_spawn,
+    )
+
     service_errors: list[BaseException] = []
+    servers: list[CanonicalLiveServer] = []
+
+    original_server = runtime_module.CanonicalLiveServer
+
+    def capture_server(*args, **kwargs):
+        server = original_server(*args, **kwargs)
+        servers.append(server)
+        return server
+
+    monkeypatch.setattr(
+        runtime_module,
+        "CanonicalLiveServer",
+        capture_server,
+    )
 
     def run() -> None:
         try:
@@ -518,37 +547,104 @@ def test_protocol_attach_ignores_broken_desktop_claim_storage_and_desktop_admiss
         except BaseException as exc:
             service_errors.append(exc)
 
-    service_thread = threading.Thread(target=run, daemon=True)
-    service_thread.start()
-    protocol = None
-    try:
-        deadline = time.monotonic() + 10.0
-        while time.monotonic() < deadline:
-            try:
-                protocol = connect_or_start(repo, client_kind="protocol", timeout=0.5)
-                break
-            except (OSError, EOFError, ConnectionError, TimeoutError, RuntimeError):
-                time.sleep(0.05)
-        assert protocol is not None
-        deadline = time.monotonic() + 5.0
-        while time.monotonic() < deadline:
-            if "RUNTIME_AUTHORITY_READY" in _authority_event_types(runtime_logs_dir()):
-                break
-            time.sleep(0.05)
-        assert "RUNTIME_AUTHORITY_READY" in _authority_event_types(runtime_logs_dir())
-        assert protocol.authority_status()["status"] == "ok"
-        with pytest.raises(RuntimeError, match="desktop claim storage unavailable"):
-            connect_or_start(repo, client_kind="desktop", desktop_instance_id="desktop-b")
-        assert protocol.endpoint.service_instance_id == protocol.authority_status()["service_instance_id"]
-        assert protocol.endpoint.lease_generation == protocol.authority_status()["lease_generation"]
-    finally:
+    @contextmanager
+    def running_protocol():
+        service_thread = threading.Thread(
+            target=run,
+            daemon=True,
+        )
+        protocol = None
+        service_thread.start()
+
         try:
-            protocol.request("shutdown", timeout=1.0)
-        except Exception:
-            pass
-        service_thread.join(timeout=5)
-        assert not service_thread.is_alive()
-        assert service_errors == []
+            deadline = time.monotonic() + 10.0
+
+            while time.monotonic() < deadline:
+                if not service_thread.is_alive():
+                    break
+
+                protocol = connect(repo)
+
+                if protocol is not None:
+                    break
+
+                time.sleep(0.05)
+
+            assert protocol is not None, repr(service_errors)
+            assert protocol.service_pid == os.getpid()
+            assert len(servers) == 1
+            assert protocol.authority_status()["authority_ready"] is True
+
+            yield protocol
+
+        finally:
+            try:
+                if protocol is not None:
+                    assert protocol.request(
+                        "shutdown",
+                        timeout=1.0,
+                    )["status"] == "ok"
+
+            finally:
+                service_thread.join(timeout=5.0)
+
+                if service_thread.is_alive() and servers:
+                    servers[0].close()
+                    service_thread.join(timeout=5.0)
+
+                assert not service_thread.is_alive()
+                assert not endpoint_file(repo).exists()
+
+    class SyntheticTestFailure(AssertionError):
+        pass
+
+    if abort_after_attach:
+        with pytest.raises(SyntheticTestFailure):
+            with running_protocol():
+                raise SyntheticTestFailure(
+                    "Intentional failure after LIVE attach"
+                )
+
+    else:
+        with running_protocol() as protocol:
+            assert protocol.authority_status()["status"] == "ok"
+
+            with pytest.raises(
+                RuntimeError,
+                match="desktop claim storage unavailable",
+            ):
+                connect_or_start(
+                    repo,
+                    client_kind="desktop",
+                    desktop_instance_id="desktop-b",
+                )
+
+            status = protocol.authority_status()
+
+            assert (
+                protocol.endpoint.service_instance_id
+                == status["service_instance_id"]
+            )
+
+            assert (
+                protocol.endpoint.lease_generation
+                == status["lease_generation"]
+            )
+
+    assert service_errors == []
+
+    identity = read_repository_identity(repo)
+    assert identity is not None
+
+    domain = RuntimeDomain.from_identity(
+        identity,
+        mode="production",
+    )
+
+    manager = RuntimeLeaseManager(domain)
+
+    assert manager.read_live_lease() is None
+    assert manager.read_generation().status == "released"
 
 
 def test_different_repositories_may_have_independent_authorities(
```
