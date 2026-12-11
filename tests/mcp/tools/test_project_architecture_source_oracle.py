import asyncio
import importlib
import json

from contextor import mcp_server
from contextor.core.api.facade import ContextorFacade
from contextor.core.paths import current_report_dir, report_io_path


architecture_tool = importlib.import_module(
    "contextor.mcp.tools.get_project_architecture"
)


def _write_sources(root, sources):
    root.mkdir(parents=True)
    for name, source in sources.items():
        (root / name).write_text(source, encoding="utf-8")


def _read(root):
    return json.loads(asyncio.run(mcp_server.get_project_architecture.fn(
        repo_path=str(root), fields=["summary", "name_collisions"],
        allow_large_output=True,
    )))


def _assert_oracle(result, *, nodes, hard_edges):
    assert result["status"] in {"ok", "partial"}
    assert result["selected_fields"] == ["summary", "name_collisions"]
    assert result["report_catalog"]["summary"]["available"] is True
    assert result["report_catalog"]["name_collisions"]["available"] is True
    metrics = result["reports"]["summary"]["metrics"]
    assert metrics["nodes"] == nodes
    assert metrics["edges_hard"] == hard_edges
    collisions = result["reports"]["name_collisions"]
    assert collisions["total_collisions"] == 0
    assert collisions["collisions"] == []
    assert result["live_state"]["available"] is False


def test_source_oracle_and_same_basename_report_isolation(isolated_dirs, monkeypatch):
    left = isolated_dirs / "left" / "project"
    right = isolated_dirs / "right" / "project"
    _write_sources(left, {
        "alpha.py": "def alpha_api():\n    return 1\n",
        "beta.py": "from alpha import alpha_api\n\ndef beta_api():\n    return alpha_api()\n",
    })
    _write_sources(right, {
        "gamma.py": "def gamma_api():\n    return 2\n",
        "delta.py": "from gamma import gamma_api\n\ndef delta_api():\n    return gamma_api()\n",
        "epsilon.py": "from delta import delta_api\n\ndef epsilon_api():\n    return delta_api()\n",
    })
    monkeypatch.setattr(architecture_tool.mcp_runtime, "get_or_init_engine", lambda _root: None)
    for root in (left, right):
        errors, _ = ContextorFacade.analyze_project(str(root))
        assert not errors, repr(errors)

    _assert_oracle(_read(left), nodes=2, hard_edges=1)
    _assert_oracle(_read(right), nodes=3, hard_edges=2)

    # Remove only the left historical summary; the right report must never
    # substitute for it, even with identical repository basenames.
    left_summary = report_io_path(current_report_dir(left) / "summary.json")
    right_summary = report_io_path(current_report_dir(right) / "summary.json")
    assert left_summary != right_summary
    left_summary.unlink()
    missing = _read(left)
    assert missing["status"] == "partial"
    assert missing["report_catalog"]["summary"]["available"] is False
    assert missing["reports"]["summary"] == {
        "available": False,
        "state": "unavailable",
        "reason": "Completed project report not found: summary.json",
    }
    assert missing["reports"]["name_collisions"]["total_collisions"] == 0
    assert right_summary.is_file()
    _assert_oracle(_read(right), nodes=3, hard_edges=2)
