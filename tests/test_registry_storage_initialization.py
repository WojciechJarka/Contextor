"""Empty private registry initialization in an isolated Windows domain."""

import json
import os

import pytest

from contextor.core import registry_migration as migration
from contextor.core import registry_migration_routing as routing
from contextor.core import registry_storage_transition as transition
from contextor.core import windows_private_storage as storage
from contextor.core.registry_admission import (
    ADMISSION_LOCK_NAME,
    RegistryAdmissionUnavailableError,
)
from contextor.core.registry_admission_directory import ADMISSION_DIRECTORY_NAME
from contextor.core.registry_migration_inventory import RegistryMigrationError
from contextor.core.registry_root_inventory import inspect_registry_root_for_migration
from contextor.core.shared_exclusive_lock import (
    LockMode,
    LockUnavailableError,
    acquire_file_lock,
)
from contextor.core.windows_private_directory import (
    _current_token_user_sid,
    _private_directory_sddl,
    validate_private_directory,
)


pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows storage")


@pytest.fixture
def domain(tmp_path, monkeypatch):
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
    monkeypatch.setattr(migration, "_default_windows_registry_path", lambda: tmp_path / "default-registry")
    monkeypatch.setattr(migration, "_legacy_installation_registry_path", lambda: tmp_path / "installation-registry")
    monkeypatch.delenv("CONTEXTOR_REGISTRY_DIR", raising=False)
    return tmp_path


def _initialize():
    return migration._initialize_empty_registry_storage(
        confirm_no_legacy_payload=True
    )


def _legacy(profile):
    return profile / ADMISSION_DIRECTORY_NAME


def _coordination(profile):
    return storage.private_storage_path() / transition.REGISTRY_STORAGE_DIRECTORY_NAME


def test_explicit_confirmation_precedes_all_effects(domain):
    with pytest.raises(RegistryMigrationError, match="Explicit"):
        migration._initialize_empty_registry_storage()
    assert not _legacy(domain).exists()
    assert not (domain / storage.APPLICATION_DIRECTORY_NAME).exists()


def test_fresh_empty_registry_creates_coordination_and_null_retirement(domain):
    destination = _initialize()
    legacy = _legacy(domain)
    coordination = _coordination(domain)
    assert validate_private_directory(legacy) == legacy
    assert (legacy / ADMISSION_LOCK_NAME).is_file()
    assert validate_private_directory(storage.private_storage_path()) == storage.private_storage_path()
    assert inspect_registry_root_for_migration(destination).repositories == ()
    assert transition._read_legacy_retirement(legacy).source is None
    assert json.loads((legacy / routing.ROUTING_FILE_NAME).read_text(encoding="utf-8"))["source"] is None
    assert routing._read_published_registry_root(coordination) == destination
    with pytest.raises(RegistryMigrationError):
        routing._read_published_registry_root(legacy)
    with pytest.raises(RegistryMigrationError, match="already published"):
        _initialize()


@pytest.mark.parametrize("candidate", ("default-registry", "installation-registry"))
def test_existing_legacy_location_blocks_without_side_effects(domain, candidate):
    (domain / candidate).mkdir()
    with pytest.raises(RegistryMigrationError, match="Legacy registry exists"):
        _initialize()
    assert not _legacy(domain).exists()
    assert not _coordination(domain).exists()


def test_configured_override_blocks_without_side_effects(domain, monkeypatch):
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(domain / "override"))
    with pytest.raises(RegistryMigrationError, match="override"):
        _initialize()
    assert not _legacy(domain).exists()


def test_existing_pinned_retirement_blocks_without_rewriting(domain):
    source = domain / "legacy-source"
    source.mkdir()
    with transition.registry_storage_transition_admission(initialize_empty=True) as (legacy, _):
        transition._publish_legacy_retirement(legacy, source)
    record = legacy / routing.ROUTING_FILE_NAME
    before = record.read_bytes()
    with pytest.raises(RegistryMigrationError, match="pending"):
        _initialize()
    assert record.read_bytes() == before


def test_old_routing_format_blocks_without_rewriting(domain):
    with transition.registry_storage_transition_admission(initialize_empty=True) as (legacy, _):
        record = legacy / routing.ROUTING_FILE_NAME
        record.write_text(json.dumps({
            "schema_version": routing.ROUTING_SCHEMA_VERSION,
            "generation": routing._new_registry_generation_name(),
        }), encoding="utf-8")
    before = record.read_bytes()
    with pytest.raises(RegistryMigrationError):
        _initialize()
    assert record.read_bytes() == before


def test_payload_migration_rejects_null_retirement(domain):
    _initialize()
    with pytest.raises(RegistryMigrationError, match="already published"):
        migration._migrate_registry_storage_offline(
            accept_unverified_legacy_payload=True
        )
    # A retirement-only state can occur after interrupted publication.
    (_coordination(domain) / routing.ROUTING_FILE_NAME).unlink()
    with pytest.raises(RegistryMigrationError, match="Empty storage initialization"):
        migration._migrate_registry_storage_offline(
            accept_unverified_legacy_payload=True
        )


def test_legacy_shared_lock_blocks_initialization(domain):
    with transition.registry_storage_transition_admission(initialize_empty=True) as (legacy, _):
        pass
    with acquire_file_lock(legacy / ADMISSION_LOCK_NAME, LockMode.SHARED):
        with pytest.raises(RegistryAdmissionUnavailableError):
            _initialize()
    assert transition._read_legacy_retirement(legacy) is None


def test_destination_shared_lock_blocks_initialization(domain):
    with transition.registry_storage_transition_admission(initialize_empty=True) as (_, directory):
        pass
    with acquire_file_lock(directory / ADMISSION_LOCK_NAME, LockMode.SHARED):
        with pytest.raises(RegistryAdmissionUnavailableError):
            _initialize()
    assert routing._read_published_registry_root(directory) is None


def test_legacy_source_appearing_after_first_check_blocks(domain, monkeypatch):
    original = migration._assert_no_legacy_registry_payload
    checks = 0

    def check():
        nonlocal checks
        checks += 1
        if checks == 2:
            (domain / "default-registry").mkdir()
        return original()

    monkeypatch.setattr(migration, "_assert_no_legacy_registry_payload", check)
    with pytest.raises(RegistryMigrationError, match="Legacy registry exists"):
        _initialize()
    assert checks == 2
    assert transition._read_legacy_retirement(_legacy(domain)) is None
    assert routing._read_published_registry_root(_coordination(domain)) is None


def test_failure_after_retirement_retries_new_generation(domain, monkeypatch):
    original = migration._publish_registry_root

    def fail(*_):
        raise RegistryMigrationError("publication interrupted")

    monkeypatch.setattr(migration, "_publish_registry_root", fail)
    with pytest.raises(RegistryMigrationError, match="publication interrupted"):
        _initialize()
    directory = _coordination(domain)
    abandoned = {p.name for p in directory.iterdir() if routing._generation_name_is_valid(p.name)}
    assert len(abandoned) == 1
    assert transition._read_legacy_retirement(_legacy(domain)).source is None
    monkeypatch.setattr(migration, "_publish_registry_root", original)
    destination = _initialize()
    assert destination.parent.name not in abandoned


def test_failure_before_retirement_does_not_publish_authority(domain, monkeypatch):
    def fail(*_):
        raise RegistryMigrationError("inventory interrupted")

    monkeypatch.setattr(migration, "inspect_registry_root_for_migration", fail)
    with pytest.raises(RegistryMigrationError, match="inventory interrupted"):
        _initialize()
    assert transition._read_legacy_retirement(_legacy(domain)) is None
    assert routing._read_published_registry_root(_coordination(domain)) is None


def test_both_locks_held_during_inventory_and_publication(domain, monkeypatch):
    stages = []

    def check(stage):
        for directory in (_legacy(domain), _coordination(domain)):
            with pytest.raises(LockUnavailableError):
                with acquire_file_lock(directory / ADMISSION_LOCK_NAME, LockMode.SHARED):
                    pytest.fail("shared admission acquired during " + stage)
        stages.append(stage)

    for symbol in (
        "inspect_registry_root_for_migration",
        "_publish_legacy_retirement",
        "_publish_registry_root",
    ):
        original = getattr(migration, symbol)

        def guarded(*args, _original=original, _symbol=symbol, **kwargs):
            check(_symbol)
            return _original(*args, **kwargs)

        monkeypatch.setattr(migration, symbol, guarded)

    _initialize()
    assert stages == [
        "inspect_registry_root_for_migration",
        "_publish_legacy_retirement",
        "_publish_registry_root",
    ]
