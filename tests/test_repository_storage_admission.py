import os

import pytest

from contextor.core import repository_storage
from contextor.core import repository_identity
from contextor.core import registry_process_admission
from contextor.core import registry_admission
from contextor.core import registry_migration
from contextor.core.registry_admission import (
    RegistryAdmissionUnavailableError,
)
from contextor.core.registry_migration_inventory import (
    RegistryMigrationError,
)
from tests.test_registry_storage_authority import (
    isolate_registry_process_admission,
)


def _initialize_registry():
    return registry_migration.initialize_empty_registry_storage(
        confirm_no_legacy_payload=True
    )


_WINDOWS_ONLY = pytest.mark.skipif(
    os.name != "nt",
    reason="Requires Windows admission integration",
)


@_WINDOWS_ONLY
def test_provider_acquires_before_resolution(
    monkeypatch,
    tmp_path,
):
    events = []
    expected = tmp_path / "registry"

    def ensure():
        events.append("admission")
        return expected

    def configured():
        events.append("configuration")
        return None

    monkeypatch.setattr(
        registry_process_admission,
        "ensure_process_registry_admission",
        ensure,
    )

    monkeypatch.setattr(
        repository_storage,
        "_configured_registry_root",
        configured,
    )

    assert (
        repository_storage.repository_registry_root()
        == expected
    )

    assert events == [
        "admission",
        "configuration",
    ]


@_WINDOWS_ONLY
def test_failed_admission_prevents_resolution(
    monkeypatch,
):
    error = RegistryAdmissionUnavailableError(
        "Migration is active"
    )

    def ensure():
        raise error

    def unexpected_resolution():
        pytest.fail(
            "Root resolved after admission failure"
        )

    monkeypatch.setattr(
        registry_process_admission,
        "ensure_process_registry_admission",
        ensure,
    )

    monkeypatch.setattr(
        repository_storage,
        "_configured_registry_root",
        unexpected_resolution,
    )

    with pytest.raises(
        RegistryAdmissionUnavailableError
    ) as exc_info:
        repository_storage.repository_registry_root()

    assert exc_info.value is error


def test_migration_source_resolution_does_not_acquire_admission(
    monkeypatch,
    tmp_path,
):
    expected = tmp_path / "registry"

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(expected),
    )

    def unexpected_admission():
        pytest.fail(
            "Location-only resolution acquired admission"
        )

    monkeypatch.setattr(
        registry_process_admission,
        "ensure_process_registry_admission",
        unexpected_admission,
    )

    assert (
        repository_storage
        ._registry_root_before_resolution()
        == expected.absolute()
    )

    assert not expected.exists()


@_WINDOWS_ONLY
def test_windows_provider_rejects_authority_switch(
    monkeypatch,
    tmp_path,
):
    destination = _initialize_registry()

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(destination),
    )

    assert (
        repository_storage.repository_registry_root()
        == destination
    )

    other = tmp_path / "other-registry"
    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(other),
    )

    with pytest.raises(
        RegistryMigrationError,
        match="override conflicts",
    ):
        repository_storage.repository_registry_root()

    assert not other.exists()

    monkeypatch.delenv("CONTEXTOR_REGISTRY_DIR")
    assert (
        repository_storage.repository_registry_root()
        == destination
    )


@pytest.mark.skipif(os.name == "nt", reason="Non-Windows resolver contract")
def test_non_windows_provider_preserves_dynamic_configuration(monkeypatch, tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(first))
    assert repository_storage.repository_registry_root() == first.resolve()
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(second))
    assert repository_storage.repository_registry_root() == second.resolve()
    assert not first.exists()
    assert not second.exists()


def test_resolver_preserves_default_location(
    monkeypatch, tmp_path,
):
    monkeypatch.delenv(
        "CONTEXTOR_REGISTRY_DIR",
        raising=False,
    )

    if os.name == "nt":
        expected = _initialize_registry()
    else:
        expected = (
            repository_storage
            ._legacy_installation_registry_path()
        )

    assert (
        repository_storage
        ._resolve_repository_registry_root()
        == expected
    )


def test_identity_creation_resolves_root_once(
    monkeypatch,
    tmp_path,
):
    repo = tmp_path / "repository"
    repo.mkdir()

    first = tmp_path / "first"
    second = tmp_path / "second"

    calls = []

    def resolve():
        calls.append("resolve")

        if len(calls) == 1:
            return first

        return second

    monkeypatch.setattr(
        repository_identity,
        "_central_root",
        resolve,
    )

    identity, directory = (
        repository_identity.ensure_repository_identity(
            repo
        )
    )

    assert calls == ["resolve"]
    assert directory.parent == first
    assert (directory / "repo.meta.json").is_file()
    assert identity.root_path == str(repo.resolve())
    assert not second.exists()


def test_existing_identity_lookup_uses_selected_root(
    monkeypatch,
    tmp_path,
):
    repo = tmp_path / "repository"
    repo.mkdir()

    first = tmp_path / "first"
    second = tmp_path / "second"

    monkeypatch.setattr(
        repository_identity,
        "_central_root",
        lambda: first,
    )

    original_identity, original_directory = (
        repository_identity.ensure_repository_identity(
            repo
        )
    )

    monkeypatch.setattr(
        repository_identity,
        "_central_root",
        lambda: second,
    )

    other_identity, other_directory = (
        repository_identity.ensure_repository_identity(
            repo
        )
    )

    assert original_identity != other_identity
    assert original_directory != other_directory

    calls = []

    def resolve():
        calls.append("resolve")

        if len(calls) == 1:
            return first

        return second

    monkeypatch.setattr(
        repository_identity,
        "_central_root",
        resolve,
    )

    identity, directory = (
        repository_identity.ensure_repository_identity(
            repo
        )
    )

    assert calls == ["resolve"]
    assert identity == original_identity
    assert directory == original_directory


@_WINDOWS_ONLY
def test_real_process_owner_protects_provider(
    isolate_registry_process_admission,
):
    _, owner = isolate_registry_process_admission
    registry_directory = _initialize_registry()

    try:
        assert (
            repository_storage.repository_registry_root()
            == registry_directory
        )

        with pytest.raises(
            RegistryAdmissionUnavailableError
        ):
            with registry_admission.registry_migration_admission():
                pytest.fail(
                    "Migration admitted during runtime"
                )

        assert (
            repository_storage.repository_registry_root()
            == registry_directory
        )

        assert registry_directory.is_dir()
        assert not any(registry_directory.iterdir())

    finally:
        owner._close_at_exit()

    with registry_admission.registry_migration_admission():
        pass


@_WINDOWS_ONLY
def test_exclusive_blocks_identity_creation(
    isolate_registry_process_admission,
    tmp_path,
):
    _, owner = isolate_registry_process_admission
    registry_directory = _initialize_registry()

    repo = tmp_path / "repository"
    repo.mkdir()

    try:
        with registry_admission.registry_migration_admission():
            with pytest.raises(
                RegistryAdmissionUnavailableError
            ):
                repository_identity.ensure_repository_identity(
                    repo
                )

            assert not any(registry_directory.iterdir())

        identity, directory = (
            repository_identity.ensure_repository_identity(
                repo
            )
        )

        assert identity.root_path == str(repo.resolve())
        assert directory.parent == registry_directory
        assert (directory / "repo.meta.json").is_file()

    finally:
        owner._close_at_exit()


def test_migration_path_preserves_parent_components(
    monkeypatch,
    tmp_path,
):
    configured = (
        tmp_path
        / "directory"
        / ".."
        / "registry"
    )

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(configured),
    )

    migration_path = (
        repository_storage
        ._registry_root_before_resolution()
    )

    assert migration_path.is_absolute()
    assert ".." in migration_path.parts


def test_migration_default_preserves_lexical_location(
    monkeypatch, tmp_path,
):
    monkeypatch.delenv(
        "CONTEXTOR_REGISTRY_DIR",
        raising=False,
    )

    if os.name == "nt":
        expected = tmp_path / "private-registry"
        monkeypatch.setattr(
            repository_storage,
            "_default_windows_registry_path",
            lambda: expected,
        )
        monkeypatch.setattr(
            repository_storage,
            "_assert_legacy_registry_reset",
            lambda: None,
        )
    else:
        expected = (
            repository_storage
            ._legacy_installation_registry_path()
        )

    assert (
        repository_storage
        ._registry_root_before_resolution()
        == expected
    )


def test_migration_relative_override_becomes_absolute(
    monkeypatch,
    tmp_path,
):
    monkeypatch.chdir(tmp_path)

    configured = "relative-registry"

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        configured,
    )

    assert (
        repository_storage
        ._registry_root_before_resolution()
        == tmp_path / configured
    )
