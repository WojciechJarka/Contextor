import os

import pytest

from contextor.core import repository_storage
from contextor.core import repository_identity
from contextor.core import registry_process_admission
from contextor.core.registry_admission import (
    RegistryAdmissionUnavailableError,
)


@pytest.fixture(autouse=True)
def isolate_registry_process_admission(
    tmp_path,
    monkeypatch,
):
    """Exercise admission with an isolated process owner."""

    from contextor.core import registry_admission

    directory = tmp_path / "isolated-provider-admission"
    directory.mkdir()

    monkeypatch.setattr(
        registry_admission,
        "provision_registry_admission_directory",
        lambda: directory,
    )

    owner = (
        registry_process_admission
        ._ProcessRegistryAdmission()
    )

    monkeypatch.setattr(
        registry_process_admission,
        "_process_admission",
        owner,
    )

    monkeypatch.setattr(
        repository_storage,
        "_published_registry_root",
        lambda: None,
    )

    try:
        yield
    finally:
        owner._close_at_exit()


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

    def resolve():
        events.append("resolve")
        return expected

    monkeypatch.setattr(
        registry_process_admission,
        "ensure_process_registry_admission",
        ensure,
    )

    monkeypatch.setattr(
        repository_storage,
        "_resolve_repository_registry_root",
        resolve,
    )

    assert (
        repository_storage.repository_registry_root()
        == expected
    )

    assert events == [
        "admission",
        "resolve",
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
        "_resolve_repository_registry_root",
        unexpected_resolution,
    )

    with pytest.raises(
        RegistryAdmissionUnavailableError
    ) as exc_info:
        repository_storage.repository_registry_root()

    assert exc_info.value is error


def test_private_resolver_does_not_acquire_admission(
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
        ._resolve_repository_registry_root()
        == expected.resolve()
    )

    assert not expected.exists()


def test_provider_preserves_dynamic_configuration(
    monkeypatch,
    tmp_path,
):
    first = tmp_path / "first"
    second = tmp_path / "second"

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(first),
    )

    assert (
        repository_storage.repository_registry_root()
        == first.resolve()
    )

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(second),
    )

    assert (
        repository_storage.repository_registry_root()
        == second.resolve()
    )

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
        expected = tmp_path / "private-registry"
        monkeypatch.setattr(
            repository_storage,
            "_ensure_default_windows_registry_root",
            lambda: expected,
        )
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

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(first),
    )

    original_identity, original_directory = (
        repository_identity.ensure_repository_identity(
            repo
        )
    )

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(second),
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
    monkeypatch,
    tmp_path,
):
    from contextor.core import registry_admission

    admission_directory = tmp_path / "admission"
    admission_directory.mkdir()

    registry_directory = tmp_path / "registry"

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(registry_directory),
    )

    monkeypatch.setattr(
        registry_admission,
        "provision_registry_admission_directory",
        lambda: admission_directory,
    )

    owner = (
        registry_process_admission
        ._ProcessRegistryAdmission()
    )

    monkeypatch.setattr(
        registry_process_admission,
        "ensure_process_registry_admission",
        owner.ensure,
    )

    try:
        assert (
            repository_storage.repository_registry_root()
            == registry_directory.resolve()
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
            == registry_directory.resolve()
        )

        assert not registry_directory.exists()

    finally:
        owner._close_at_exit()

    with registry_admission.registry_migration_admission():
        pass


@_WINDOWS_ONLY
def test_exclusive_blocks_identity_creation(
    monkeypatch,
    tmp_path,
):
    from contextor.core import registry_admission

    admission_directory = tmp_path / "admission"
    admission_directory.mkdir()

    registry_directory = tmp_path / "registry"

    repo = tmp_path / "repository"
    repo.mkdir()

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(registry_directory),
    )

    monkeypatch.setattr(
        registry_admission,
        "provision_registry_admission_directory",
        lambda: admission_directory,
    )

    owner = (
        registry_process_admission
        ._ProcessRegistryAdmission()
    )

    monkeypatch.setattr(
        registry_process_admission,
        "ensure_process_registry_admission",
        owner.ensure,
    )

    try:
        with registry_admission.registry_migration_admission():
            with pytest.raises(
                RegistryAdmissionUnavailableError
            ):
                repository_identity.ensure_repository_identity(
                    repo
                )

            assert not registry_directory.exists()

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

    runtime_path = (
        repository_storage
        ._resolve_repository_registry_root()
    )

    assert migration_path.is_absolute()
    assert ".." in migration_path.parts
    assert runtime_path == configured.resolve()
    assert ".." not in runtime_path.parts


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

    assert (
        repository_storage
        ._resolve_repository_registry_root()
        == (tmp_path / configured).resolve()
    )
