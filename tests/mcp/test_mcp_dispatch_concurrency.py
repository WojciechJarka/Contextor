import asyncio
import contextvars
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastmcp import Client, FastMCP
from fastmcp.client.transports import FastMCPTransport

from contextor import mcp_server
from contextor.core import runtime_trace
from contextor.mcp import diagnostics

_CONCURRENCY_WATCHDOG_SECONDS = 30.0


@pytest.fixture
def isolated_instrumentation(monkeypatch):
    monkeypatch.setattr(
        mcp_server,
        "_emit_mcp_call_telemetry",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        runtime_trace,
        "trace_event",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        diagnostics,
        "inject_diagnostics_summary",
        lambda result, *_args, **_kwargs: result,
    )


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _instrumented_server(name, tool_name, function):
    server = FastMCP(name)
    server.tool(name=tool_name)(
        mcp_server._instrument_mcp_tool(function, tool_name)
    )
    return server


@pytest.mark.anyio
async def test_sync_tool_dispatch_does_not_block_event_loop(
    isolated_instrumentation,
    anyio_backend,
):
    def sync_probe() -> dict[str, int]:
        return {"thread_id": threading.get_ident()}

    server = _instrumented_server(
        "sync dispatch probe",
        "sync_thread_probe",
        sync_probe,
    )

    loop_thread_id = threading.get_ident()
    async with Client(FastMCPTransport(server)) as client:
        result = await client.call_tool("sync_thread_probe", {})
    tool_thread_id = result.structured_content["thread_id"]

    assert tool_thread_id != loop_thread_id


@pytest.mark.anyio
async def test_async_tool_dispatch_preserves_event_loop(
    isolated_instrumentation,
    anyio_backend,
):
    async def async_probe() -> dict[str, int]:
        return {"thread_id": threading.get_ident()}

    server = _instrumented_server(
        "async dispatch probe",
        "async_thread_probe",
        async_probe,
    )

    loop_thread_id = threading.get_ident()
    async with Client(FastMCPTransport(server)) as client:
        result = await client.call_tool("async_thread_probe", {})
    tool_thread_id = result.structured_content["thread_id"]

    assert tool_thread_id == loop_thread_id


@pytest.mark.anyio
async def test_sync_tool_dispatch_preserves_signature_and_result(
    isolated_instrumentation,
    anyio_backend,
):
    calls = []

    def typed_probe(required: int, optional: str = "default") -> dict:
        calls.append((required, optional))
        return {"required": required, "optional": optional}

    server = _instrumented_server(
        "signature dispatch probe",
        "typed_probe",
        typed_probe,
    )

    async with Client(FastMCPTransport(server)) as client:
        tools = await client.list_tools()
        tool = next(item for item in tools if item.name == "typed_probe")
        schema = tool.inputSchema

        assert schema["required"] == ["required"]
        assert schema["properties"]["required"]["type"] == "integer"
        assert schema["properties"]["optional"]["type"] == "string"
        assert schema["properties"]["optional"]["default"] == "default"

        result = await client.call_tool(
            "typed_probe",
            {"required": 17},
        )
        assert result.is_error is False
        assert result.structured_content == {
            "required": 17,
            "optional": "default",
        }
        assert calls == [(17, "default")]

        calls_before_invalid_requests = list(calls)
        missing_required = await client.call_tool_mcp("typed_probe", {})
        invalid_type = await client.call_tool_mcp(
            "typed_probe",
            {"required": "not-an-int"},
        )

        assert missing_required.isError is True
        assert invalid_type.isError is True
        assert calls == calls_before_invalid_requests


@pytest.mark.anyio
async def test_sync_tool_dispatch_preserves_exception(
    isolated_instrumentation,
    anyio_backend,
):
    message = "sync dispatch exception sentinel"

    def exception_probe() -> dict:
        raise ValueError(message)

    server = _instrumented_server(
        "exception dispatch probe",
        "exception_probe",
        exception_probe,
    )

    async with Client(FastMCPTransport(server)) as client:
        result = await client.call_tool_mcp("exception_probe", {})
    text_blocks = [
        item.text
        for item in result.content
        if hasattr(item, "text")
    ]

    assert result.isError is True
    assert any(message in text for text in text_blocks)


@pytest.mark.anyio
async def test_sync_tools_remain_serialized_after_cancellation(
    isolated_instrumentation,
    anyio_backend,
):
    loop = asyncio.get_running_loop()
    first_started = asyncio.Event()
    release_first = threading.Event()
    execution_order = []

    def first_probe():
        execution_order.append("first_started")
        loop.call_soon_threadsafe(first_started.set)
        if not release_first.wait(_CONCURRENCY_WATCHDOG_SECONDS):
            raise TimeoutError("First probe was not released")
        execution_order.append("first_finished")
        return "first"

    def second_probe():
        execution_order.append("second_started")
        return "second"

    first = mcp_server._instrument_mcp_tool(
        first_probe, "first_probe"
    )
    second = mcp_server._instrument_mcp_tool(
        second_probe, "second_probe"
    )

    first_task = asyncio.create_task(first())
    second_task = None

    try:
        await asyncio.wait_for(
            first_started.wait(),
            timeout=_CONCURRENCY_WATCHDOG_SECONDS,
        )

        first_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first_task

        second_task = asyncio.create_task(second())

        # Umożliwiamy coroutine drugiego wrappera
        # przekazanie pracy do executora.
        checkpoint = loop.create_future()
        loop.call_soon(checkpoint.set_result, None)
        await checkpoint

        assert not second_task.done()
        assert execution_order == ["first_started"]

    finally:
        release_first.set()
        if second_task is not None:
            await asyncio.wait_for(
                second_task,
                timeout=_CONCURRENCY_WATCHDOG_SECONDS,
            )
        if not first_task.done():
            first_task.cancel()
        await asyncio.gather(
            first_task,
            return_exceptions=True,
        )

    assert second_task.result() == "second"
    assert execution_order == [
        "first_started",
        "first_finished",
        "second_started",
    ]


@pytest.mark.anyio
async def test_sync_dispatch_allows_concurrent_async_request(
    isolated_instrumentation,
    anyio_backend,
):
    loop = asyncio.get_running_loop()
    sync_started = asyncio.Event()
    release_sync = threading.Event()

    def sync_probe() -> dict:
        loop.call_soon_threadsafe(sync_started.set)
        if not release_sync.wait(_CONCURRENCY_WATCHDOG_SECONDS):
            raise TimeoutError("Sync probe was not released")
        return {"completed": True}

    async def async_probe() -> dict:
        return {"responsive": True}

    server = _instrumented_server(
        "responsiveness probe",
        "sync_probe",
        sync_probe,
    )
    server.tool(name="async_probe")(
        mcp_server._instrument_mcp_tool(
            async_probe, "async_probe"
        )
    )

    async with Client(FastMCPTransport(server)) as client:
        sync_task = asyncio.create_task(
            client.call_tool("sync_probe", {})
        )
        try:
            await asyncio.wait_for(
                sync_started.wait(),
                timeout=_CONCURRENCY_WATCHDOG_SECONDS,
            )

            result = await asyncio.wait_for(
                client.call_tool("async_probe", {}),
                timeout=_CONCURRENCY_WATCHDOG_SECONDS,
            )

            assert result.structured_content == {
                "responsive": True
            }
            assert not sync_task.done()
        finally:
            release_sync.set()
            sync_result = await asyncio.wait_for(
                sync_task,
                timeout=_CONCURRENCY_WATCHDOG_SECONDS,
            )

    assert sync_result.structured_content == {
        "completed": True
    }


@pytest.mark.anyio
async def test_sync_dispatch_preserves_contextvars(
    isolated_instrumentation,
    anyio_backend,
):
    request_context = contextvars.ContextVar(
        "test_request_context",
        default=None,
    )

    def probe() -> dict:
        value = request_context.get()
        request_context.set("worker-local")
        return {"context": value}

    wrapped = mcp_server._instrument_mcp_tool(
        probe, "context_probe"
    )

    token = request_context.set("first")
    try:
        assert await wrapped() == {"context": "first"}
        assert request_context.get() == "first"

        second_token = request_context.set("second")
        try:
            assert await wrapped() == {"context": "second"}
            assert request_context.get() == "second"
        finally:
            request_context.reset(second_token)

        assert await wrapped() == {"context": "first"}
        assert request_context.get() == "first"
    finally:
        request_context.reset(token)

    assert await wrapped() == {"context": None}
    assert request_context.get() is None


@pytest.mark.anyio
async def test_async_tool_instrumentation_runs_off_event_loop(
    isolated_instrumentation,
    anyio_backend,
    monkeypatch,
):
    loop_thread = threading.get_ident()
    observed = {}
    trace_events = []
    context_values = []

    request_context = contextvars.ContextVar(
        "async_instrumentation_context",
        default=None,
    )

    def record_trace(*args, **kwargs):
        observed.setdefault("trace", []).append(
            threading.get_ident()
        )
        trace_events.append(args[1])
        context_values.append(request_context.get())

    def inject(result, *args, **kwargs):
        observed["diagnostics"] = threading.get_ident()
        context_values.append(request_context.get())
        return result

    def emit(*args, **kwargs):
        observed["telemetry"] = threading.get_ident()
        context_values.append(request_context.get())

    monkeypatch.setattr(
        runtime_trace, "trace_event", record_trace
    )
    monkeypatch.setattr(
        diagnostics, "inject_diagnostics_summary", inject
    )
    monkeypatch.setattr(
        mcp_server, "_emit_mcp_call_telemetry", emit
    )

    async def probe() -> dict:
        observed["implementation"] = threading.get_ident()
        assert request_context.get() == "request"
        return {"ok": True}

    server = _instrumented_server(
        "async instrumentation probe",
        "instrumentation_probe",
        probe,
    )

    token = request_context.set("request")
    try:
        async with Client(FastMCPTransport(server)) as client:
            result = await asyncio.wait_for(
                client.call_tool(
                    "instrumentation_probe", {}
                ),
                timeout=_CONCURRENCY_WATCHDOG_SECONDS,
            )
    finally:
        request_context.reset(token)

    assert result.structured_content == {"ok": True}
    assert observed["implementation"] == loop_thread
    assert observed["diagnostics"] != loop_thread
    assert observed["telemetry"] != loop_thread

    assert set(observed["trace"]) == {
        observed["diagnostics"],
        observed["telemetry"],
    }

    assert trace_events == [
        "CALL_START",
        "IMPLEMENTATION_END",
        "DIAGNOSTICS_END",
        "TELEMETRY_END",
        "CALL_END",
    ]

    assert context_values
    assert all(
        value == "request"
        for value in context_values
    )


@pytest.mark.anyio
async def test_async_instrumentation_uses_independent_worker(
    isolated_instrumentation,
    anyio_backend,
    monkeypatch,
):
    sync_threads = []
    instrumentation_threads = []

    def sync_probe() -> dict:
        sync_threads.append(threading.get_ident())
        return {"sync": True}

    async def async_probe() -> dict:
        return {"async": True}

    def inject(result, *args, **kwargs):
        instrumentation_threads.append(
            threading.get_ident()
        )
        return result

    monkeypatch.setattr(
        diagnostics,
        "inject_diagnostics_summary",
        inject,
    )

    sync_wrapper = mcp_server._instrument_mcp_tool(
        sync_probe, "sync_probe"
    )
    async_wrapper = mcp_server._instrument_mcp_tool(
        async_probe, "async_probe"
    )

    assert await sync_wrapper() == {"sync": True}
    assert await async_wrapper() == {"async": True}

    assert len(sync_threads) == 1
    assert len(instrumentation_threads) == 2

    assert instrumentation_threads[0] == sync_threads[0]
    assert instrumentation_threads[1] != sync_threads[0]
    assert instrumentation_threads[1] != threading.get_ident()


@pytest.mark.anyio
async def test_async_tool_failure_instrumentation_offload(
    isolated_instrumentation,
    anyio_backend,
    monkeypatch,
):
    loop_thread = threading.get_ident()
    traces = []
    telemetry_calls = []
    message = "async instrumentation failure"

    def record_trace(*args, **kwargs):
        traces.append((
            args[1],
            threading.get_ident(),
        ))

    def emit(
        tool_name,
        root_path,
        success,
        error=None,
        trace_op=None,
    ):
        telemetry_calls.append((
            tool_name,
            success,
            error,
            threading.get_ident(),
        ))

    monkeypatch.setattr(
        runtime_trace, "trace_event", record_trace
    )
    monkeypatch.setattr(
        mcp_server, "_emit_mcp_call_telemetry", emit
    )

    async def failing_probe() -> dict:
        assert threading.get_ident() == loop_thread
        raise ValueError(message)

    server = _instrumented_server(
        "async failure probe",
        "async_failure_probe",
        failing_probe,
    )

    async with Client(FastMCPTransport(server)) as client:
        result = await asyncio.wait_for(
            client.call_tool_mcp(
                "async_failure_probe", {}
            ),
            timeout=_CONCURRENCY_WATCHDOG_SECONDS,
        )

    assert result.isError is True
    assert any(
        message in item.text
        for item in result.content
        if hasattr(item, "text")
    )

    assert [event for event, _ in traces] == [
        "CALL_START",
        "CALL_FAIL",
    ]

    assert len(telemetry_calls) == 1

    tool_name, success, error, worker = telemetry_calls[0]

    assert tool_name == "async_failure_probe"
    assert success is False
    assert error == message
    assert worker != loop_thread
    assert all(
        thread_id == worker
        for _, thread_id in traces
    )


def test_server_executor_scope_restores_previous_bindings():
    previous_sync = mcp_server._sync_mcp_executor
    previous_instrumentation = (
        mcp_server._async_mcp_instrumentation_executor
    )

    with mcp_server._mcp_server_executor_scope():
        sync_executor = mcp_server._sync_mcp_executor
        instrumentation_executor = (
            mcp_server._async_mcp_instrumentation_executor
        )

        assert sync_executor is not previous_sync
        assert instrumentation_executor is not (
            previous_instrumentation
        )
        assert sync_executor is not instrumentation_executor

        for executor in (
            sync_executor,
            instrumentation_executor,
        ):
            assert executor.submit(
                lambda: "active"
            ).result(
                timeout=_CONCURRENCY_WATCHDOG_SECONDS
            ) == "active"

    assert mcp_server._sync_mcp_executor is previous_sync
    assert (
        mcp_server._async_mcp_instrumentation_executor
        is previous_instrumentation
    )

    for executor in (
        sync_executor,
        instrumentation_executor,
    ):
        with pytest.raises(RuntimeError):
            executor.submit(lambda: None)

    for executor in (
        previous_sync,
        previous_instrumentation,
    ):
        assert executor.submit(
            lambda: "available"
        ).result(
            timeout=_CONCURRENCY_WATCHDOG_SECONDS
        ) == "available"


def test_server_executor_scope_restores_bindings_on_error():
    previous_sync = mcp_server._sync_mcp_executor
    previous_instrumentation = (
        mcp_server._async_mcp_instrumentation_executor
    )

    with pytest.raises(
        ValueError,
        match="server run sentinel",
    ):
        with mcp_server._mcp_server_executor_scope():
            sync_executor = mcp_server._sync_mcp_executor
            instrumentation_executor = (
                mcp_server._async_mcp_instrumentation_executor
            )
            raise ValueError("server run sentinel")

    assert mcp_server._sync_mcp_executor is previous_sync
    assert (
        mcp_server._async_mcp_instrumentation_executor
        is previous_instrumentation
    )

    for executor in (
        sync_executor,
        instrumentation_executor,
    ):
        with pytest.raises(RuntimeError):
            executor.submit(lambda: None)


def test_server_executor_scope_supports_sequential_runs():
    previous_sync = mcp_server._sync_mcp_executor
    previous_instrumentation = (
        mcp_server._async_mcp_instrumentation_executor
    )

    with mcp_server._mcp_server_executor_scope():
        first_sync = mcp_server._sync_mcp_executor
        first_instrumentation = (
            mcp_server._async_mcp_instrumentation_executor
        )

    with mcp_server._mcp_server_executor_scope():
        second_sync = mcp_server._sync_mcp_executor
        second_instrumentation = (
            mcp_server._async_mcp_instrumentation_executor
        )

        assert second_sync is not first_sync
        assert second_instrumentation is not (
            first_instrumentation
        )

        for executor in (
            second_sync,
            second_instrumentation,
        ):
            assert executor.submit(
                lambda: "active"
            ).result(
                timeout=_CONCURRENCY_WATCHDOG_SECONDS
            ) == "active"

    assert mcp_server._sync_mcp_executor is previous_sync
    assert (
        mcp_server._async_mcp_instrumentation_executor
        is previous_instrumentation
    )


def test_server_executor_scope_closes_admission_before_drain(
    monkeypatch,
):
    calls = []

    class RecordingExecutor:
        def shutdown(
            self,
            wait=True,
            *,
            cancel_futures=False,
        ):
            calls.append((
                self,
                wait,
                cancel_futures,
            ))

    sync_executor = RecordingExecutor()
    instrumentation_executor = RecordingExecutor()

    executors = iter((
        sync_executor,
        instrumentation_executor,
    ))

    monkeypatch.setattr(
        mcp_server,
        "_create_mcp_executor",
        lambda: next(executors),
    )

    with mcp_server._mcp_server_executor_scope():
        assert mcp_server._sync_mcp_executor is sync_executor
        assert (
            mcp_server._async_mcp_instrumentation_executor
            is instrumentation_executor
        )

    assert calls == [
        (sync_executor, False, True),
        (instrumentation_executor, False, True),
        (sync_executor, True, False),
        (instrumentation_executor, True, False),
    ]


def test_server_executor_scope_attempts_both_drains_on_error(
    monkeypatch,
):
    previous_sync = mcp_server._sync_mcp_executor
    previous_instrumentation = (
        mcp_server._async_mcp_instrumentation_executor
    )

    calls = []

    class RecordingExecutor:
        def shutdown(
            self,
            wait=True,
            *,
            cancel_futures=False,
        ):
            calls.append((
                self,
                wait,
                cancel_futures,
            ))
            if self is sync_executor and wait:
                raise RuntimeError("drain sentinel")

    sync_executor = RecordingExecutor()
    instrumentation_executor = RecordingExecutor()

    executors = iter((
        sync_executor,
        instrumentation_executor,
    ))

    monkeypatch.setattr(
        mcp_server,
        "_create_mcp_executor",
        lambda: next(executors),
    )

    with pytest.raises(
        RuntimeError,
        match="drain sentinel",
    ):
        with mcp_server._mcp_server_executor_scope():
            pass

    assert calls == [
        (sync_executor, False, True),
        (instrumentation_executor, False, True),
        (sync_executor, True, False),
        (instrumentation_executor, True, False),
    ]

    assert mcp_server._sync_mcp_executor is previous_sync
    assert (
        mcp_server._async_mcp_instrumentation_executor
        is previous_instrumentation
    )


def test_server_executor_scope_drains_running_work_and_cancels_pending(
    monkeypatch,
):
    previous_sync = mcp_server._sync_mcp_executor
    previous_instrumentation = (
        mcp_server._async_mcp_instrumentation_executor
    )

    release_workers = threading.Event()
    scope_entered = threading.Event()
    exit_requested = threading.Event()
    scope_exited = threading.Event()

    executors = []
    running_started = []
    running_finished = []
    admission_closed = []
    running_futures = []
    pending_futures = []
    pending_executed = []
    scope_errors = []

    class ObservableExecutor(ThreadPoolExecutor):
        def __init__(self):
            super().__init__(max_workers=1)
            self.admission_closed = threading.Event()

        def shutdown(
            self,
            wait=True,
            *,
            cancel_futures=False,
        ):
            super().shutdown(
                wait=wait,
                cancel_futures=cancel_futures,
            )
            if not wait:
                self.admission_closed.set()

    def create_executor():
        executor = ObservableExecutor()
        executors.append(executor)
        running_started.append(threading.Event())
        running_finished.append(threading.Event())
        admission_closed.append(
            executor.admission_closed
        )
        return executor

    monkeypatch.setattr(
        mcp_server,
        "_create_mcp_executor",
        create_executor,
    )

    def running_probe(index):
        running_started[index].set()

        if not release_workers.wait(
            _CONCURRENCY_WATCHDOG_SECONDS
        ):
            raise TimeoutError(
                "Running worker was not released"
            )

        running_finished[index].set()
        return index

    def pending_probe(index):
        pending_executed.append(index)
        return index

    def run_scope():
        try:
            with mcp_server._mcp_server_executor_scope():
                for index, executor in enumerate(executors):
                    running_futures.append(
                        executor.submit(
                            running_probe, index
                        )
                    )

                for started in running_started:
                    assert started.wait(
                        _CONCURRENCY_WATCHDOG_SECONDS
                    )

                for index, executor in enumerate(executors):
                    pending_futures.append(
                        executor.submit(
                            pending_probe, index
                        )
                    )

                scope_entered.set()

                assert exit_requested.wait(
                    _CONCURRENCY_WATCHDOG_SECONDS
                )

        except BaseException as exc:
            scope_errors.append(exc)
        finally:
            scope_exited.set()

    scope_thread = threading.Thread(
        target=run_scope,
        daemon=True,
    )
    scope_thread.start()

    try:
        assert scope_entered.wait(
            _CONCURRENCY_WATCHDOG_SECONDS
        )

        assert len(executors) == 2

        assert all(
            future.running()
            for future in running_futures
        )

        assert all(
            not future.done()
            for future in pending_futures
        )

        exit_requested.set()

        for closed in admission_closed:
            assert closed.wait(
                _CONCURRENCY_WATCHDOG_SECONDS
            )

        for executor in executors:
            with pytest.raises(RuntimeError):
                executor.submit(lambda: None)

        assert all(
            future.cancelled()
            for future in pending_futures
        )

        assert all(
            not finished.is_set()
            for finished in running_finished
        )

        assert not scope_exited.is_set()

        assert mcp_server._sync_mcp_executor is executors[0]
        assert (
            mcp_server._async_mcp_instrumentation_executor
            is executors[1]
        )

    finally:
        exit_requested.set()
        release_workers.set()

        scope_thread.join(
            timeout=_CONCURRENCY_WATCHDOG_SECONDS
        )

    assert not scope_thread.is_alive()
    assert scope_exited.is_set()
    assert not scope_errors

    assert all(
        finished.is_set()
        for finished in running_finished
    )

    assert [
        future.result(
            timeout=_CONCURRENCY_WATCHDOG_SECONDS
        )
        for future in running_futures
    ] == list(range(len(executors)))

    assert all(
        future.cancelled()
        for future in pending_futures
    )

    assert pending_executed == []

    assert mcp_server._sync_mcp_executor is previous_sync
    assert (
        mcp_server._async_mcp_instrumentation_executor
        is previous_instrumentation
    )
