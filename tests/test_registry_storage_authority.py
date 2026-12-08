"""Authoritative registry resolution in an isolated Windows storage domain."""

import json
import os

import pytest

from contextor.core import registry_admission as admission
from contextor.core import registry_migration as migration
from contextor.core import registry_migration_routing as routing
from contextor.core import registry_process_admission as process_admission
from contextor.core import registry_storage_transition as transition
from contextor.core import repository_storage
from contextor.core import windows_private_storage as storage
from contextor.core.private_registry_provisioning import provision_private_registry_root
from contextor.core.registry_migration_inventory import RegistryMigrationError
from contextor.core.windows_private_directory import (
    _current_token_user_sid,
    _private_directory_sddl,
)
from tests.test_registry_migration import _create_identity


pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows storage")


@pytest.fixture(autouse=True)
def isolate_registry_process_admission(
    tmp_path, monkeypatch, isolate_central_registry
):
    if os.name != "nt":
        yield tmp_path, None
        return

    import win32security as security

    descriptor = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        _private_directory_sddl(_current_token_user_sid()),
        security.SDDL_REVISION_1,
    )
    security.SetFileSecurity(
        str(tmp_path), security.DACL_SECURITY_INFORMATION, descriptor
    )
    monkeypatch.setattr(transition, "current_windows_user_profile", lambda: tmp_path)
    monkeypatch.setattr(storage, "windows_application_data_directory", lambda: tmp_path)
    monkeypatch.setattr(storage, "_assert_existing_ancestor_acl", lambda _: None)
    monkeypatch.setattr(
        migration, "_default_windows_registry_path",
        lambda: tmp_path / "default-registry",
    )
    monkeypatch.setattr(
        migration, "_legacy_installation_registry_path",
        lambda: tmp_path / "installation-registry",
    )
    monkeypatch.delenv("CONTEXTOR_REGISTRY_DIR", raising=False)
    owner = process_admission._ProcessRegistryAdmission()
    monkeypatch.setattr(process_admission, "_process_admission", owner)
    try:
        yield tmp_path, owner
    finally:
        owner._close_at_exit()


def _initialize():
    return migration.initialize_empty_registry_storage(
        confirm_no_legacy_payload=True
    )


def _coordination():
    return storage.private_storage_path() / transition.REGISTRY_STORAGE_DIRECTORY_NAME


def _routing_file():
    return _coordination() / routing.ROUTING_FILE_NAME


def test_missing_storage_refuses_without_creation(isolate_registry_process_admission):
    profile, owner = isolate_registry_process_admission
    with pytest.raises(RegistryMigrationError):
        repository_storage.repository_registry_root()
    assert owner._stack is None
    assert not (profile / storage.APPLICATION_DIRECTORY_NAME).exists()


def test_missing_routing_refuses_without_legacy_fallback(isolate_registry_process_admission):
    _, owner = isolate_registry_process_admission
    with transition.registry_storage_transition_admission(initialize_empty=True):
        pass
    with pytest.raises(RegistryMigrationError, match="not published"):
        repository_storage.repository_registry_root()
    assert owner._stack is None
    with admission.registry_migration_admission():
        pass


def test_corrupt_routing_refuses_and_releases_admission(isolate_registry_process_admission):
    _, owner = isolate_registry_process_admission
    with transition.registry_storage_transition_admission(initialize_empty=True):
        _routing_file().write_bytes(b"not JSON")
    with pytest.raises(RegistryMigrationError):
        repository_storage.repository_registry_root()
    assert owner._stack is None
    with admission.registry_migration_admission():
        pass


def test_routing_without_retirement_refuses(isolate_registry_process_admission):
    _, owner = isolate_registry_process_admission
    with transition.registry_storage_transition_admission(initialize_empty=True) as (_, directory):
        generation = routing._new_registry_generation_name()
        provision_private_registry_root(directory / generation)
        routing._publish_registry_root(directory, generation)
    with pytest.raises(RegistryMigrationError, match="not retired"):
        repository_storage.repository_registry_root()
    assert owner._stack is None


def test_retirement_without_routing_refuses(isolate_registry_process_admission):
    _, owner = isolate_registry_process_admission
    with transition.registry_storage_transition_admission(initialize_empty=True) as (legacy, _):
        transition._publish_legacy_retirement(legacy, None)
    with pytest.raises(RegistryMigrationError, match="not published"):
        repository_storage.repository_registry_root()
    assert owner._stack is None


def test_initialized_root_is_authoritative(isolate_registry_process_admission):
    _, owner = isolate_registry_process_admission
    destination = _initialize()
    assert repository_storage.repository_registry_root() == destination
    assert owner.ensure() == destination
    assert owner._root == destination


def test_migrated_root_is_authoritative_and_legacy_is_not_reopened(
    isolate_registry_process_admission, monkeypatch
):
    profile, _ = isolate_registry_process_admission
    source = profile / "source"
    source.mkdir()
    _create_identity(source, profile / "analyzed-repository")
    with transition.registry_storage_transition_admission(initialize_empty=True):
        pass
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(source))
    destination = migration.migrate_registry_offline(
        accept_unverified_legacy_payload=True
    )
    monkeypatch.delenv("CONTEXTOR_REGISTRY_DIR")
    assert repository_storage.repository_registry_root() == destination
    assert destination != source
    assert source.is_dir()


@pytest.mark.parametrize("override", ("other", "relative", "traversal"))
def test_conflicting_override_refuses(
    isolate_registry_process_admission, monkeypatch, override
):
    destination = _initialize()
    if override == "other":
        value = str(destination.parent / "other")
    elif override == "relative":
        value = "relative-registry"
    else:
        value = str(destination.parent / ".." / destination.parent.name / destination.name)
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", value)
    with pytest.raises(RegistryMigrationError, match="override conflicts"):
        repository_storage.repository_registry_root()


def test_matching_override_is_accepted_then_change_refused(
    isolate_registry_process_admission, monkeypatch
):
    destination = _initialize()
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(destination))
    assert repository_storage.repository_registry_root() == destination
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(destination.parent / "other"))
    with pytest.raises(RegistryMigrationError, match="override conflicts"):
        repository_storage.repository_registry_root()


def test_routing_change_during_admission_refuses_instead_of_switching(
    isolate_registry_process_admission
):
    _, owner = isolate_registry_process_admission
    first = _initialize()
    second_name = routing._new_registry_generation_name()
    second = provision_private_registry_root(_coordination() / second_name)
    assert owner.ensure() == first
    _routing_file().write_text(json.dumps({
        "schema_version": routing.ROUTING_SCHEMA_VERSION,
        "generation": second_name,
    }), encoding="utf-8")
    with pytest.raises(RegistryMigrationError, match="authority changed"):
        owner.ensure()
    assert owner._root == first
    assert second != first


def test_removed_routing_during_admission_refuses(
    isolate_registry_process_admission
):
    _, owner = isolate_registry_process_admission
    first = _initialize()
    assert owner.ensure() == first
    _routing_file().unlink()
    with pytest.raises(RegistryMigrationError, match="not published"):
        owner.ensure()


def test_runtime_blocks_exclusive_and_close_releases(
    isolate_registry_process_admission
):
    _, owner = isolate_registry_process_admission
    _initialize()
    owner.ensure()
    with pytest.raises(admission.RegistryAdmissionUnavailableError):
        with admission.registry_migration_admission():
            pytest.fail("Exclusive lock acquired")
    owner._close_at_exit()
    with admission.registry_migration_admission():
        pass


def test_exclusive_blocks_runtime(isolate_registry_process_admission):
    _, owner = isolate_registry_process_admission
    _initialize()
    with admission.registry_migration_admission():
        with pytest.raises(admission.RegistryAdmissionUnavailableError):
            owner.ensure()
    assert owner._stack is None
