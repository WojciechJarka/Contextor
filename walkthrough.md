# A11-I3-R1 — SERIALIZATION, CANCELLATION, EVENT LOOP

## SERIALIZATION_EVIDENCE

Nowy `test_sync_tools_remain_serialized_after_cancellation` używa produkcyjnego `_instrument_mcp_tool` i istniejącego `_sync_mcp_executor`; izoluje wyłącznie telemetry/trace/diagnostykę przez istniejący fixture. Po anulowaniu pierwszej coroutine utrzymuje pierwszy wątek przy `release_first`, tworzy drugi dispatch, sprawdza że drugi worker jeszcze nie rozpoczął pracy, a po zwolnieniu potwierdza kolejność `first_started`, `first_finished`, `second_started`. Nie mockuje executora ani dispatchu.

## CANCELLATION_EVIDENCE

Test anuluje `first_task` i oczekuje `asyncio.CancelledError`, pozostawiając blokujący wątek pierwszego narzędzia do kontrolowanego zwolnienia. Drugi wrapper jest uruchamiany przed zwolnieniem pierwszego; asercja `not second_task.done()` i końcowa kolejność zapisów sprawdzają serializację po anulowaniu coroutine.

## EVENT_LOOP_RESPONSIVENESS

`test_sync_dispatch_allows_concurrent_async_request` używa rzeczywistego `Client(FastMCPTransport(server))`. Po rozpoczęciu synchronicznego narzędzia blokowanego na evencie wywołuje asynchroniczne narzędzie i weryfikuje odpowiedź `{"responsive": True}` oraz niedokończenie requestu synchronicznego. Po zwolnieniu sprawdza jego wynik.

## CONTEXTVAR_ISOLATION

`test_sync_dispatch_preserves_contextvars` ustawia `ContextVar` na `first`, następnie `second`, a synchroniczny probe zmienia wartość widzianą w swojej kopii na `worker-local`. Asercje w coroutine potwierdzają zachowanie wartości rodzica po każdym dispatchu, reset do `first` i wartość domyślną po resetowaniu.

## TEST_TIMEOUT_SAFETY

Stała wyłącznie testowa `_CONCURRENCY_WATCHDOG_SECONDS = 30.0` ogranicza oba `threading.Event.wait()` oraz oczekiwania `asyncio.wait_for` w nowych testach. Pytest uruchomiono dodatkowo pod timeoutem procesu 60 s (`Process.WaitForExit(60000)`), czyli dwukrotnością wewnętrznego watchdogu. Nie dodano pakietu, konfiguracji ani trwałego helpera.

## TEST_RESULTS

Uruchomiono wyłącznie `.venv\Scripts\python.exe -m pytest tests/mcp/test_mcp_dispatch_concurrency.py` na CPython 3.15.2, pytest 9.1.1. Wynik: **7 passed, 2 warnings in 5.41s**. Dwa ostrzeżenia to istniejące deprecations Authlib (`authlib.jose` i integracja `httpx`). Zewnętrzny timeout procesu nie został osiągnięty. `git diff --check`: **PASS**.

## UNKNOWN

Brak nierozstrzygniętych kwestii dotyczących uruchomionych testów. Testy dotyczą izolowanego FastMCP in-memory; nie uruchamiano backendu Contextora.

## FILES_CHANGED

- `tests/mcp/test_mcp_dispatch_concurrency.py`

`git status --short` po zmianie wykazał wyłącznie powyższy plik testowy i `walkthrough.md`; innych plików nie zmieniono. `walkthrough.md` jest raportem i nie jest liczony jako plik źródłowy zmiany.

## EXACT_DIFFS

Pełny diff bieżącego pliku testowego bez wierszy kontekstowych:

```diff
diff --git a/tests/mcp/test_mcp_dispatch_concurrency.py b/tests/mcp/test_mcp_dispatch_concurrency.py
index e846ce2..4cbc69e 100644
--- a/tests/mcp/test_mcp_dispatch_concurrency.py
+++ b/tests/mcp/test_mcp_dispatch_concurrency.py
@@ -0,0 +1,2 @@
+import asyncio
+import contextvars
@@ -10,0 +13,2 @@ from contextor.mcp import diagnostics
+_CONCURRENCY_WATCHDOG_SECONDS = 30.0
+
@@ -163,0 +168,175 @@ async def test_sync_tool_dispatch_preserves_exception(
+
+
+@pytest.mark.anyio
+async def test_sync_tools_remain_serialized_after_cancellation(
+    isolated_instrumentation,
+    anyio_backend,
+):
+    loop = asyncio.get_running_loop()
+    first_started = asyncio.Event()
+    release_first = threading.Event()
+    execution_order = []
+
+    def first_probe():
+        execution_order.append("first_started")
+        loop.call_soon_threadsafe(first_started.set)
+        if not release_first.wait(_CONCURRENCY_WATCHDOG_SECONDS):
+            raise TimeoutError("First probe was not released")
+        execution_order.append("first_finished")
+        return "first"
+
+    def second_probe():
+        execution_order.append("second_started")
+        return "second"
+
+    first = mcp_server._instrument_mcp_tool(
+        first_probe, "first_probe"
+    )
+    second = mcp_server._instrument_mcp_tool(
+        second_probe, "second_probe"
+    )
+
+    first_task = asyncio.create_task(first())
+    second_task = None
+
+    try:
+        await asyncio.wait_for(
+            first_started.wait(),
+            timeout=_CONCURRENCY_WATCHDOG_SECONDS,
+        )
+
+        first_task.cancel()
+        with pytest.raises(asyncio.CancelledError):
+            await first_task
+
+        second_task = asyncio.create_task(second())
+
+        # Umożliwiamy coroutine drugiego wrappera
+        # przekazanie pracy do executora.
+        checkpoint = loop.create_future()
+        loop.call_soon(checkpoint.set_result, None)
+        await checkpoint
+
+        assert not second_task.done()
+        assert execution_order == ["first_started"]
+
+    finally:
+        release_first.set()
+        if second_task is not None:
+            await asyncio.wait_for(
+                second_task,
+                timeout=_CONCURRENCY_WATCHDOG_SECONDS,
+            )
+        if not first_task.done():
+            first_task.cancel()
+        await asyncio.gather(
+            first_task,
+            return_exceptions=True,
+        )
+
+    assert second_task.result() == "second"
+    assert execution_order == [
+        "first_started",
+        "first_finished",
+        "second_started",
+    ]
+
+
+@pytest.mark.anyio
+async def test_sync_dispatch_allows_concurrent_async_request(
+    isolated_instrumentation,
+    anyio_backend,
+):
+    loop = asyncio.get_running_loop()
+    sync_started = asyncio.Event()
+    release_sync = threading.Event()
+
+    def sync_probe() -> dict:
+        loop.call_soon_threadsafe(sync_started.set)
+        if not release_sync.wait(_CONCURRENCY_WATCHDOG_SECONDS):
+            raise TimeoutError("Sync probe was not released")
+        return {"completed": True}
+
+    async def async_probe() -> dict:
+        return {"responsive": True}
+
+    server = _instrumented_server(
+        "responsiveness probe",
+        "sync_probe",
+        sync_probe,
+    )
+    server.tool(name="async_probe")(
+        mcp_server._instrument_mcp_tool(
+            async_probe, "async_probe"
+        )
+    )
+
+    async with Client(FastMCPTransport(server)) as client:
+        sync_task = asyncio.create_task(
+            client.call_tool("sync_probe", {})
+        )
+        try:
+            await asyncio.wait_for(
+                sync_started.wait(),
+                timeout=_CONCURRENCY_WATCHDOG_SECONDS,
+            )
+
+            result = await asyncio.wait_for(
+                client.call_tool("async_probe", {}),
+                timeout=_CONCURRENCY_WATCHDOG_SECONDS,
+            )
+
+            assert result.structured_content == {
+                "responsive": True
+            }
+            assert not sync_task.done()
+        finally:
+            release_sync.set()
+            sync_result = await asyncio.wait_for(
+                sync_task,
+                timeout=_CONCURRENCY_WATCHDOG_SECONDS,
+            )
+
+    assert sync_result.structured_content == {
+        "completed": True
+    }
+
+
+@pytest.mark.anyio
+async def test_sync_dispatch_preserves_contextvars(
+    isolated_instrumentation,
+    anyio_backend,
+):
+    request_context = contextvars.ContextVar(
+        "test_request_context",
+        default=None,
+    )
+
+    def probe() -> dict:
+        value = request_context.get()
+        request_context.set("worker-local")
+        return {"context": value}
+
+    wrapped = mcp_server._instrument_mcp_tool(
+        probe, "context_probe"
+    )
+
+    token = request_context.set("first")
+    try:
+        assert await wrapped() == {"context": "first"}
+        assert request_context.get() == "first"
+
+        second_token = request_context.set("second")
+        try:
+            assert await wrapped() == {"context": "second"}
+            assert request_context.get() == "second"
+        finally:
+            request_context.reset(second_token)
+
+        assert await wrapped() == {"context": "first"}
+        assert request_context.get() == "first"
+    finally:
+        request_context.reset(token)
+
+    assert await wrapped() == {"context": None}
+    assert request_context.get() is None
```

STATUS_WORKTREE:

```text
 M tests/mcp/test_mcp_dispatch_concurrency.py
 M walkthrough.md
```

