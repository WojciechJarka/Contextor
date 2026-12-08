"""Explicit registry isolation for test-owned processes."""

from __future__ import annotations

import os
import runpy
import sys
import types
from pathlib import Path


def isolated_registry_root() -> Path:
    configured = os.environ.get(
        "CONTEXTOR_REGISTRY_DIR"
    )

    if not configured:
        raise RuntimeError(
            "Test registry isolation is missing"
        )

    return Path(configured).expanduser().resolve()


def install_child_registry_isolation(
    registry_root: str | Path,
) -> None:
    from contextor.core import repository_storage

    root = Path(registry_root)

    if not root.is_absolute() or ".." in root.parts:
        raise RuntimeError(
            "Child registry isolation requires an absolute path"
        )

    repository_storage._resolve_repository_registry_root = (
        lambda: root
    )


def install_child_storage_isolation() -> None:
    from contextor.core import paths
    from contextor import mcp_backend_state

    paths._resolve_app_cache_dir = paths._legacy_app_cache_dir
    paths._resolve_runtime_logs_dir = paths._legacy_runtime_logs_dir
    mcp_backend_state._resolve_backend_state_dir = (
        mcp_backend_state._legacy_backend_state_dir
    )


def isolated_spawn_target(
    registry_root,
    target,
    args,
    kwargs,
):
    install_child_registry_isolation(registry_root)
    install_child_storage_isolation()
    return target(*args, **kwargs)


def isolated_registry_process(
    context,
    *,
    target,
    args=(),
    kwargs=None,
    **process_options,
):
    return context.Process(
        target=isolated_spawn_target,
        args=(
            str(isolated_registry_root()),
            target,
            args,
            {} if kwargs is None else kwargs,
        ),
        **process_options,
    )


def run_isolated_python_child() -> None:
    root, mode, target, *arguments = sys.argv[1:]

    install_child_registry_isolation(root)
    install_child_storage_isolation()

    if mode == "-m":
        sys.argv = [target, *arguments]
        sys.path[0] = os.getcwd()

        runpy.run_module(
            target,
            run_name="__main__",
            alter_sys=True,
        )

    elif mode == "-c":
        sys.argv = ["-c", *arguments]
        sys.path[0] = ""

        main = types.ModuleType("__main__")
        main.__package__ = None
        main.__spec__ = None
        sys.modules["__main__"] = main

        exec(
            compile(target, "<string>", "exec"),
            main.__dict__,
        )

    else:
        raise RuntimeError(
            f"Unsupported test child mode: {mode}"
        )


def isolated_python_command(
    command: list[str],
) -> list[str]:
    executable, mode, target, *arguments = command

    if mode not in ("-m", "-c"):
        raise ValueError(
            "Expected a Python module or code command"
        )

    project_root = str(
        Path(__file__).resolve().parents[1]
    )

    bootstrap = (
        "import sys; "
        f"sys.path.insert(0, {project_root!r}); "
        "from tests.registry_process_isolation "
        "import run_isolated_python_child; "
        "run_isolated_python_child()"
    )

    return [
        executable,
        "-c",
        bootstrap,
        str(isolated_registry_root()),
        mode,
        target,
        *arguments,
    ]


def wrap_live_runtime_spawn(original):
    """Preserve the launcher while isolating its Python child."""
    def spawn(cmd, cwd, env):
        return original(
            isolated_python_command(cmd),
            cwd,
            env,
        )

    return spawn


def install_live_child_registry_isolation() -> None:
    from contextor.core.live_state import runtime

    runtime._spawn_runtime_subprocess = (
        wrap_live_runtime_spawn(
            runtime._spawn_runtime_subprocess
        )
    )
