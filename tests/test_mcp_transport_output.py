import asyncio
import json

from fastmcp.tools.tool import ToolResult

from contextor.mcp_server import mcp, register_mcp_tool


def test_registered_string_tool_emits_content_without_structured_content():
    name = "synthetic_transport_output"

    def synthetic_transport_output() -> str:
        return json.dumps({"status": "synthetic_ok"})

    registered = register_mcp_tool(
        synthetic_transport_output,
        name=name,
        description="Synthetic transport-output regression tool.",
    )
    try:
        assert registered.output_schema is None

        result = asyncio.run(registered.run({}))

        assert isinstance(result, ToolResult)
        assert result.structured_content is None
        assert len(result.content) == 1
        payload = json.loads(result.content[0].text)
        assert payload["status"] == "synthetic_ok"
    finally:
        mcp.remove_tool(name)


def test_mcp_imports_preserve_warning_policy():
    import subprocess
    import sys

    for module_name in (
        "contextor.mcp_server",
        "contextor.mcp_worker",
    ):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import importlib, warnings, sys\n"
                    "warnings.simplefilter('always')\n"
                    "importlib.import_module(sys.argv[1])\n"
                    "warnings.warn("
                    "'contextor-warning-policy-probe', "
                    "UserWarning)\n"
                ),
                module_name,
            ],
            capture_output=True,
            text=True,
            check=True,
        )

        assert (
            "contextor-warning-policy-probe"
            in result.stderr
        ), module_name

        assert (
            "contextor-warning-policy-probe"
            not in result.stdout
        ), module_name
