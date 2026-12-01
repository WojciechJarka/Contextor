import threading

import pytest
from fastmcp import Client, FastMCP
from fastmcp.client.transports import FastMCPTransport

from contextor import mcp_server
from contextor.core import runtime_trace
from contextor.mcp import diagnostics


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
