"""Verified retirement and publication in an isolated storage domain."""

import json
import os

import pytest

from contextor.core import registry_migration as migration
from contextor.core import registry_migration_routing as routing
from contextor.core import registry_storage_transition as transition
from contextor.core import windows_private_storage as storage
from contextor.core.registry_admission import (
    ADMISSION_LOCK_NAME,
    RegistryAdmissionError,
)
from contextor.core.registry_admission_directory import (
    ADMISSION_DIRECTORY_NAME,
)
from contextor.core.registry_migration_inventory import (
    RegistryMigrationError,
)
from contextor.core.registry_root_inventory import (
    inspect_registry_root_for_migration,
    registry_root_payload_matches,
)
from contextor.core.shared_exclusive_lock import (
    LockMode,
    LockUnavailableError,
    acquire_file_lock,
)
from contextor.core.windows_private_directory import (
    _current_token_user_sid,
    _private_directory_sddl,
    ensure_private_directory,
)
from tests.test_registry_migration import _create_identity, _snapshot


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Requires native Windows registry migration",
)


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
    legacy = ensure_private_directory(tmp_path, ADMISSION_DIRECTORY_NAME)
    (legacy / ADMISSION_LOCK_NAME).write_bytes(b"legacy admission")
    private_root = ensure_private_directory(tmp_path, "isolated-private")
    source = tmp_path / "source"
    source.mkdir()
    _create_identity(source, tmp_path / "analyzed-repository")

    monkeypatch.setattr(
        transition, "current_windows_user_profile", lambda: tmp_path
    )
    monkeypatch.setattr(
        storage, "_assert_existing_ancestor_acl", lambda ancestor: None
    )
    monkeypatch.setattr(
        transition, "provision_private_storage", lambda: private_root
    )
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(source))

    return source, legacy, private_root


def _coordination(private_root):
    return private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME


def _record(directory):
    return directory / routing.ROUTING_FILE_NAME


def _generation_names(directory):
    return {
        item.name
        for item in directory.iterdir()
        if routing._generation_name_is_valid(item.name)
    }


def _migrate():
    return migration._migrate_registry_storage_offline(
        accept_unverified_legacy_payload=True
    )


def test_migration_preserves_identifiers_bytes_and_source(domain):
    source, legacy, private_root = domain
    before = _snapshot(source)
    identities = [
        item.identity.repo_id
        for item in inspect_registry_root_for_migration(source).repositories
    ]

    destination = _migrate()
    coordination = _coordination(private_root)
    assert _snapshot(source) == before
    assert _snapshot(destination) == before
    assert [
        item.identity.repo_id
        for item in inspect_registry_root_for_migration(destination).repositories
    ] == identities
    assert registry_root_payload_matches(
        inspect_registry_root_for_migration(source),
        inspect_registry_root_for_migration(destination),
    )
    assert transition._read_legacy_retirement(legacy).source == source
    assert routing._read_published_registry_root(coordination) == destination
    assert destination.parent.parent == coordination


def test_legacy_reader_rejects_valid_retirement_with_canonical_acl(domain):
    source, legacy, _ = domain
    with transition.registry_storage_transition_admission():
        transition._publish_legacy_retirement(legacy, source)
    assert transition._read_legacy_retirement(legacy).source == source
    with pytest.raises(RegistryMigrationError):
        routing._read_published_registry_root(legacy)


def test_explicit_acceptance_required_before_admission(
    domain, monkeypatch
):
    source, legacy, private_root = domain
    monkeypatch.setattr(
        migration,
        "registry_storage_transition_admission",
        lambda: pytest.fail("admission must not start"),
    )
    with pytest.raises(RegistryMigrationError, match="explicit"):
        migration._migrate_registry_storage_offline()
    assert _record(legacy).exists() is False
    assert not _coordination(private_root).exists()
    assert source.is_dir()


def test_copy_failure_leaves_source_and_both_records_unpublished(
    domain, monkeypatch
):
    source, legacy, private_root = domain
    before = _snapshot(source)

    def fail_copy(*_):
        raise RegistryMigrationError("copy failed")

    monkeypatch.setattr(migration, "_copy_registry_payload", fail_copy)
    with pytest.raises(RegistryMigrationError, match="copy failed"):
        _migrate()
    assert _snapshot(source) == before
    assert not _record(legacy).exists()
    assert not _record(_coordination(private_root)).exists()


def test_retirement_publication_failure_prevents_new_routing(
    domain, monkeypatch
):
    source, legacy, private_root = domain
    before = _snapshot(source)

    def fail_retirement(*_):
        raise RegistryMigrationError("retirement failed")

    monkeypatch.setattr(
        migration, "_publish_legacy_retirement", fail_retirement
    )
    with pytest.raises(RegistryMigrationError, match="retirement failed"):
        _migrate()
    assert _snapshot(source) == before
    assert not _record(legacy).exists()
    assert not _record(_coordination(private_root)).exists()


def test_routing_failure_after_retirement_retries_new_generation(
    domain, monkeypatch
):
    source, legacy, private_root = domain
    original = migration._publish_registry_root

    def fail_once(*_):
        raise RegistryMigrationError("routing failed")

    monkeypatch.setattr(migration, "_publish_registry_root", fail_once)
    with pytest.raises(RegistryMigrationError, match="routing failed"):
        _migrate()
    coordination = _coordination(private_root)
    abandoned = _generation_names(coordination)
    assert len(abandoned) == 1
    assert transition._read_legacy_retirement(legacy).source == source
    assert not _record(coordination).exists()
    with pytest.raises(RegistryMigrationError):
        routing._read_published_registry_root(legacy)

    monkeypatch.setattr(migration, "_publish_registry_root", original)
    destination = _migrate()
    assert destination.parent.name not in abandoned
    assert len(_generation_names(coordination)) == 2
    assert _snapshot(destination) == _snapshot(source)


def test_retirement_pins_source_despite_changed_override(
    domain, monkeypatch, tmp_path
):
    source, legacy, private_root = domain
    with transition.registry_storage_transition_admission():
        transition._publish_legacy_retirement(legacy, source)
    alternate = tmp_path / "alternate-source"
    alternate.mkdir()
    monkeypatch.setenv("CONTEXTOR_REGISTRY_DIR", str(alternate))
    destination = _migrate()
    assert _snapshot(destination) == _snapshot(source)
    assert transition._read_legacy_retirement(legacy).source == source
    assert routing._read_published_registry_root(
        _coordination(private_root)
    ) == destination


def test_published_destination_prevents_repeat_without_changes(domain):
    source, legacy, private_root = domain
    destination = _migrate()
    coordination = _coordination(private_root)
    records_before = (
        _record(legacy).read_bytes(),
        _record(coordination).read_bytes(),
        _generation_names(coordination),
    )
    with pytest.raises(RegistryMigrationError, match="already published"):
        _migrate()
    assert records_before == (
        _record(legacy).read_bytes(),
        _record(coordination).read_bytes(),
        _generation_names(coordination),
    )
    assert routing._read_published_registry_root(coordination) == destination
    assert source.is_dir()


def test_old_format_legacy_routing_fails_without_overwrite(domain):
    _, legacy, private_root = domain
    old = {
        "schema_version": routing.ROUTING_SCHEMA_VERSION,
        "generation": routing._new_registry_generation_name(),
    }
    _record(legacy).write_bytes(json.dumps(old).encode("utf-8"))
    before = _record(legacy).read_bytes()
    with pytest.raises(RegistryMigrationError):
        _migrate()
    assert _record(legacy).read_bytes() == before
    assert _generation_names(_coordination(private_root)) == set()


@pytest.mark.parametrize(
    "invalid",
    ("schema", "relative", "traversal", "json", "hardlink", "reparse", "acl"),
)
def test_invalid_retirement_fails_before_new_authority(
    domain, invalid
):
    import ntsecuritycon
    import win32security as security

    source, legacy, private_root = domain
    path = _record(legacy)
    record = {
        "schema_version": transition.RETIREMENT_SCHEMA_VERSION,
        "state": "retired",
        "source": str(source),
    }
    if invalid == "schema":
        record["schema_version"] += 1
    elif invalid == "relative":
        record["source"] = "relative-source"
    elif invalid == "traversal":
        record["source"] = str(source / ".." / "source")
    if invalid == "json":
        data = b"not JSON"
    else:
        data = json.dumps(record).encode("utf-8")

    if invalid in ("hardlink", "reparse"):
        original = legacy / "original"
        original.write_bytes(data)
        if invalid == "hardlink":
            os.link(original, path)
        else:
            try:
                path.symlink_to(original)
            except OSError as exc:
                pytest.skip(f"Cannot create a test reparse point: {exc}")
    else:
        path.write_bytes(data)

    if invalid == "acl":
        descriptor = security.GetFileSecurity(
            str(path),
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
            str(path), security.DACL_SECURITY_INFORMATION, descriptor
        )

    with pytest.raises(RegistryMigrationError) as error:
        _migrate()
    if invalid in ("hardlink", "reparse"):
        assert isinstance(error.value.__cause__, RegistryAdmissionError)
    assert not _record(_coordination(private_root)).exists()
    assert _generation_names(_coordination(private_root)) == set()


def test_temporary_retirement_file_with_bad_dacl_fails_before_rename(
    domain, monkeypatch
):
    import ntsecuritycon
    import win32security as security

    source, legacy, private_root = domain
    original = transition._validate_retirement_file

    def invalidate_temporary(path):
        if path.name.endswith(".tmp"):
            descriptor = security.GetFileSecurity(
                str(path),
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
                str(path), security.DACL_SECURITY_INFORMATION, descriptor
            )
        original(path)

    monkeypatch.setattr(
        transition, "_validate_retirement_file", invalidate_temporary
    )
    with pytest.raises(RegistryMigrationError):
        _migrate()
    assert not _record(legacy).exists()
    assert not _record(_coordination(private_root)).exists()
    assert not list(legacy.glob(".*.tmp"))
    assert source.is_dir()


def test_both_exclusive_locks_held_through_all_stages(
    domain, monkeypatch
):
    _, legacy, private_root = domain
    stages = []

    def check(stage):
        coordination = _coordination(private_root)
        for directory in (legacy, coordination):
            with pytest.raises(LockUnavailableError):
                with acquire_file_lock(
                    directory / ADMISSION_LOCK_NAME, LockMode.SHARED
                ):
                    pytest.fail(f"{stage}: shared lock was admitted")
        stages.append(stage)

    for symbol, stage in (
        ("inspect_registry_root_for_migration", "inventory"),
        ("_copy_registry_payload", "copy"),
        ("_publish_legacy_retirement", "retirement"),
        ("_publish_registry_root", "routing"),
    ):
        original = getattr(migration, symbol)

        def guarded(*args, _original=original, _stage=stage, **kwargs):
            check(_stage)
            return _original(*args, **kwargs)

        monkeypatch.setattr(migration, symbol, guarded)

    _migrate()
    assert stages == ["inventory", "copy", "retirement", "routing"]


def test_identical_retirement_is_not_rewritten_conflict_is_rejected(
    domain, tmp_path
):
    source, legacy, _ = domain
    other = tmp_path / "other-source"
    other.mkdir()
    with transition.registry_storage_transition_admission():
        transition._publish_legacy_retirement(legacy, source)
        path = _record(legacy)
        before = (path.read_bytes(), path.stat().st_ino, path.stat().st_mtime_ns)
        transition._publish_legacy_retirement(legacy, source)
        assert before == (
            path.read_bytes(), path.stat().st_ino, path.stat().st_mtime_ns
        )
        with pytest.raises(RegistryMigrationError, match="conflicts"):
            transition._publish_legacy_retirement(legacy, other)
