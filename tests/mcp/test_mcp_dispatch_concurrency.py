import asyncio
import contextvars
import threading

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
