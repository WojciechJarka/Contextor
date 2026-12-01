"""
Path resolution and the per-file cache.
"""

from pathlib import Path

from contextor.core.analysis.cache_manager import CacheManager
from contextor.core.paths import (
    legacy_repo_cache_dir,
    output_dir,
    prune_orphaned_repository_caches,
    prune_superseded_legacy_repo_caches,
    prune_startup_caches,
    repo_cache_dir,
    repo_key,
)
from contextor.core.reporting_engine.persistent_registry import (
    PersistentIdentityRegistry,
)

import pytest

pytestmark = pytest.mark.live


def test_repo_key_distinguishes_same_named_repositories(tmp_path):
    first = tmp_path / "work" / "api"
    second = tmp_path / "private" / "api"

    first.mkdir(parents=True)
    second.mkdir(parents=True)

    assert repo_key(first) != repo_key(second)


def test_repo_cache_lives_outside_the_analyzed_repository(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))

    repo = tmp_path / "repo"
    repo.mkdir()

    cache_dir = repo_cache_dir(repo)

    assert repo.resolve() not in cache_dir.resolve().parents


def test_registered_repo_cache_is_keyed_by_durable_repo_id(tmp_path, monkeypatch):
    cache_root = tmp_path / "cache"
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache_root))
    repo = tmp_path / "repo"
    repo.mkdir()

    legacy = legacy_repo_cache_dir(repo)
    registry = PersistentIdentityRegistry(str(repo))

    assert repo_cache_dir(repo) == cache_root / "repositories" / registry.repo_id
    assert repo_cache_dir(repo) != legacy


def test_repository_caches_are_preserved_without_deletion_authority(
    tmp_path, monkeypatch
):
    cache_root = tmp_path / "cache"
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache_root))

    repo = tmp_path / "repo"
    repo.mkdir()
    registry = PersistentIdentityRegistry(str(repo))

    repositories = cache_root / "repositories"
    valid = repositories / registry.repo_id
    orphan = repositories / "ctx_orphaned"
    unrelated = repositories / "legacy-path-cache"

    for directory in (valid, orphan, unrelated):
        directory.mkdir(parents=True)
        (directory / "marker.txt").write_text(
            "preserve", encoding="utf-8"
        )

    result = prune_orphaned_repository_caches()

    assert result == {"removed": [], "errors": []}
    assert all(
        (directory / "marker.txt").read_text(
            encoding="utf-8"
        ) == "preserve"
        for directory in (valid, orphan, unrelated)
    )


def test_startup_preserves_repo_id_cache_when_registry_is_empty(
    tmp_path, monkeypatch
):
    cache_root = tmp_path / "cache"
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(cache_root))
    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(tmp_path / "empty-registry"),
    )

    repositories = cache_root / "repositories"
    committed = repositories / "ctx_existing"
    committed.mkdir(parents=True)

    metadata = committed / "engine_state.meta.json"
    metadata.write_text(
        '{"state_id":"existing"}',
        encoding="utf-8",
    )

    result = prune_startup_caches()

    assert result["orphaned_repository_caches"] == {
        "removed": [],
        "errors": [],
    }
    assert metadata.read_text(encoding="utf-8") == (
        '{"state_id":"existing"}'
    )


def test_startup_preserves_cache_without_deletion_authority(
    tmp_path, monkeypatch
):
    cache_root = tmp_path / "cache"

    monkeypatch.setenv(
        "CONTEXTOR_CACHE_DIR",
        str(cache_root),
    )
    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(tmp_path / "registry"),
    )

    repo = tmp_path / "test_repo"
    repo.mkdir()

    registry = PersistentIdentityRegistry(str(repo))

    legacy = legacy_repo_cache_dir(repo)
    legacy.mkdir(parents=True)

    legacy_marker = legacy / "important.json"
    legacy_marker.write_bytes(b"preserve")

    current = (
        cache_root
        / "repositories"
        / registry.repo_id
    )
    current.mkdir(parents=True)

    # Metadata existence is not proof of a valid
    # committed generation.
    (current / "engine_state.meta.json").write_bytes(
        b"{}"
    )

    current_marker = current / "important.json"
    current_marker.write_bytes(b"preserve")

    result = prune_startup_caches()

    assert result == {
        "orphaned_repository_caches": {
            "removed": [],
            "errors": [],
        },
        "superseded_legacy_repo_caches": {
            "removed": [],
            "errors": [],
        },
        "test_cache_entries": {
            "removed": [],
            "errors": [],
        },
    }

    assert legacy_marker.read_bytes() == b"preserve"
    assert current_marker.read_bytes() == b"preserve"


def test_startup_does_not_invoke_unsafe_cleanup(
    monkeypatch,
):
    from contextor.core import paths

    def unexpected_cleanup():
        pytest.fail(
            "Unsafe destructive cleanup invoked at startup"
        )

    monkeypatch.setattr(
        paths,
        "prune_superseded_legacy_repo_caches",
        unexpected_cleanup,
    )
    monkeypatch.setattr(
        paths,
        "prune_test_cache_entries",
        unexpected_cleanup,
    )

    result = paths.prune_startup_caches()

    assert result["superseded_legacy_repo_caches"] == {
        "removed": [],
        "errors": [],
    }
    assert result["test_cache_entries"] == {
        "removed": [],
        "errors": [],
    }


def test_legacy_cache_is_preserved_without_verified_handoff(
    tmp_path, monkeypatch
):
    cache_root = tmp_path / "cache"
    monkeypatch.setenv(
        "CONTEXTOR_CACHE_DIR",
        str(cache_root),
    )

    repo = tmp_path / "repository"
    repo.mkdir()

    registry = PersistentIdentityRegistry(str(repo))

    legacy = legacy_repo_cache_dir(repo)
    legacy.mkdir(parents=True)
    marker = legacy / "important.json"
    marker.write_bytes(b"preserve")

    current = cache_root / "repositories" / registry.repo_id
    current.mkdir(parents=True)

    (current / "engine_state.meta.json").write_bytes(b"{}")

    result = prune_superseded_legacy_repo_caches()

    assert result == {"removed": [], "errors": []}
    assert marker.read_bytes() == b"preserve"


def test_direct_test_cache_cleanup_preserves_real_repositories(
    tmp_path, monkeypatch
):
    from contextor.core.paths import prune_test_cache_entries

    cache_root = tmp_path / "cache"
    monkeypatch.setenv(
        "CONTEXTOR_CACHE_DIR",
        str(cache_root),
    )

    repo = tmp_path / "test_repo"
    repo.mkdir()

    legacy = legacy_repo_cache_dir(repo)
    legacy.mkdir(parents=True)

    marker = legacy / "important.json"
    marker.write_bytes(b"preserve")

    result = prune_test_cache_entries()

    assert result == {"removed": [], "errors": []}
    assert marker.read_bytes() == b"preserve"


def test_cache_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))

    repo = tmp_path / "repo"
    repo.mkdir()

    source = repo / "module.py"
    source.write_text("x = 1\n", encoding="utf-8")

    manager = CacheManager(str(repo))

    assert manager.get(source) is None

    manager.set(source, {"imports": ["os"]})

    assert CacheManager(str(repo)).get(source) == {"imports": ["os"]}


def test_cache_is_invalidated_when_content_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))

    repo = tmp_path / "repo"
    repo.mkdir()

    source = repo / "module.py"
    source.write_text("x = 1\n", encoding="utf-8")

    CacheManager(str(repo)).set(source, {"imports": ["os"]})

    source.write_text("x = 2\n", encoding="utf-8")

    assert CacheManager(str(repo)).get(source) is None


def test_paths_that_flatten_to_the_same_name_do_not_collide(tmp_path, monkeypatch):
    """
    'core/graph.py' and 'core_graph.py' both flattened to
    'core_graph.py.json' under the old separator-substitution scheme.
    """

    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(tmp_path / "cache"))

    repo = tmp_path / "repo"
    (repo / "core").mkdir(parents=True)

    nested = repo / "core" / "graph.py"
    flat = repo / "core_graph.py"

    nested.write_text("a = 1\n", encoding="utf-8")
    flat.write_text("a = 1\n", encoding="utf-8")

    manager = CacheManager(str(repo))

    manager.set(nested, {"id": "nested"})
    manager.set(flat, {"id": "flat"})

    assert manager.get(nested) == {"id": "nested"}
    assert manager.get(flat) == {"id": "flat"}


def test_output_dir_ignores_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTEXTOR_OUTPUT_DIR", str(tmp_path / "reports"))
    monkeypatch.chdir(tmp_path)

    assert output_dir() == (tmp_path / "reports").resolve()


def test_save_json_writes_into_the_output_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTEXTOR_OUTPUT_DIR", str(tmp_path / "reports"))
    monkeypatch.chdir(tmp_path)

    from contextor.core.reporting_engine.formatting import save_json

    save_json({"ok": True}, "output/demo.json")

    written = tmp_path / "reports" / "demo.json"

    assert written.exists()
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize(
    "source",
    ["override", "localappdata", "xdg", "home"],
)
def test_app_cache_dir_returns_resolved_path(
    tmp_path, monkeypatch, source
):
    from contextor.core.paths import app_cache_dir

    for variable in (
        "CONTEXTOR_CACHE_DIR",
        "LOCALAPPDATA",
        "XDG_CACHE_HOME",
    ):
        monkeypatch.delenv(variable, raising=False)

    monkeypatch.chdir(tmp_path)

    base = Path("relative-cache")

    if source == "override":
        monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(base))
        expected = base

    elif source == "localappdata":
        monkeypatch.setenv("LOCALAPPDATA", str(base))
        expected = base / "Contextor/cache"

    elif source == "xdg":
        monkeypatch.setenv("XDG_CACHE_HOME", str(base))
        expected = base / "contextor"

    else:
        home = tmp_path / "home"
        monkeypatch.setattr(Path, "home", lambda: home)
        expected = home / ".cache" / "contextor"

    actual = app_cache_dir()

    assert actual.is_absolute()
    assert actual == expected.resolve()
