"""Published private registry and legacy-source refusal on Windows."""

import os

import pytest

from contextor.core import registry_migration
from contextor.core import repository_storage as storage
from contextor.core import windows_private_directory as private
from contextor.core import windows_private_storage
from contextor.core.registry_migration_inventory import RegistryMigrationError
from tests.test_registry_storage_authority import (
    isolate_registry_process_admission,
)
from tests.test_registry_storage_transition import _signature


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Requires native Windows ACL",
)


def _initialize_registry():
    return registry_migration.initialize_empty_registry_storage(
        confirm_no_legacy_payload=True,
    )


def test_runtime_does_not_initialize_registry(isolate_registry_process_admission):
    with pytest.raises(RegistryMigrationError):
        storage.repository_registry_root()
    assert not windows_private_storage.private_storage_path().exists()


def test_existing_private_registry_is_reused(isolate_registry_process_admission):
    first = _initialize_registry()
    marker = first / "marker.json"
    marker.write_bytes(b"preserved")
    assert storage.repository_registry_root() == first
    assert storage.repository_registry_root() == first
    assert marker.read_bytes() == b"preserved"


def test_invalid_private_registry_is_rejected(
    isolate_registry_process_admission,
):
    import ntsecuritycon
    import win32security as security

    target = _initialize_registry()
    descriptor = security.GetFileSecurity(
        str(target),
        security.OWNER_SECURITY_INFORMATION
        | security.DACL_SECURITY_INFORMATION,
    )
    acl = descriptor.GetSecurityDescriptorDacl()
    acl.AddAccessAllowedAce(
        security.ACL_REVISION,
        ntsecuritycon.WRITE_DAC,
        security.CreateWellKnownSid(security.WinWorldSid),
    )
    descriptor.SetSecurityDescriptorDacl(True, acl, False)
    security.SetFileSecurity(
        str(target), security.DACL_SECURITY_INFORMATION, descriptor
    )
    before = _signature(target)

    with pytest.raises(RegistryMigrationError):
        storage.repository_registry_root()

    assert _signature(target) == before


def test_existing_legacy_registry_blocks_fresh_reset(
    isolate_registry_process_admission, monkeypatch
):
    profile, _ = isolate_registry_process_admission
    legacy = profile / "legacy" / "repositories"
    monkeypatch.setattr(storage, "_legacy_installation_registry_path", lambda: legacy)
    monkeypatch.setattr(
        registry_migration, "_legacy_installation_registry_path", lambda: legacy
    )
    legacy.mkdir(parents=True)
    (legacy / "repo.meta.json").write_bytes(b"preserved")

    with pytest.raises(RuntimeError, match="Legacy installation registry"):
        storage._registry_root_before_resolution()
    with pytest.raises(RegistryMigrationError, match="Legacy registry exists"):
        _initialize_registry()

    assert (legacy / "repo.meta.json").read_bytes() == b"preserved"
    assert not windows_private_storage.private_storage_path().exists()


def test_state_override_does_not_change_default_registry(
    isolate_registry_process_admission, monkeypatch
):
    profile, _ = isolate_registry_process_admission
    expected = _initialize_registry()
    alternate = profile / "different-state"
    monkeypatch.setenv("CONTEXTOR_STATE_DIR", str(alternate))
    assert storage.repository_registry_root() == expected
    assert not alternate.exists()


def test_explicit_registry_override_is_migration_source_only(
    isolate_registry_process_admission, monkeypatch
):
    profile, _ = isolate_registry_process_admission
    configured = profile / "custom-registry"
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(configured))
    assert storage._registry_root_before_resolution() == configured.absolute()
    with pytest.raises(RegistryMigrationError):
        storage.repository_registry_root()
    assert not configured.exists()


def test_public_provider_uses_published_private_registry(
    isolate_registry_process_admission,
):
    expected = _initialize_registry()
    assert storage.repository_registry_root() == expected
    assert private.validate_private_directory(expected) == expected
