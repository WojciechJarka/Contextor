"""Exclusive coordination without migrating registry payloads."""

import multiprocessing
import os

import pytest

from contextor.core import registry_admission as admission
from contextor.core import registry_admission_directory
from contextor.core import registry_storage_transition as transition
from contextor.core import windows_private_storage as storage
from contextor.core.shared_exclusive_lock import (
    LockMode,
    LockUnavailableError,
    acquire_file_lock,
)
from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
    _current_token_user_sid,
    _private_directory_sddl,
    ensure_private_directory,
    validate_private_directory,
)


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Requires native Windows ACL and file locks",
)


def _signature(path):
    import win32security as security

    descriptor = security.GetFileSecurity(
        str(path),
        security.OWNER_SECURITY_INFORMATION
        | security.DACL_SECURITY_INFORMATION,
    )
    control, _ = descriptor.GetSecurityDescriptorControl()
    acl = descriptor.GetSecurityDescriptorDacl()
    return (
        security.ConvertSidToStringSid(
            descriptor.GetSecurityDescriptorOwner()
        ),
        control,
        tuple(
            (
                acl.GetAce(i)[0],
                acl.GetAce(i)[1],
                security.ConvertSidToStringSid(acl.GetAce(i)[2]),
            )
            for i in range(acl.GetAceCount())
        ),
    )


def _add_ace(path, mask):
    import win32security as security

    descriptor = security.GetFileSecurity(
        str(path),
        security.OWNER_SECURITY_INFORMATION
        | security.DACL_SECURITY_INFORMATION,
    )
    acl = descriptor.GetSecurityDescriptorDacl()
    acl.AddAccessAllowedAce(
        security.ACL_REVISION,
        mask,
        security.CreateWellKnownSid(security.WinWorldSid),
    )
    descriptor.SetSecurityDescriptorDacl(True, acl, False)
    security.SetFileSecurity(
        str(path), security.DACL_SECURITY_INFORMATION, descriptor
    )


@pytest.fixture
def locations(tmp_path, monkeypatch):
    import win32security as security

    descriptor = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        _private_directory_sddl(_current_token_user_sid()),
        security.SDDL_REVISION_1,
    )
    security.SetFileSecurity(
        str(tmp_path), security.DACL_SECURITY_INFORMATION, descriptor
    )
    legacy = ensure_private_directory(
        tmp_path, registry_admission_directory.ADMISSION_DIRECTORY_NAME
    )
    lock = legacy / admission.ADMISSION_LOCK_NAME
    lock.write_bytes(b"existing legacy lock")
    private_root = ensure_private_directory(tmp_path, "isolated-private")

    monkeypatch.setattr(
        transition, "current_windows_user_profile", lambda: tmp_path
    )
    monkeypatch.setattr(
        storage, "_assert_existing_ancestor_acl", lambda ancestor: None
    )
    monkeypatch.setattr(
        transition, "provision_private_storage", lambda: private_root
    )

    return legacy, lock, private_root


def test_existing_legacy_lock_and_destination_are_coordinated(locations):
    legacy, lock, private_root = locations
    with transition.registry_storage_transition_admission() as pair:
        assert pair == (
            legacy,
            private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME,
        )
        assert validate_private_directory(pair[1]) == pair[1]
    assert lock.read_bytes() == b"existing legacy lock"


def test_read_only_extra_aces_preserved_on_legacy_directory_and_lock(
    locations,
):
    import ntsecuritycon

    legacy, lock, _ = locations
    read_execute = (
        ntsecuritycon.FILE_GENERIC_READ
        | ntsecuritycon.FILE_GENERIC_EXECUTE
    )
    _add_ace(legacy, read_execute)
    _add_ace(lock, read_execute)
    before = (_signature(legacy), _signature(lock))

    with transition.registry_storage_transition_admission():
        pass

    assert (_signature(legacy), _signature(lock)) == before


@pytest.mark.parametrize("object_name", ("directory", "lock"))
def test_legacy_mutation_ace_is_rejected(locations, object_name):
    import ntsecuritycon

    legacy, lock, private_root = locations
    target = legacy if object_name == "directory" else lock
    _add_ace(target, ntsecuritycon.WRITE_DAC)
    before = _signature(target)

    with pytest.raises((PrivateDirectoryError, admission.RegistryAdmissionError)):
        with transition.registry_storage_transition_admission():
            pytest.fail("Mutation right was accepted")

    assert _signature(target) == before
    assert not (
        private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME
    ).exists()


def test_missing_legacy_lock_is_not_created(locations):
    legacy, lock, private_root = locations
    lock.unlink()
    with pytest.raises(admission.RegistryAdmissionError, match="missing"):
        with transition.registry_storage_transition_admission():
            pytest.fail("Missing lock was accepted")
    assert not lock.exists()
    assert not (
        private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME
    ).exists()


def test_hardlinked_legacy_lock_is_rejected(locations):
    legacy, lock, _ = locations
    original = legacy / "original"
    lock.unlink()
    original.write_bytes(b"original")
    os.link(original, lock)
    with pytest.raises(admission.RegistryAdmissionError, match="plain file"):
        with transition.registry_storage_transition_admission():
            pytest.fail("Hardlink was accepted")
    assert original.read_bytes() == b"original"


def test_reparse_legacy_lock_is_rejected(locations):
    legacy, lock, _ = locations
    original = legacy / "original"
    lock.unlink()
    original.write_bytes(b"original")
    try:
        lock.symlink_to(original)
    except OSError as exc:
        pytest.skip(f"Cannot create a test reparse point: {exc}")
    with pytest.raises(admission.RegistryAdmissionError, match="plain file"):
        with transition.registry_storage_transition_admission():
            pytest.fail("Reparse lock was accepted")


def test_shared_legacy_lock_blocks_before_destination_provisioning(
    locations,
):
    legacy, lock, private_root = locations
    with acquire_file_lock(lock, LockMode.SHARED):
        with pytest.raises(admission.RegistryAdmissionUnavailableError):
            with transition.registry_storage_transition_admission():
                pytest.fail("Exclusive transition was admitted")
    assert not (
        private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME
    ).exists()


def test_shared_destination_lock_releases_legacy_on_conflict(locations):
    legacy, lock, _ = locations
    destination = transition.provision_registry_storage_directory()
    destination_lock = destination / admission.ADMISSION_LOCK_NAME
    with acquire_file_lock(destination_lock, LockMode.SHARED):
        with pytest.raises(admission.RegistryAdmissionUnavailableError):
            with transition.registry_storage_transition_admission():
                pytest.fail("Destination conflict was ignored")
        with acquire_file_lock(lock, LockMode.SHARED):
            pass


def test_both_locks_exclude_independent_shared_acquisition(locations):
    legacy, lock, _ = locations
    with transition.registry_storage_transition_admission() as pair:
        destination_lock = pair[1] / admission.ADMISSION_LOCK_NAME
        for path in (lock, destination_lock):
            with pytest.raises(LockUnavailableError):
                with acquire_file_lock(path, LockMode.SHARED):
                    pytest.fail("Shared acquisition was admitted")


def test_body_error_preserved_and_both_locks_released(locations):
    _, lock, _ = locations
    error = ValueError("transition body failed")
    destination_lock = None
    with pytest.raises(ValueError) as caught:
        with transition.registry_storage_transition_admission() as pair:
            destination_lock = pair[1] / admission.ADMISSION_LOCK_NAME
            raise error
    assert caught.value is error
    for path in (lock, destination_lock):
        with acquire_file_lock(path, LockMode.SHARED):
            pass


def test_overlapping_roots_rejected_and_legacy_released(
    locations, monkeypatch
):
    legacy, lock, _ = locations
    monkeypatch.setattr(
        transition, "provision_registry_storage_directory", lambda: legacy
    )
    with pytest.raises(Exception, match="overlap"):
        with transition.registry_storage_transition_admission():
            pytest.fail("Overlapping roots were accepted")
    with acquire_file_lock(lock, LockMode.SHARED):
        pass


def test_existing_runtime_still_rejects_noncanonical_legacy_dacl(
    locations, monkeypatch
):
    import ntsecuritycon

    legacy, _, _ = locations
    _add_ace(legacy, ntsecuritycon.FILE_GENERIC_READ)
    before = _signature(legacy)
    monkeypatch.setattr(
        registry_admission_directory,
        "current_windows_user_profile",
        lambda: legacy.parent,
    )
    with pytest.raises(admission.RegistryAdmissionError) as caught:
        with admission.registry_runtime_admission():
            pytest.fail("Noncanonical runtime directory was accepted")
    assert isinstance(caught.value.__cause__, PrivateDirectoryError)
    assert "differs" in str(caught.value.__cause__)
    assert _signature(legacy) == before


def _hold_shared_lock(path, connection):
    from pathlib import Path
    from contextor.core.shared_exclusive_lock import (
        LockMode,
        acquire_file_lock,
    )

    try:
        with acquire_file_lock(Path(path), LockMode.SHARED):
            connection.send("ready")
            if not connection.poll(20) or connection.recv() != "release":
                raise TimeoutError("Release not signaled")
    finally:
        connection.close()


def test_cross_process_legacy_shared_blocks_transition(locations):
    legacy, lock, private_root = locations
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe()
    process = context.Process(
        target=_hold_shared_lock,
        args=(str(lock), child),
    )
    try:
        process.start()
        child.close()
        assert parent.poll(20)
        assert parent.recv() == "ready"
        with pytest.raises(admission.RegistryAdmissionUnavailableError):
            with transition.registry_storage_transition_admission():
                pytest.fail("Cross-process shared lock was ignored")
        assert not (
            private_root / transition.REGISTRY_STORAGE_DIRECTORY_NAME
        ).exists()
        parent.send("release")
        process.join(timeout=10)
        assert process.exitcode == 0
    finally:
        parent.close()
        child.close()
        process.join(timeout=3)
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)
        if process.is_alive():
            process.kill()
            process.join(timeout=5)
        process.close()
