import hashlib
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from contextor.core import repository_identity
from contextor.core.paths import (
    atomic_write,
    current_report_dir,
    new_report_run_id,
    output_dir,
    report_scope_dir,
    repository_output_dir,
    report_io_path,
    snapshot_report_dir,
)
from contextor.core.repository_identity import (
    RepositoryIdentityError,
    ensure_repository_identity,
    registry_meta_path,
)


def _registered_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    ensure_repository_identity(path)
    return path.resolve()


def test_repository_output_uses_existing_identity_namespace(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    meta = registry_meta_path(root)
    assert meta is not None
    actual = repository_output_dir(root)
    assert actual == output_dir() / "repositories" / meta.parent.name
    assert not actual.exists()


def test_same_basename_repositories_are_isolated(isolated_dirs):
    first = _registered_repo(isolated_dirs / "first" / "same")
    second = _registered_repo(isolated_dirs / "second" / "same")
    assert first.name == second.name
    assert repository_output_dir(first) != repository_output_dir(second)
    assert current_report_dir(first) != current_report_dir(second)
    run_id = new_report_run_id()
    assert snapshot_report_dir(first, run_id) != snapshot_report_dir(second, run_id)


def test_equal_repo_ids_with_different_registry_names(isolated_dirs, monkeypatch):
    monkeypatch.setattr(
        repository_identity,
        "uuid",
        SimpleNamespace(uuid4=lambda: SimpleNamespace(hex="12345678123456781234567812345678")),
    )
    first = _registered_repo(isolated_dirs / "first")
    second = _registered_repo(isolated_dirs / "second")
    first_identity = repository_identity.require_repository_identity(first)
    second_identity = repository_identity.require_repository_identity(second)
    assert first_identity.repo_id == second_identity.repo_id
    assert repository_output_dir(first) != repository_output_dir(second)


def test_layer_basename_collision_isolated(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    first = root / "pkg" / "a" / "core"
    second = root / "pkg" / "b" / "core"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    assert first.name == second.name
    first_scope = report_scope_dir(root, "layer", first)
    second_scope = report_scope_dir(root, "layer", second)
    assert first_scope != second_scope
    assert first_scope == report_scope_dir(root, "layer", "pkg/a/core")
    expected_digest = hashlib.sha256(b"pkg/a/core").hexdigest()
    assert first_scope.name == expected_digest


def test_single_file_dotted_slug_collision_isolated(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    first = root / "a.b" / "c.py"
    second = root / "a" / "b.c.py"
    for target in (first, second):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("value = 1\n", encoding="utf-8")
    assert ".".join(first.relative_to(root).with_suffix("").parts) == ".".join(
        second.relative_to(root).with_suffix("").parts
    )
    assert report_scope_dir(root, "single_file", first) != report_scope_dir(root, "single_file", second)


def test_file_extension_is_part_of_scope_identity(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    assert report_scope_dir(root, "single_file", "module.py") != report_scope_dir(
        root, "single_file", "module.pyi"
    )


def test_manual_and_automatic_layers_are_isolated(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    target = root / "core"
    target.mkdir()
    assert report_scope_dir(root, "layer", target) != report_scope_dir(root, "automatic_layer", target)


def test_full_and_root_layer_are_isolated(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    assert report_scope_dir(root) != report_scope_dir(root, "layer", root)


def test_distinct_snapshot_run_ids(isolated_dirs):
    root = _registered_repo(isolated_dirs / "repo")
    first = new_report_run_id()
    second = new_report_run_id()
    assert first != second
    first_path = snapshot_report_dir(root, first)
    second_path = snapshot_report_dir(root, second)
    assert first_path != second_path
    assert first_path == report_scope_dir(root) / "snapshots" / first
    assert second_path == report_scope_dir(root) / "snapshots" / second
    assert current_report_dir(root) not in (first_path, second_path)


def test_unregistered_lookup_does_not_create_identity(isolated_dirs):
    root = isolated_dirs / "unregistered"
    root.mkdir()
    assert registry_meta_path(root) is None
    with pytest.raises(RepositoryIdentityError):
        repository_output_dir(root)
    with pytest.raises(RepositoryIdentityError):
        current_report_dir(root)
    assert registry_meta_path(root) is None
    assert not output_dir().exists()


@pytest.mark.parametrize("scope", ["layer", "automatic_layer", "single_file"])
def test_scope_rejects_external_target(isolated_dirs, scope):
    root = _registered_repo(isolated_dirs / "repo")
    outside = isolated_dirs / "outside"
    outside.mkdir()
    with pytest.raises(ValueError, match="outside the repository"):
        report_scope_dir(root, scope, outside)
    with pytest.raises(ValueError, match="outside the repository"):
        report_scope_dir(root, scope, "../outside")


@pytest.mark.parametrize(
    "scope,target",
    [
        ("full", "core"),
        ("layer", None),
        ("automatic_layer", None),
        ("single_file", None),
        ("single_file", "."),
        ("unknown", "core"),
    ],
)
def test_invalid_scope_arguments(isolated_dirs, scope, target):
    root = _registered_repo(isolated_dirs / "repo")
    with pytest.raises(ValueError):
        report_scope_dir(root, scope, target)


@pytest.mark.parametrize(
    "run_id",
    ["", ".", "..", "../snapshot", "a" * 31, "a" * 33, "g" * 32, "A" * 32, None],
)
def test_invalid_snapshot_run_id(isolated_dirs, run_id):
    root = _registered_repo(isolated_dirs / "repo")
    with pytest.raises(ValueError, match="Invalid report run identity"):
        snapshot_report_dir(root, run_id)


def test_explicit_output_base_and_default_override(isolated_dirs, monkeypatch):
    root = _registered_repo(isolated_dirs / "repo")
    default_base = isolated_dirs / "custom_reports"
    explicit_base = isolated_dirs / "explicit_reports"
    monkeypatch.setenv("CONTEXTOR_OUTPUT_DIR", str(default_base))
    namespace = registry_meta_path(root).parent.name
    assert repository_output_dir(root) == default_base / "repositories" / namespace
    assert repository_output_dir(root, base=explicit_base) == explicit_base / "repositories" / namespace
    assert not default_base.exists()
    assert not explicit_base.exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows path syntax")
@pytest.mark.parametrize("original,expected", [
    ("C:\\reports\\summary.json", "\\\\?\\C:\\reports\\summary.json"),
    ("\\\\server\\share\\reports\\summary.json", "\\\\?\\UNC\\server\\share\\reports\\summary.json"),
    ("\\\\?\\C:\\reports\\summary.json", "\\\\?\\C:\\reports\\summary.json"),
    ("\\\\?\\UNC\\server\\share\\summary.json", "\\\\?\\UNC\\server\\share\\summary.json"),
    ("C:\\reports\\nested\\..\\summary.json", "\\\\?\\C:\\reports\\summary.json"),
])
def test_windows_report_io_path(original, expected):
    adapted = report_io_path(original)
    assert str(adapted) == expected
    assert report_io_path(adapted) == adapted


@pytest.mark.skipif(os.name == "nt", reason="Non-Windows path syntax")
def test_non_windows_report_io_path(tmp_path):
    target = tmp_path / "summary.json"
    assert report_io_path(target) == target


def test_report_io_path_supports_real_long_atomic_write(tmp_path):
    import shutil
    base = tmp_path / "long_report_io"
    logical = base / ("a" * 100) / ("b" * 100) / ("c" * 100) / "summary.json"
    assert len(str(logical)) > 260
    target = report_io_path(logical)
    try:
        atomic_write(target, b'{"value":1}')
        assert target.is_file()
        assert target.read_bytes() == b'{"value":1}'
        atomic_write(target, b'{"value":2}')
        assert target.read_bytes() == b'{"value":2}'
        assert not target.with_name(target.name + ".tmp").exists()
    finally:
        io_base = report_io_path(base)
        if io_base.exists():
            shutil.rmtree(io_base)
