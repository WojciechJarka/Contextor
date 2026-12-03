r"""
Contextor MCP Server
====================

Model Context Protocol server for Contextor architectural analysis tools.

IMPORTANT:
-----------
MCP stdio transport is extremely sensitive.
stdout MUST contain only JSON-RPC messages.

Do NOT use:
- print() to stdout
- startup banners
- debug logs on stdout
- third-party libraries that write startup messages to stdout

Use stderr for diagnostics only.


EMERGENCY RECOVERY PROCEDURE
============================

If Antigravity shows:

    context deadline exceeded

or MCP server does not expose tools:

1. Close Antigravity IDE completely.

2. Verify installed FastMCP version:

    python -m pip show fastmcp fastmcp-slim mcp


3. If FastMCP installation is corrupted or mixed:

    python -m pip uninstall fastmcp fastmcp-slim -y


4. Remove remaining package folders manually if they exist:

    <python>\Lib\site-packages\fastmcp
    <python>\Lib\site-packages\fastmcp-*.dist-info


5. Clean reinstall compatible version:

    python -m pip install fastmcp==2.12.4


6. Verify import:

    python -c "from fastmcp import FastMCP; print('FAST MCP OK')"


7. Verify MCP server starts:

    python -m contextor.mcp_main


8. Restart Antigravity IDE.

9. Open MCP configuration and check:

    contextor
    Enabled
    tools visible


TROUBLESHOOTING CHECKS
======================

Check active Python:

    python -c "import sys; print(sys.executable)"


Check MCP package:

    python -c "import mcp; print(mcp.__file__)"


Check FastMCP package:

    python -c "import fastmcp; print(fastmcp.__file__)"


Expected:
- mcp and fastmcp must come from the same Python environment.
- Do not mix FastMCP 3.x packages with FastMCP 2.x runtime.
- Do not install FastMCP globally when using an embedded Python distribution.


WINDOWS NOTE
============

For Windows stdio transport:

- keep "-u" in MCP command arguments
- use UTF-8 encoding
- redirect diagnostic output to stderr

Example:

    print("debug", file=sys.stderr, flush=True)


The MCP server must start silently and wait for JSON-RPC messages.
"""
import asyncio
import atexit
import contextvars
import functools
import hashlib
import hmac
import os
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path


def _is_virtual_environment() -> bool:
    """Return whether this interpreter is isolated by venv/virtualenv."""

    return bool(
        getattr(sys, "real_prefix", None)
        or sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    )


def _project_venv_python() -> Path:
    """Return the repository-local interpreter expected to host MCP."""

    venv_dir = Path(__file__).resolve().parents[1] / ".venv"
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _ensure_virtual_environment() -> None:
    """Re-exec MCP in the project venv before importing its dependencies.

    LLM/client use: MCP configuration may safely invoke any Python that can
    import this bootstrap module. Outside a virtual environment the process is
    atomically replaced by ``.venv`` Python, preserving the JSON-RPC stdio
    streams. A missing project venv is a startup error rather than permission to
    fall back to globally installed, potentially incompatible dependencies.
    """

    if _is_virtual_environment():
        return

    interpreter = _project_venv_python()
    if not interpreter.is_file():
        raise RuntimeError(
            "Contextor MCP must run in a virtual environment, but the "
            f"project interpreter was not found: {interpreter}"
        )

    os.execv(
        str(interpreter),
        [str(interpreter), "-u", "-m", "contextor.mcp_main", *sys.argv[1:]],
    )
    raise RuntimeError("Contextor MCP virtual-environment re-exec returned unexpectedly.")


_ensure_virtual_environment()

# Suppress all warnings (like AuthlibDeprecationWarning) to prevent JSON-RPC stream corruption
warnings.filterwarnings("ignore")

from typing import Any, Callable

import uvicorn

from fastmcp import FastMCP
from fastmcp.server.auth.auth import AccessToken, TokenVerifier
from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import Middleware, MiddlewareContext
from fastmcp.tools.tool import ToolResult
from pydantic_core import ValidationError as PydanticCoreValidationError
from contextor.core.analysis.process_pool_lifecycle import (
    terminate_active_process_pools,
)
from contextor.mcp import query_helpers
from contextor.mcp_process_registry import (
    classify_registered_windows_parent,
    classify_registered_windows_process,
    process_identity,
    read_records,
    record_matches_process,
    register_process,
    registry_dir,
    remove_record,
    sys_platform_is_windows,
    terminate_or_confirm_registered_process,
    terminate_registered_process,
)
from contextor.mcp_backend_state import (
    BackendHostOwnerClaim,
    BackendOwnerClaimError,
    PersistentBackendLease,
    classify_backend_owner_process,
    read_backend_owner_claim,
)
from contextor.mcp.documentation import short_description
from contextor.mcp.tools.get_artifact_blast_radius import (
    get_artifact_blast_radius as _get_artifact_blast_radius_impl,
)
from contextor.mcp.tools.get_module_blast_radius import (
    get_module_blast_radius as _get_module_blast_radius_impl,
)
from contextor.mcp.tools.contextor_fact_lineage import (
    contextor_fact_lineage as _contextor_fact_lineage_impl,
)
from contextor.mcp.tools.get_name_collisions import (
    get_name_collisions as _get_name_collisions_impl,
)
from contextor.mcp.tools.search_artifacts import search_artifacts as _search_artifacts_impl
from contextor.mcp.tools.search_source import search_source as _search_source_impl
from contextor.mcp.tools.get_source_range import get_source_range as _get_source_range_impl
from contextor.mcp.tools.get_symbol_call_context import (
    get_symbol_call_context as _get_symbol_call_context_impl,
)
from contextor.mcp.tools.get_symbol_lineage import (
    get_symbol_lineage as _get_symbol_lineage_impl,
)
from contextor.mcp.tools.get_artifacts_for_module import (
    get_artifacts_for_module as _get_artifacts_for_module_impl,
)
from contextor.mcp.tools.lookup_artifact_by_symbol import (
    lookup_artifact_by_symbol as _lookup_artifact_by_symbol_impl,
)
from contextor.mcp.tools.analyze_project import analyze_project as _analyze_project_impl
from contextor.mcp.tools.contextor_profile_analysis import (
    contextor_profile_analysis as _contextor_profile_analysis_impl,
)
from contextor.mcp.tools.analyze_layer import analyze_layer as _analyze_layer_impl
from contextor.mcp.tools.analyze_single_file import (
    analyze_single_file as _analyze_single_file_impl,
)
from contextor.mcp.tools.get_analysis_status import (
    get_analysis_status as _get_analysis_status_impl,
)
from contextor.mcp.tools.get_live_events import get_live_events as _get_live_events_impl
from contextor.mcp.tools.describe_canonical_state import (
    describe_canonical_state as _describe_canonical_state_impl,
)
from contextor.mcp.tools.get_mcp_documentation import (
    get_mcp_documentation as _get_mcp_documentation_impl,
)
from contextor.mcp.tools.lookup_index_entries import (
    lookup_index_entries as _lookup_index_entries_impl,
)
from contextor.mcp.tools.query_canonical_projection import (
    query_canonical_projection as _query_canonical_projection_impl,
)
from contextor.mcp.tools.get_project_architecture import (
    get_project_architecture as _get_project_architecture_impl,
)
from contextor.mcp.tools.get_module_context import (
    get_module_context as _get_module_context_impl,
)
from contextor.mcp.tools.get_file_edit_context import (
    get_file_edit_context as _get_file_edit_context_impl,
)
from contextor.mcp.tools.get_symbol_implementation import (
    _parameter_contract_response as _get_symbol_implementation_parameter_contract_response,
    get_symbol_implementation as _get_symbol_implementation_impl,
)
from contextor.mcp.tools.update_file import update_file as _update_file_impl
from contextor.mcp.tools.get_layer_isolation import (
    get_layer_isolation as _get_layer_isolation_impl,
)
from contextor.mcp.tools.get_report_diff import get_report_diff as _get_report_diff_impl
from contextor.mcp.tools.extract_indexed_report_context import (
    extract_indexed_report_context as _extract_indexed_report_context_impl,
)

_GET_SYMBOL_IMPLEMENTATION_ARGUMENTS = (
    "repo_path",
    "symbol",
    "file_paths",
    "mode",
    "include",
    "methods",
    "member_limit",
    "file_path",
)

_GET_SYMBOL_IMPLEMENTATION_ARGUMENT_SET = frozenset(
    _GET_SYMBOL_IMPLEMENTATION_ARGUMENTS
)

_GET_SYMBOL_IMPLEMENTATION_REQUIRED_ARGUMENTS = (
    "repo_path",
    "symbol",
)


def _get_symbol_implementation_boundary_result(
    *,
    parameter: str,
    invalid_value: Any,
    reason: str,
    similar_candidates: Any = None,
) -> ToolResult:
    return ToolResult(
        content=(
            _get_symbol_implementation_parameter_contract_response(
                parameter=parameter,
                invalid_value=invalid_value,
                reason=reason,
                similar_candidates=similar_candidates,
            )
        )
    )


def _get_symbol_implementation_validation_parameters(
    exc: PydanticCoreValidationError,
) -> list[str] | None:
    errors = exc.errors()

    if not errors:
        return None

    parameters: list[str] = []

    for error in errors:
        location = error.get("loc") or ()

        if not location:
            return None

        parameter = str(location[0])

        if (
            parameter
            not in _GET_SYMBOL_IMPLEMENTATION_ARGUMENT_SET
        ):
            return None

        parameters.append(parameter)

    return sorted(set(parameters))


class _GetSymbolImplementationInputBoundaryMiddleware(
    Middleware
):
    async def on_call_tool(
        self,
        context: MiddlewareContext[Any],
        call_next: Callable[..., Any],
    ) -> ToolResult:
        message = context.message

        if (
            getattr(message, "name", None)
            != "get_symbol_implementation"
        ):
            return await call_next(context)

        arguments = dict(
            getattr(message, "arguments", None)
            or {}
        )

        unknown_arguments = sorted(
            set(arguments)
            - _GET_SYMBOL_IMPLEMENTATION_ARGUMENT_SET
        )

        if unknown_arguments:
            return _get_symbol_implementation_boundary_result(
                parameter="unknown_argument",
                invalid_value=unknown_arguments,
                reason=(
                    "Unknown get_symbol_implementation argument "
                    "name(s): "
                    + ", ".join(unknown_arguments)
                    + ". Valid argument names are: "
                    + ", ".join(
                        _GET_SYMBOL_IMPLEMENTATION_ARGUMENTS
                    )
                    + "."
                ),
                similar_candidates={
                    argument: (
                        query_helpers
                        .fuzzy_choice_candidates(
                            argument,
                            _GET_SYMBOL_IMPLEMENTATION_ARGUMENTS,
                        )
                    )
                    for argument in unknown_arguments
                },
            )

        missing_arguments = [
            parameter
            for parameter
            in _GET_SYMBOL_IMPLEMENTATION_REQUIRED_ARGUMENTS
            if parameter not in arguments
        ]

        if missing_arguments:
            return _get_symbol_implementation_boundary_result(
                parameter="missing_required_argument",
                invalid_value=missing_arguments,
                reason=(
                    "Missing required "
                    "get_symbol_implementation argument(s): "
                    + ", ".join(missing_arguments)
                    + "."
                ),
            )

        try:
            return await call_next(context)

        except ToolError as exc:
            cause = exc.__cause__

            if not isinstance(
                cause,
                PydanticCoreValidationError,
            ):
                raise

            invalid_parameters = (
                _get_symbol_implementation_validation_parameters(
                    cause
                )
            )

            if invalid_parameters is None:
                raise

            parameter = (
                invalid_parameters[0]
                if len(invalid_parameters) == 1
                else "mcp_input_schema"
            )

            invalid_value = {
                name: arguments.get(name)
                for name in invalid_parameters
                if name in arguments
            }

            return _get_symbol_implementation_boundary_result(
                parameter=parameter,
                invalid_value=invalid_value,
                reason=(
                    "FastMCP input-schema validation failed "
                    "for documented "
                    "get_symbol_implementation parameter(s): "
                    + ", ".join(invalid_parameters)
                    + ". Read the parameter types in this "
                    "documentation response and retry once "
                    "with the documented contract."
                ),
            )


_HTTP_TRANSPORTS = frozenset(
    {
        "http",
        "streamable-http",
    }
)

_SERVER_ROLES = frozenset(
    {
        "host-owned",
        "persistent-backend",
    }
)

_MIN_MCP_TOKEN_LENGTH = 32


def _mcp_transport_from_environment() -> str:
    transport = os.environ.get(
        "CONTEXTOR_MCP_TRANSPORT",
        "stdio",
    ).strip().lower()

    if transport not in {
        "stdio",
        "http",
        "streamable-http",
    }:
        raise RuntimeError(
            "Unsupported CONTEXTOR_MCP_TRANSPORT: "
            f"{transport!r}"
        )

    return transport


_MCP_BOOTSTRAP_TRANSPORT = (
    _mcp_transport_from_environment()
)


class _ContextorBearerTokenVerifier(TokenVerifier):
    def __init__(self, token: str) -> None:
        super().__init__()
        self._expected_digest = hashlib.sha256(
            token.encode("utf-8")
        ).digest()

    async def verify_token(
        self,
        token: str,
    ) -> AccessToken | None:
        candidate_digest = hashlib.sha256(
            token.encode("utf-8")
        ).digest()

        if not hmac.compare_digest(
            candidate_digest,
            self._expected_digest,
        ):
            return None

        return AccessToken(
            token=token,
            client_id="contextor-local",
            scopes=[],
            expires_at=None,
            claims={},
        )


def _build_mcp_auth_from_environment(
    transport: str,
) -> TokenVerifier | None:
    if transport not in _HTTP_TRANSPORTS:
        return None

    token = os.environ.get(
        "CONTEXTOR_MCP_TOKEN"
    )

    if (
        token is None
        or len(token) < _MIN_MCP_TOKEN_LENGTH
        or token != token.strip()
    ):
        raise RuntimeError(
            "Streamable HTTP Contextor MCP requires "
            "CONTEXTOR_MCP_TOKEN containing at least "
            "32 non-whitespace-surrounded characters."
        )

    return _ContextorBearerTokenVerifier(token)


# Initialize FastMCP Server
def _create_mcp(
    transport: str,
) -> FastMCP:
    auth = _build_mcp_auth_from_environment(
        transport
    )

    server = FastMCP(
        "Contextor",
        auth=auth,
    )
    server.add_middleware(
        _GetSymbolImplementationInputBoundaryMiddleware()
    )

    if auth is not None:
        os.environ.pop(
            "CONTEXTOR_MCP_TOKEN",
            None,
        )

    return server


mcp = _create_mcp(
    _MCP_BOOTSTRAP_TRANSPORT
)


def _cleanup_orphaned_processes_windows(
    directory: Path,
) -> None:
    """Resolve registered orphans with strict Windows identity proof.

    Allow more than two passes so grandchildren and deeper
    registered descendants are not dependent on file ordering.
    """
    max_passes = len(read_records(directory)) + 1

    for _ in range(max_passes):
        entries = read_records(directory)

        if not entries:
            return

        progress = False

        for record_path, record in entries:
            state = classify_registered_windows_process(record)

            if state == "DEAD":
                remove_record(record_path)
                progress = True
                continue

            if state == "IDENTITY_MISMATCH":
                if not terminate_or_confirm_registered_process(
                    record
                ):
                    raise RuntimeError(
                        "registered process identity not confirmed; "
                        f"pid={record.get('pid')!r}"
                    )

                remove_record(record_path)
                progress = True
                continue

            if state != "ALIVE_MATCH":
                raise RuntimeError(
                    "registered process liveness not confirmed; "
                    f"pid={record.get('pid')!r}"
                )

            parent_state = classify_registered_windows_parent(
                record
            )

            if parent_state == "UNKNOWN":
                raise RuntimeError(
                    "registered parent identity not confirmed; "
                    f"pid={record.get('pid')!r}"
                )

            if parent_state == "PARENT_ALIVE":
                continue

            if not terminate_or_confirm_registered_process(
                record
            ):
                raise RuntimeError(
                    "registered orphan process termination "
                    "was not confirmed; "
                    f"pid={record.get('pid')!r}"
                )

            remove_record(record_path)
            progress = True

        if not progress:
            return

    raise RuntimeError(
        "registered Windows orphan cleanup exceeded "
        "its bounded multilevel sweep"
    )


def _cleanup_owned_processes_windows(
    directory: Path,
    owner_pid: int,
) -> None:
    """Clean direct children only with confirmed owner identity."""
    if type(owner_pid) is not int or not 0 < owner_pid <= 0xFFFFFFFF:
        raise RuntimeError(
            "registered MCP owner PID is invalid"
        )

    for record_path, record in read_records(directory):
        if type(record.get("parent_pid")) is not int:
            continue

        if record["parent_pid"] != owner_pid:
            continue

        parent_state = classify_registered_windows_parent(
            record
        )

        if parent_state == "UNKNOWN":
            raise RuntimeError(
                "registered MCP child parent identity "
                "was not confirmed; "
                f"pid={record.get('pid')!r}"
            )

        if parent_state == "ORPHAN":
            # The record belongs to a different generation
            # of this PID or its parent has already exited.
            # The orphan sweep resolves it independently.
            continue

        if not terminate_or_confirm_registered_process(
            record
        ):
            raise RuntimeError(
                "registered MCP child termination "
                "was not confirmed; "
                f"pid={record.get('pid')!r}"
            )

        remove_record(record_path)


def _cleanup_orphaned_processes(directory: Path) -> None:
    """Stop only registered MCP/Git processes whose recorded parent is gone."""
    if sys_platform_is_windows():
        _cleanup_orphaned_processes_windows(directory)
        return

    # Legacy non-Windows behavior.
    # Two passes handle a stale server and one of its Git children regardless
    # of filesystem iteration order: pass one stops the server, pass two the child.
    for _ in range(2):
        stopped_process = False
        for record_path, record in read_records(directory):
            if not record_matches_process(record):
                remove_record(record_path)
                continue
            try:
                parent_pid = int(record["parent_pid"])
            except (KeyError, TypeError, ValueError):
                remove_record(record_path)
                continue
            _, parent_creation_time, parent_alive = process_identity(parent_pid)
            expected_parent_creation = record.get("parent_creation_time")
            if expected_parent_creation is not None and parent_creation_time is not None:
                parent_alive = int(expected_parent_creation) == parent_creation_time
            if not parent_alive:
                if not terminate_registered_process(record):
                    raise RuntimeError(
                        "registered orphan process termination "
                        "was not confirmed; "
                        f"pid={record.get('pid')!r}"
                    )
                stopped_process = True
                remove_record(record_path)
        if not stopped_process:
            break


def _cleanup_owned_processes(directory: Path, owner_pid: int) -> None:
    """Stop registered child processes still owned by this server."""
    if sys_platform_is_windows():
        _cleanup_owned_processes_windows(directory, owner_pid)
        return

    for record_path, record in read_records(directory):
        try:
            is_child = int(record.get("parent_pid")) == owner_pid
        except (TypeError, ValueError):
            is_child = False
        if is_child:
            if not terminate_registered_process(record):
                raise RuntimeError(
                    "registered MCP child termination "
                    "was not confirmed; "
                    f"pid={record.get('pid')!r}"
                )
            remove_record(record_path)


def _shutdown_mcp_owned_processes(
    directory: Path,
    owner_pid: int,
    *,
    timeout: float = 1.5,
) -> None:
    from contextor.mcp import analysis_jobs
    analysis_jobs.request_analysis_shutdown(
        timeout=timeout,
    )
    terminate_active_process_pools(
        timeout=timeout,
    )
    analysis_jobs.request_analysis_shutdown(
        timeout=timeout,
    )
    _cleanup_owned_processes(
        directory,
        owner_pid,
    )
    _cleanup_orphaned_processes(
        directory,
    )


import inspect
from typing import Any, Callable


def _tool_repository_argument(
    func: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> Any:
    try:
        bound = inspect.signature(func).bind_partial(*args, **kwargs)
    except (TypeError, ValueError):
        return None

    for name in ("repo_path", "root_path"):
        value = bound.arguments.get(name)
        if value:
            return value

    return None


def _resolve_telemetry_clients(root_path: Any = None) -> list[Any]:
    from pathlib import Path
    from contextor.core.live_state import connect
    from contextor.mcp import runtime as mcp_runtime

    clients: list[Any] = []
    seen_endpoints: set[tuple[Any, ...]] = set()

    def add_client(client: Any) -> None:
        if client is None:
            return
        ep = getattr(client, "endpoint", None)
        key = (
            getattr(ep, "host", None),
            getattr(ep, "port", None),
            getattr(ep, "authkey_hex", None),
        ) if ep is not None else ("object", id(client))

        if key in seen_endpoints:
            return

        seen_endpoints.add(key)
        clients.append(client)

    if root_path is not None:
        try:
            root = Path(root_path).expanduser().resolve()
            add_client(connect(root))
        except Exception:
            pass

        # CRITICAL: explicit repository ownership never falls through.
        return clients

    for root_str in sorted(mcp_runtime._live_engines):
        try:
            add_client(connect(Path(root_str)))
        except Exception:
            continue

    return clients


def _emit_mcp_call_telemetry(
    tool_name: str,
    root_path: Any,
    success: bool,
    error: str | None = None,
    trace_op: str | None = None,
) -> dict[str, Any] | None:
    response = None
    try:
        clients = _resolve_telemetry_clients(root_path)
        for client in clients:
            try:
                response = client.record_activity(
                    category="MCP_CALL",
                    tool=tool_name,
                    source="mcp",
                    success=success,
                    error=error,
                    message=f"{tool_name}" + (f" (failed: {error})" if not success else ""),
                    trace_op=trace_op,
                )
            except Exception:
                pass
    except Exception:
        pass
    return response


def _create_mcp_executor() -> ThreadPoolExecutor:
    return ThreadPoolExecutor(max_workers=1)


_sync_mcp_executor = _create_mcp_executor()
_async_mcp_instrumentation_executor = _create_mcp_executor()


@contextmanager
def _mcp_server_executor_scope():
    global _sync_mcp_executor
    global _async_mcp_instrumentation_executor

    previous_sync = _sync_mcp_executor
    previous_instrumentation = (
        _async_mcp_instrumentation_executor
    )

    sync_executor = _create_mcp_executor()
    try:
        instrumentation_executor = _create_mcp_executor()
    except BaseException:
        sync_executor.shutdown(
            wait=True,
            cancel_futures=True,
        )
        raise

    _sync_mcp_executor = sync_executor
    _async_mcp_instrumentation_executor = (
        instrumentation_executor
    )

    try:
        yield
    finally:
        try:
            try:
                sync_executor.shutdown(
                    wait=False,
                    cancel_futures=True,
                )
            finally:
                instrumentation_executor.shutdown(
                    wait=False,
                    cancel_futures=True,
                )
        finally:
            try:
                try:
                    sync_executor.shutdown(wait=True)
                finally:
                    instrumentation_executor.shutdown(
                        wait=True
                    )
            finally:
                _sync_mcp_executor = previous_sync
                _async_mcp_instrumentation_executor = (
                    previous_instrumentation
                )


async def _run_async_mcp_instrumentation(
    func: Any,
    *args: Any,
    **kwargs: Any,
) -> Any:
    loop = asyncio.get_running_loop()
    context = contextvars.copy_context()
    call = functools.partial(func, *args, **kwargs)
    return await loop.run_in_executor(
        _async_mcp_instrumentation_executor,
        context.run,
        call,
    )


def _instrument_mcp_tool(func: Any, tool_name: str) -> Any:
    import time
    from inspect import iscoroutinefunction
    from contextor.mcp.diagnostics import inject_diagnostics_summary
    from contextor.core.runtime_trace import new_trace_operation, trace_event

    def emit_trace(*args: Any, **kwargs: Any) -> None:
        try:
            trace_event(*args, **kwargs)
        except Exception:
            pass

    def emit_telemetry(*, root_path: Any, success: bool, error: str | None, trace_op: str):
        try:
            return _emit_mcp_call_telemetry(
                tool_name, root_path, success=success, error=error, trace_op=trace_op
            )
        except TypeError as exc:
            # Preserve compatibility with narrow test/embedding shims that
            # still implement the pre-trace four-argument telemetry hook.
            if "trace_op" not in str(exc):
                raise
            return _emit_mcp_call_telemetry(tool_name, root_path, success=success, error=error)
    signature = inspect.signature(func)
    supports_allow_large_output = "allow_large_output" in signature.parameters

    if iscoroutinefunction(func):
        def begin_async_call(
            args: tuple[Any, ...],
            kwargs: dict[str, Any],
        ) -> tuple[Any, float, Any, bool, Any]:
            op = new_trace_operation("m")
            started = time.monotonic()
            root_path = _tool_repository_argument(
                func, args, kwargs
            )
            emit_trace(
                "MCP", "CALL_START",
                op=op, tool=tool_name, repo=root_path,
            )
            try:
                bound = signature.bind_partial(*args, **kwargs)
                allow_large_output = bool(
                    bound.arguments.get(
                        "allow_large_output", False
                    )
                )
                fields = bound.arguments.get("fields")
            except (TypeError, ValueError):
                allow_large_output = False
                fields = None

            return (
                op,
                started,
                root_path,
                allow_large_output,
                fields,
            )

        def finish_async_call(
            result: Any,
            op: Any,
            started: float,
            root_path: Any,
            allow_large_output: bool,
            fields: Any,
        ) -> Any:
            emit_trace(
                "MCP", "IMPLEMENTATION_END",
                op=op, tool=tool_name,
                elapsed_ms=(
                    time.monotonic() - started
                ) * 1000.0,
            )
            diagnostics_started = time.monotonic()
            result = inject_diagnostics_summary(
                result,
                root_path,
                tool_name,
                allow_large_output=allow_large_output,
                supports_allow_large_output=(
                    supports_allow_large_output
                ),
                fields=fields,
            )
            emit_trace(
                "MCP", "DIAGNOSTICS_END",
                op=op, tool=tool_name,
                elapsed_ms=(
                    time.monotonic() - diagnostics_started
                ) * 1000.0,
            )
            telemetry = emit_telemetry(
                root_path=root_path,
                success=True,
                error=None,
                trace_op=op,
            )
            emit_trace(
                "MCP", "TELEMETRY_END",
                op=op, tool=tool_name,
                rev=(telemetry or {}).get("revision")
                    if isinstance(telemetry, dict) else None,
                seq=(telemetry or {}).get("seq")
                    if isinstance(telemetry, dict) else None,
                elapsed_ms=(
                    time.monotonic() - started
                ) * 1000.0,
            )
            emit_trace(
                "MCP", "CALL_END",
                op=op, tool=tool_name,
                elapsed_ms=(
                    time.monotonic() - started
                ) * 1000.0,
                status="ok",
                bytes=len(result.encode("utf-8"))
                    if isinstance(result, str) else None,
            )
            return result

        def fail_async_call(
            exc: Exception,
            op: Any,
            started: float,
            root_path: Any,
        ) -> None:
            emit_trace(
                "MCP", "CALL_FAIL",
                op=op, tool=tool_name,
                elapsed_ms=(
                    time.monotonic() - started
                ) * 1000.0,
                err=exc,
            )
            emit_telemetry(
                root_path=root_path,
                success=False,
                error=str(exc),
                trace_op=op,
            )

        @functools.wraps(func)
        async def async_wrapper(
            *args: Any, **kwargs: Any
        ) -> Any:
            (
                op,
                started,
                root_path,
                allow_large_output,
                fields,
            ) = await _run_async_mcp_instrumentation(
                begin_async_call, args, kwargs
            )

            try:
                result = await func(*args, **kwargs)
                return await _run_async_mcp_instrumentation(
                    finish_async_call,
                    result,
                    op,
                    started,
                    root_path,
                    allow_large_output,
                    fields,
                )
            except Exception as exc:
                await _run_async_mcp_instrumentation(
                    fail_async_call,
                    exc,
                    op,
                    started,
                    root_path,
                )
                raise

        return async_wrapper
    else:
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            op = new_trace_operation("m")
            started = time.monotonic()
            root_path = _tool_repository_argument(func, args, kwargs)
            emit_trace("MCP", "CALL_START", op=op, tool=tool_name, repo=root_path)
            try:
                bound = signature.bind_partial(*args, **kwargs)
                allow_large_output = bool(bound.arguments.get("allow_large_output", False))
                fields = bound.arguments.get("fields")
            except (TypeError, ValueError):
                allow_large_output = False
                fields = None
            try:
                result = func(*args, **kwargs)
                emit_trace("MCP", "IMPLEMENTATION_END", op=op, tool=tool_name, elapsed_ms=(time.monotonic() - started) * 1000.0)
                diagnostics_started = time.monotonic()
                result = inject_diagnostics_summary(
                    result,
                    root_path,
                    tool_name,
                    allow_large_output=allow_large_output,
                    supports_allow_large_output=supports_allow_large_output,
                    fields=fields,
                )
                emit_trace("MCP", "DIAGNOSTICS_END", op=op, tool=tool_name, elapsed_ms=(time.monotonic() - diagnostics_started) * 1000.0)
                telemetry = emit_telemetry(root_path=root_path, success=True, error=None, trace_op=op)
                emit_trace("MCP", "TELEMETRY_END", op=op, tool=tool_name, rev=(telemetry or {}).get("revision") if isinstance(telemetry, dict) else None, seq=(telemetry or {}).get("seq") if isinstance(telemetry, dict) else None, elapsed_ms=(time.monotonic() - started) * 1000.0)
                emit_trace("MCP", "CALL_END", op=op, tool=tool_name, elapsed_ms=(time.monotonic() - started) * 1000.0, status="ok", bytes=len(result.encode("utf-8")) if isinstance(result, str) else None)
                return result
            except Exception as exc:
                emit_trace("MCP", "CALL_FAIL", op=op, tool=tool_name, elapsed_ms=(time.monotonic() - started) * 1000.0, err=exc)
                emit_telemetry(root_path=root_path, success=False, error=str(exc), trace_op=op)
                raise

        @functools.wraps(func)
        async def offloaded_sync_wrapper(
            *args: Any, **kwargs: Any
        ) -> Any:
            loop = asyncio.get_running_loop()
            context = contextvars.copy_context()
            call = functools.partial(sync_wrapper, *args, **kwargs)
            return await loop.run_in_executor(
                _sync_mcp_executor,
                context.run,
                call,
            )

        return offloaded_sync_wrapper


def register_mcp_tool(
    func: Any,
    name: str | None = None,
    description: str | None = None,
) -> Any:
    tool_name = name or func.__name__
    desc = description or short_description(tool_name)
    wrapped = _instrument_mcp_tool(func, tool_name)
    return mcp.tool(name=tool_name, description=desc, output_schema=None)(wrapped)


REGISTERED_MCP_TOOL_NAMES: tuple[str, ...] = (
    "analyze_project",
    "analyze_layer",
    "analyze_single_file",
    "get_analysis_status",
    "get_live_events",
    "update_file",
    "get_project_architecture",
    "get_module_context",
    "get_artifact_blast_radius",
    "search_artifacts",
    "get_symbol_implementation",
    "get_file_edit_context",
    "get_layer_isolation",
    "get_report_diff",
    "describe_canonical_state",
    "query_canonical_projection",
    "extract_indexed_report_context",
    "lookup_index_entries",
    "get_artifacts_for_module",
    "lookup_artifact_by_symbol",
    "search_source",
    "get_source_range",
    "get_symbol_call_context",
    "get_symbol_lineage",
    "get_name_collisions",
    "get_mcp_documentation",
    "get_module_blast_radius",
    "contextor_fact_lineage",
    "contextor_profile_analysis",
)


# ==========================================================
# 1. ANALYSIS TRIGGER TOOLS
# ==========================================================

analyze_project = register_mcp_tool(_analyze_project_impl, name="analyze_project")
analyze_layer = register_mcp_tool(_analyze_layer_impl, name="analyze_layer")
analyze_single_file = register_mcp_tool(_analyze_single_file_impl, name="analyze_single_file")
get_analysis_status = register_mcp_tool(_get_analysis_status_impl, name="get_analysis_status")
get_live_events = register_mcp_tool(_get_live_events_impl, name="get_live_events")
update_file = register_mcp_tool(_update_file_impl, name="update_file")


# ==========================================================
# 2. QUERY LAYER (OPTIMIZED FOR LLM)
# ==========================================================

get_project_architecture = register_mcp_tool(_get_project_architecture_impl, name="get_project_architecture")
get_module_context = register_mcp_tool(_get_module_context_impl, name="get_module_context")
get_artifact_blast_radius = register_mcp_tool(_get_artifact_blast_radius_impl, name="get_artifact_blast_radius")
search_artifacts = register_mcp_tool(_search_artifacts_impl, name="search_artifacts")
get_symbol_implementation = register_mcp_tool(_get_symbol_implementation_impl, name="get_symbol_implementation")
get_file_edit_context = register_mcp_tool(_get_file_edit_context_impl, name="get_file_edit_context")
get_layer_isolation = register_mcp_tool(_get_layer_isolation_impl, name="get_layer_isolation")
get_report_diff = register_mcp_tool(_get_report_diff_impl, name="get_report_diff")
describe_canonical_state = register_mcp_tool(_describe_canonical_state_impl, name="describe_canonical_state")
query_canonical_projection = register_mcp_tool(_query_canonical_projection_impl, name="query_canonical_projection")


# ==========================================================
# 3. TARGETED INDEX / ARTIFACT QUERY TOOLS
# ==========================================================

extract_indexed_report_context = register_mcp_tool(_extract_indexed_report_context_impl, name="extract_indexed_report_context")
lookup_index_entries = register_mcp_tool(_lookup_index_entries_impl, name="lookup_index_entries")
get_artifacts_for_module = register_mcp_tool(_get_artifacts_for_module_impl, name="get_artifacts_for_module")
lookup_artifact_by_symbol = register_mcp_tool(_lookup_artifact_by_symbol_impl, name="lookup_artifact_by_symbol")
search_source = register_mcp_tool(_search_source_impl, name="search_source")
get_source_range = register_mcp_tool(_get_source_range_impl, name="get_source_range")
get_symbol_call_context = register_mcp_tool(_get_symbol_call_context_impl, name="get_symbol_call_context")
get_symbol_lineage = register_mcp_tool(
    _get_symbol_lineage_impl,
    name="get_symbol_lineage",
)
get_name_collisions = register_mcp_tool(_get_name_collisions_impl, name="get_name_collisions")
get_mcp_documentation = register_mcp_tool(_get_mcp_documentation_impl, name="get_mcp_documentation")
get_module_blast_radius = register_mcp_tool(_get_module_blast_radius_impl, name="get_module_blast_radius")
contextor_fact_lineage = register_mcp_tool(_contextor_fact_lineage_impl, name="contextor_fact_lineage")
contextor_profile_analysis = register_mcp_tool(
    _contextor_profile_analysis_impl,
    name="contextor_profile_analysis",
)


def _server_role_from_environment() -> str:
    role = os.environ.get(
        "CONTEXTOR_MCP_SERVER_ROLE",
        "host-owned",
    ).strip().lower()

    if role not in _SERVER_ROLES:
        raise RuntimeError(
            "Unsupported CONTEXTOR_MCP_SERVER_ROLE: "
            f"{role!r}"
        )

    return role


def _process_directory_from_environment() -> Path:
    configured = os.environ.get(
        "CONTEXTOR_MCP_PROCESS_REGISTRY"
    )

    if configured:
        return Path(
            configured
        ).expanduser().resolve()

    return registry_dir(
        Path.cwd().resolve()
    )


def _register_server_root(
    process_directory: Path,
    role: str,
) -> Path | None:
    if role == "persistent-backend":
        return None

    return register_process(
        process_directory,
        pid=os.getpid(),
        parent_pid=os.getppid(),
        kind="mcp-server",
        executable=sys.executable,
    )


_PERSISTENT_BACKEND_OWNER_POLL_INTERVAL = 0.75


def _evaluate_persistent_backend_owner(
    *,
    backend_instance_id: str,
    pinned_claim: BackendHostOwnerClaim | None,
) -> tuple[BackendHostOwnerClaim | None, bool]:
    try:
        current = read_backend_owner_claim()
    except BackendOwnerClaimError:
        return pinned_claim, False

    if pinned_claim is None:
        if (
            current is None
            or current.backend_instance_id != backend_instance_id
        ):
            return None, False

        owner_state = classify_backend_owner_process(current)

        if owner_state == "match":
            return current, False

        if owner_state == "stale":
            return None, True

        return None, False

    if current != pinned_claim:
        return pinned_claim, True

    owner_state = classify_backend_owner_process(pinned_claim)

    if owner_state == "stale":
        return pinned_claim, True

    return pinned_claim, False


async def _watch_persistent_backend_owner(
    server: uvicorn.Server,
    *,
    backend_instance_id: str,
    poll_interval: float = _PERSISTENT_BACKEND_OWNER_POLL_INTERVAL,
) -> None:
    pinned_claim = None

    while not server.should_exit:
        pinned_claim, instance_revoked = (
            _evaluate_persistent_backend_owner(
                backend_instance_id=backend_instance_id,
                pinned_claim=pinned_claim,
            )
        )

        if instance_revoked:
            server.should_exit = True
            return

        await asyncio.sleep(poll_interval)


def _create_persistent_http_server(
    *,
    host: str,
    port: int,
) -> uvicorn.Server:
    app = mcp.http_app(
        path=None,
        transport="streamable-http",
        middleware=None,
        stateless_http=None,
    )

    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        timeout_graceful_shutdown=0,
        lifespan="on",
        log_level=mcp._deprecated_settings.log_level.lower(),
    )

    return uvicorn.Server(config)


async def _run_persistent_http_server(
    server: uvicorn.Server,
    *,
    backend_instance_id: str,
    owner_poll_interval: float = _PERSISTENT_BACKEND_OWNER_POLL_INTERVAL,
) -> None:
    watchdog_task = asyncio.create_task(
        _watch_persistent_backend_owner(
            server,
            backend_instance_id=backend_instance_id,
            poll_interval=owner_poll_interval,
        )
    )

    try:
        await server.serve()
    finally:
        watchdog_task.cancel()
        try:
            await watchdog_task
        except asyncio.CancelledError:
            pass


def main():
    """Entry point for the MCP server."""
    if sys.platform == "win32":
        sys.stdout.reconfigure(
            encoding="utf-8"
        )
        sys.stderr.reconfigure(
            encoding="utf-8"
        )

    import asyncio

    transport = (
        _mcp_transport_from_environment()
    )

    if transport != _MCP_BOOTSTRAP_TRANSPORT:
        raise RuntimeError(
            "CONTEXTOR_MCP_TRANSPORT changed after "
            "FastMCP construction; transport and auth "
            "must be selected before importing "
            "contextor.mcp_server."
        )

    role = _server_role_from_environment()

    if (
        role == "persistent-backend"
        and transport not in _HTTP_TRANSPORTS
    ):
        raise RuntimeError(
            "persistent-backend role requires "
            "Streamable HTTP transport."
        )

    if sys.platform == "win32":
        from contextor.mcp_backend_job import (
            protect_host_owned_mcp,
            protect_persistent_backend,
        )

        if role == "host-owned":
            protect_host_owned_mcp()
        else:
            protect_persistent_backend()

    process_directory = (
        _process_directory_from_environment()
    )

    http_host = None
    http_port = None

    if transport in _HTTP_TRANSPORTS:
        http_host = os.environ.get(
            "CONTEXTOR_MCP_HOST",
            "127.0.0.1",
        )

        http_port = int(
            os.environ.get(
                "CONTEXTOR_MCP_PORT",
                "8765",
            )
        )

    backend_lease = None

    if role == "persistent-backend":
        backend_lease = (
            PersistentBackendLease.acquire(
                host=http_host,
                port=http_port,
                transport="streamable-http",
                process_registry=process_directory,
            )
        )

        atexit.register(
            backend_lease.release
        )

    try:
        _cleanup_orphaned_processes(
            process_directory
        )

        previous_registry = os.environ.get(
            "CONTEXTOR_MCP_PROCESS_REGISTRY"
        )

        os.environ[
            "CONTEXTOR_MCP_PROCESS_REGISTRY"
        ] = str(process_directory)

        server_record = _register_server_root(
            process_directory,
            role,
        )

        cleanup_done = False

        def _shutdown_cleanup() -> None:
            nonlocal cleanup_done

            if cleanup_done:
                return

            try:
                _shutdown_mcp_owned_processes(
                    process_directory,
                    os.getpid(),
                )

                if server_record is not None:
                    remove_record(
                        server_record
                    )

                cleanup_done = True
            finally:
                if previous_registry is None:
                    os.environ.pop(
                        "CONTEXTOR_MCP_PROCESS_REGISTRY",
                        None,
                    )
                else:
                    os.environ[
                        "CONTEXTOR_MCP_PROCESS_REGISTRY"
                    ] = previous_registry

        atexit.register(
            _shutdown_cleanup
        )

        async def _run():
            if role == "persistent-backend":
                server = _create_persistent_http_server(
                    host=http_host,
                    port=http_port,
                )
                await _run_persistent_http_server(
                    server,
                    backend_instance_id=backend_lease.record.instance_id,
                )
            elif transport in _HTTP_TRANSPORTS:
                await mcp.run_http_async(
                    transport="streamable-http",
                    host=http_host,
                    port=http_port,
                    show_banner=False,
                )
            else:
                await mcp.run_stdio_async()

        try:
            with _mcp_server_executor_scope():
                asyncio.run(
                    _run()
                )
        finally:
            _shutdown_cleanup()

    finally:
        if backend_lease is not None:
            backend_lease.release()


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    main()
