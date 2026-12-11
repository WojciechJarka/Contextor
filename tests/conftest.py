"""
Shared test fixtures.

The 'contextor' package is importable from a source checkout as long as
the project root is on sys.path; no import machinery tricks required.
"""

import sys
from pathlib import Path

import pytest
from tests.registry_process_isolation import isolated_registry_root

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def suppress_semantic_logging_in_tests(monkeypatch):
    from contextor.core import paths
    from contextor.core.semantic_logging import SEMANTIC_LOG_SUPPRESSION_ENV

    monkeypatch.setenv(SEMANTIC_LOG_SUPPRESSION_ENV, "1")
    monkeypatch.setattr(paths, "_resolve_semantic_logs_dir", paths._user_semantic_logs_dir)


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "protected_storage: exercise real protected Windows storage resolvers"
    )


@pytest.fixture(autouse=True)
def isolate_runtime_storage_resolvers(monkeypatch, request):
    if request.node.get_closest_marker("protected_storage") is not None:
        return

    from contextor.core import paths
    from contextor import mcp_backend_state

    monkeypatch.setattr(paths, "_resolve_app_cache_dir", paths._legacy_app_cache_dir)
    monkeypatch.setattr(paths, "_resolve_runtime_logs_dir", paths._legacy_runtime_logs_dir)
    monkeypatch.setattr(
        mcp_backend_state,
        "_resolve_backend_state_dir",
        mcp_backend_state._legacy_backend_state_dir,
    )


@pytest.fixture
def isolated_dirs(tmp_path, monkeypatch):
    """
    Redirects cache, state and output away from real user directories.
    """

    for variable, name in (
        ("CONTEXTOR_CACHE_DIR", "cache"),
        ("CONTEXTOR_STATE_DIR", "state"),
        ("CONTEXTOR_OUTPUT_DIR", "output"),
        ("CONTEXTOR_REGISTRY_DIR", "registries"),
    ):
        monkeypatch.setenv(variable, str(tmp_path / name))

    return tmp_path


@pytest.fixture(autouse=True)
def isolate_live_test_artifacts(request, tmp_path, monkeypatch):
    """LIVE tests must never write reports or cache into production locations."""

    if request.node.get_closest_marker("live") is None:
        return
    for variable, name in (
        ("CONTEXTOR_CACHE_DIR", "live-cache"),
        ("CONTEXTOR_STATE_DIR", "live-state"),
        ("CONTEXTOR_OUTPUT_DIR", "live-output"),
        ("CONTEXTOR_REGISTRY_DIR", "live-registries"),
    ):
        monkeypatch.setenv(variable, str(tmp_path / name))


@pytest.fixture(autouse=True)
def isolate_central_registry(tmp_path, monkeypatch, isolate_live_test_artifacts, request):
    """No test may write repository identities into Contextor's real registry."""

    if request.node.get_closest_marker("live") is None:
        monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(tmp_path / "registries"))


@pytest.fixture(autouse=True)
def isolate_registry_process_admission(monkeypatch):
    """Keep ordinary unit tests outside the real admission domain."""

    from contextor.core import repository_storage

    monkeypatch.setattr(
        repository_storage,
        "_resolve_repository_registry_root",
        isolated_registry_root,
    )


@pytest.fixture
def isolate_live_child_registry(monkeypatch):
    from contextor.core.live_state import runtime
    from tests.registry_process_isolation import (
        wrap_live_runtime_spawn,
    )

    monkeypatch.setattr(
        runtime,
        "_spawn_runtime_subprocess",
        wrap_live_runtime_spawn(
            runtime._spawn_runtime_subprocess
        ),
    )


@pytest.fixture
def sample_repo(tmp_path):
    """
    Small repository exercising imports, a cycle and a name collision.
    """

    root = tmp_path / "repo"

    files = {
        "core/__init__.py": "",
        "core/alpha.py": (
            "from core.beta import helper\n"
            "\n"
            "MAX_ITEMS = 10\n"
            "\n"
            "\n"
            "class Engine:\n"
            "    def start(self):\n"
            "        return helper()\n"
        ),
        "core/beta.py": ("from core.alpha import Engine\n\n\ndef helper():\n    return 1\n"),
        "core/gamma.py": (
            "MAX_ITEMS = 99\n"
            "\n"
            "\n"
            "def helper():\n"
            "    return 'a completely different implementation'\n"
        ),
        "ui/__init__.py": "",
        "ui/app.py": (
            "from core.alpha import Engine\n\n\ndef run():\n    return Engine().start()\n"
        ),
    }

    for relative, content in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    return root
