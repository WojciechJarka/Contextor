"""Explicit registry authority for test-owned Python children."""

import json
import os
import subprocess
import sys
from multiprocessing import get_context
from pathlib import Path

import pytest

from contextor.core import repository_storage
from contextor.core.repository_identity import ensure_repository_identity
from tests.registry_process_isolation import (
    install_child_registry_isolation,
    isolated_python_command,
    isolated_registry_process,
    isolated_registry_root,
)


def _spawn_observer(repo, queue):
    from contextor.core.repository_identity import ensure_repository_identity
    from contextor.core.repository_storage import repository_registry_root

    identity, _ = ensure_repository_identity(Path(repo))
    queue.put((str(repository_registry_root()), identity.repo_id))


def _spawn_failure():
    raise RuntimeError("worker failure preserved")


def _run_code(code, *arguments):
    return subprocess.run(
        isolated_python_command([sys.executable, "-c", code, *arguments]),
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )


def test_missing_override_refuses(monkeypatch):
    monkeypatch.delenv("CONTEXTOR_REGISTRY_DIR")
    with pytest.raises(RuntimeError, match="isolation is missing"):
        isolated_registry_root()


def test_relative_child_root_refuses_without_changing_resolver(monkeypatch):
    original = repository_storage._resolve_repository_registry_root
    with pytest.raises(RuntimeError, match="absolute path"):
        install_child_registry_isolation("relative-registry")
    assert repository_storage._resolve_repository_registry_root is original


def test_installation_does_not_create_registry(monkeypatch, tmp_path):
    root = tmp_path / "absent-registry"
    original = repository_storage._resolve_repository_registry_root
    try:
        install_child_registry_isolation(root)
        assert repository_storage.repository_registry_root() == root
        assert not root.exists()
    finally:
        monkeypatch.setattr(repository_storage, "_resolve_repository_registry_root", original)


def test_autouse_isolation_selects_per_test_root(tmp_path):
    assert isolated_registry_root() == (tmp_path / "registries").resolve()


def test_python_code_child_keeps_root_and_argv(tmp_path):
    code = (
        "import json,sys; from contextor.core.repository_storage "
        "import repository_registry_root; "
        "print(json.dumps([str(repository_registry_root()), sys.argv]))"
    )
    child = _run_code(code, "one", "two")
    assert child.returncode == 0, child.stderr
    assert json.loads(child.stdout) == [
        str(isolated_registry_root()), ["-c", "one", "two"]
    ]


def test_python_module_child_keeps_root_and_argv():
    child = subprocess.run(
        isolated_python_command([
            sys.executable,
            "-m",
            "tests.test_registry_process_isolation",
            "argument",
        ]),
        text=True,
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert child.returncode == 0, child.stderr
    root, argv = json.loads(child.stdout)
    assert root == str(isolated_registry_root())
    assert argv[-1] == "argument"
    assert argv[0].endswith("test_registry_process_isolation.py")


def test_nested_code_parent_and_module_grandchild_share_root():
    code = (
        "import json,subprocess,sys; "
        "from contextor.core.repository_storage import repository_registry_root; "
        "from tests.registry_process_isolation import isolated_python_command; "
        "command=isolated_python_command([sys.executable,'-m',"
        "'tests.test_registry_process_isolation','grandchild']); "
        "child=subprocess.run(command,text=True,capture_output=True,check=True); "
        "print(json.dumps([str(repository_registry_root()),json.loads(child.stdout)]))"
    )
    child = _run_code(code)
    assert child.returncode == 0, child.stderr
    child_root, (grandchild_root, argv) = json.loads(child.stdout)
    assert child_root == grandchild_root == str(isolated_registry_root())
    assert argv[-1] == "grandchild"


def test_child_reads_existing_identity_and_writes_new_identity(tmp_path):
    first = tmp_path / "existing-repo"
    second = tmp_path / "new-repo"
    first.mkdir()
    second.mkdir()
    identity, _ = ensure_repository_identity(first)
    code = (
        "import json,sys; from pathlib import Path; "
        "from contextor.core.repository_identity import ensure_repository_identity; "
        "a,_=ensure_repository_identity(Path(sys.argv[1])); "
        "b,_=ensure_repository_identity(Path(sys.argv[2])); "
        "print(json.dumps([a.repo_id,b.repo_id]))"
    )
    child = _run_code(code, str(first), str(second))
    assert child.returncode == 0, child.stderr
    old_id, new_id = json.loads(child.stdout)
    assert old_id == identity.repo_id
    assert ensure_repository_identity(second)[0].repo_id == new_id


def test_spawn_child_uses_same_registry_and_identity(tmp_path):
    repo = tmp_path / "spawn-repo"
    repo.mkdir()
    identity, _ = ensure_repository_identity(repo)
    context = get_context("spawn")
    queue = context.Queue()
    process = isolated_registry_process(
        context, target=_spawn_observer, args=(str(repo), queue)
    )
    process.start()
    try:
        assert queue.get(timeout=15) == (str(isolated_registry_root()), identity.repo_id)
        process.join(timeout=15)
        assert process.exitcode == 0
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)
        process.close()


def test_spawn_worker_exception_keeps_failure_exit_code():
    context = get_context("spawn")
    process = isolated_registry_process(context, target=_spawn_failure)
    process.start()
    try:
        process.join(timeout=15)
        assert process.exitcode != 0
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)
        process.close()


def test_code_child_exit_code_is_preserved():
    child = _run_code("import sys; sys.exit(23)")
    assert child.returncode == 23


def test_child_runtime_storage_uses_test_overrides(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    state = tmp_path / "state"
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache))
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(state))
    child = _run_code(
        "import json; "
        "from contextor.core.paths import app_cache_dir, runtime_logs_dir; "
        "from contextor.mcp_backend_state import backend_state_dir; "
        "print(json.dumps([str(app_cache_dir()), str(runtime_logs_dir()), "
        "str(backend_state_dir())]))"
    )
    assert child.returncode == 0, child.stderr
    assert json.loads(child.stdout) == [
        str(cache), str(state / "logs"), str(state / "mcp_backend")
    ]


def test_repo_cache_identity_path_preserved(tmp_path):
    from contextor.core.paths import app_cache_dir, repo_cache_dir

    repo = tmp_path / "repo"
    repo.mkdir()
    identity, _ = ensure_repository_identity(repo)
    assert repo_cache_dir(repo) == app_cache_dir() / "repositories" / identity.repo_id


if __name__ == "__main__":
    print(json.dumps([
        str(repository_storage.repository_registry_root()), sys.argv
    ]))
