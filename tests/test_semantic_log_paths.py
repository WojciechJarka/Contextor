from pathlib import Path

import pytest

from contextor.core import paths
from contextor.core.paths import _resolve_semantic_logs_dir as real_resolver
from contextor.core import semantic_logging as sl


@pytest.fixture
def checkout(tmp_path, monkeypatch, isolated_dirs, suppress_semantic_logging_in_tests):
    root = tmp_path / "tool_checkout"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'contextor'\n", encoding="utf-8")
    monkeypatch.setattr(paths, "package_root", lambda: root)
    monkeypatch.setattr(paths, "_resolve_semantic_logs_dir", real_resolver)
    monkeypatch.delenv(sl.SEMANTIC_LOG_SUPPRESSION_ENV, raising=False)
    return root


@pytest.mark.parametrize("git_file", [False, True])
def test_source_checkout_owns_semantic_logs(checkout, git_file, monkeypatch, tmp_path):
    marker = checkout / ".git"
    if git_file:
        marker.write_text("gitdir: elsewhere\n", encoding="utf-8")
    else:
        marker.mkdir()
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    monkeypatch.chdir(foreign)
    target = checkout / "semantic_logs" / "raw"
    assert paths.semantic_logs_dir() == target
    assert not target.exists()
    assert sl.begin_semantic_log("tool") is None
    assert not target.exists()
    sl.save_sample_limit(1)
    log = sl.begin_semantic_log("tool")
    assert log is not None
    assert not target.exists()
    log.emit("point", value=1)
    assert len(list(target.glob("*.jsonl"))) == 1
    assert list(foreign.iterdir()) == []
    assert paths.runtime_logs_dir() != target


@pytest.mark.parametrize("missing", [".git", "pyproject.toml"])
def test_non_checkout_uses_existing_user_storage(checkout, missing):
    if missing == "pyproject.toml":
        (checkout / "pyproject.toml").unlink()
        (checkout / ".git").mkdir()
    target = paths.runtime_logs_dir() / "semantic"
    assert paths.semantic_logs_dir() == target
    sl.save_sample_limit(1)
    log = sl.begin_semantic_log("tool")
    assert log is not None
    log.emit("point", value=1)
    assert len(list(target.glob("*.jsonl"))) == 1
    assert not (checkout / "semantic_logs").exists()


@pytest.mark.parametrize("redirected", ["parent", "raw"])
@pytest.mark.parametrize("kind", ["is_symlink", "is_junction"])
def test_redirected_checkout_log_path_fails_closed(checkout, monkeypatch, redirected, kind):
    (checkout / ".git").mkdir()
    parent = checkout / "semantic_logs"
    candidate = parent if redirected == "parent" else parent / "raw"
    original = getattr(Path, kind)
    monkeypatch.setattr(Path, kind, lambda self: self == candidate or original(self))
    with pytest.raises(OSError, match="redirected semantic log directory"):
        paths.semantic_logs_dir()
    sl.save_sample_limit(1)
    log = sl.begin_semantic_log("tool")
    assert log is not None
    log.emit("point", value=1)
    assert not log.wants("point")
    assert not parent.exists()
    assert not (paths.runtime_logs_dir() / "semantic").exists()
