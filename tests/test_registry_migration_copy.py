
import json
import os
import uuid

import pytest

from contextor.core import registry_migration_copy as copy
from contextor.core import windows_private_directory as private
from contextor.core.registry_migration_inventory import (
    REGISTRY_JSON_FILES,
    RegistryMigrationError,
)
from contextor.core.registry_root_inventory import (
    inspect_registry_root_for_migration,
    registry_root_payload_matches,
)


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Requires native Windows private directories",
)


@pytest.fixture
def roots(tmp_path):
    import win32security

    parent = tmp_path / "trusted-parent"
    parent.mkdir()

    sid = private._current_token_user_sid()

    descriptor = (
        win32security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            (
                f"O:{sid}"
                "D:P"
                f"(A;OICI;FA;;;{sid})"
                "(A;OICI;FA;;;SY)"
                "(A;OICI;FA;;;BA)"
            ),
            win32security.SDDL_REVISION_1,
        )
    )

    win32security.SetNamedSecurityInfo(
        str(parent),
        win32security.SE_FILE_OBJECT,
        win32security.DACL_SECURITY_INFORMATION
        | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
        None,
        None,
        descriptor.GetSecurityDescriptorDacl(),
        None,
    )

    private._assert_trusted_parent_acl(
        parent
    )

    source = parent / "source"
    source.mkdir()

    destination = private.create_private_directory(
        parent,
        "destination",
    )

    return source, destination


def _create_identity(
    registry_root,
    repo_root,
):
    repo_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    repo_id = f"ctx_{uuid.uuid4().hex[:8]}"

    directory = (
        registry_root
        / f"{repo_root.name}__{repo_id}"
    )

    directory.mkdir()

    for name in REGISTRY_JSON_FILES:
        payload = {
            "schema_version": 1,
        }

        if name == "repo.meta.json":
            payload.update({
                "repo_id": repo_id,
                "repo_name": repo_root.name,
                "root_path": str(repo_root.resolve()),
            })

        if name.endswith("_registry.json"):
            payload.update({
                "path_to_id": {},
                "id_to_path": {},
            })

        data = json.dumps(
            payload,
            indent=2,
        ).encode("utf-8")

        (directory / name).write_bytes(data)

    return directory


def _snapshot(directory):
    return {
        item.relative_to(directory): item.read_bytes()
        for item in directory.rglob("*")
        if item.is_file()
    }


def test_empty_registry_copy(roots):
    source, destination = roots

    result = copy._copy_registry_payload(
        source,
        destination,
    )

    assert result.directory == destination
    assert result.repositories == ()
    assert list(source.iterdir()) == []
    assert list(destination.iterdir()) == []


def test_copies_all_identities_without_changing_source(
    roots,
    tmp_path,
):
    source, destination = roots

    _create_identity(
        source,
        tmp_path / "first-repository",
    )

    _create_identity(
        source,
        tmp_path / "second-repository",
    )

    before = _snapshot(source)

    result = copy._copy_registry_payload(
        source,
        destination,
    )

    assert len(result.repositories) == 2

    assert _snapshot(source) == before
    assert _snapshot(destination) == before

    assert registry_root_payload_matches(
        inspect_registry_root_for_migration(source),
        result,
    )

    assert (
        private.validate_private_directory(destination)
        == destination
    )

    for repository in result.repositories:
        assert (
            private.validate_private_directory(
                repository.directory
            )
            == repository.directory
        )


def test_does_not_copy_lock_artifact(
    roots,
    tmp_path,
):
    source, destination = roots

    identity = _create_identity(
        source,
        tmp_path / "repository",
    )

    lock = identity / ".lock"
    lock.write_bytes(b"preserved")

    result = copy._copy_registry_payload(
        source,
        destination,
    )

    assert lock.read_bytes() == b"preserved"

    assert not (
        result.repositories[0].directory / ".lock"
    ).exists()

    assert {
        item.name
        for item in result.repositories[0].files
    } == REGISTRY_JSON_FILES


def test_nonempty_destination_is_rejected(
    roots,
    tmp_path,
):
    source, destination = roots

    _create_identity(
        source,
        tmp_path / "repository",
    )

    marker = destination / "marker"
    marker.write_bytes(b"preserved")

    before = _snapshot(source)

    with pytest.raises(
        RegistryMigrationError,
        match="Destination registry is not empty",
    ):
        copy._copy_registry_payload(
            source,
            destination,
        )

    assert _snapshot(source) == before
    assert marker.read_bytes() == b"preserved"
    assert list(destination.iterdir()) == [marker]


def test_same_root_is_rejected(roots):
    _, destination = roots

    with pytest.raises(
        RegistryMigrationError,
        match="roots overlap",
    ):
        copy._copy_registry_payload(
            destination,
            destination,
        )


@pytest.mark.parametrize(
    "reverse",
    [False, True],
)
def test_nested_roots_are_rejected(
    roots,
    reverse,
):
    source, _ = roots

    nested = source / "nested"
    nested.mkdir()

    first, second = (
        (nested, source)
        if reverse
        else (source, nested)
    )

    with pytest.raises(
        RegistryMigrationError,
        match="roots overlap",
    ):
        copy._copy_registry_payload(
            first,
            second,
        )

    assert nested.is_dir()


def test_untrusted_destination_is_rejected(
    roots,
    tmp_path,
):
    source, destination = roots

    import win32security

    sid = private._current_token_user_sid()

    descriptor = (
        win32security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            (
                f"O:{sid}"
                "D:P"
                f"(A;OICI;FA;;;{sid})"
                "(A;OICI;FA;;;SY)"
                "(A;OICI;FA;;;BA)"
                "(A;;FR;;;WD)"
            ),
            win32security.SDDL_REVISION_1,
        )
    )

    win32security.SetNamedSecurityInfo(
        str(destination),
        win32security.SE_FILE_OBJECT,
        win32security.DACL_SECURITY_INFORMATION
        | win32security.PROTECTED_DACL_SECURITY_INFORMATION,
        None,
        None,
        descriptor.GetSecurityDescriptorDacl(),
        None,
    )

    _create_identity(
        source,
        tmp_path / "repository",
    )

    before = _snapshot(source)

    with pytest.raises(RegistryMigrationError):
        copy._copy_registry_payload(
            source,
            destination,
        )

    assert list(destination.iterdir()) == []
    assert _snapshot(source) == before


def test_invalid_source_is_rejected_before_copy(
    roots,
    tmp_path,
):
    source, destination = roots

    identity = _create_identity(
        source,
        tmp_path / "repository",
    )

    (identity / "transaction.tmp").write_bytes(
        b"preserved"
    )

    before = _snapshot(source)

    with pytest.raises(
        RegistryMigrationError,
        match="unfinished transaction",
    ):
        copy._copy_registry_payload(
            source,
            destination,
        )

    assert _snapshot(source) == before
    assert list(destination.iterdir()) == []


def test_changed_source_file_is_rejected(
    roots,
    tmp_path,
    monkeypatch,
):
    source, destination = roots

    _create_identity(
        source,
        tmp_path / "repository",
    )

    original = copy._read_stable_file

    def changed_read(path):
        return original(path) + b" "

    monkeypatch.setattr(
        copy,
        "_read_stable_file",
        changed_read,
    )

    before = _snapshot(source)

    with pytest.raises(
        RegistryMigrationError,
        match="Source registry payload changed",
    ):
        copy._copy_registry_payload(
            source,
            destination,
        )

    assert _snapshot(source) == before


def test_copy_failure_preserves_source(
    roots,
    tmp_path,
    monkeypatch,
):
    source, destination = roots

    _create_identity(
        source,
        tmp_path / "repository",
    )

    original = copy._copy_verified_file
    copied = []

    error = OSError("Simulated copy failure")

    def failing_copy(source_file, target_file, evidence):
        if copied:
            raise error

        original(
            source_file,
            target_file,
            evidence,
        )

        copied.append(target_file)

    monkeypatch.setattr(
        copy,
        "_copy_verified_file",
        failing_copy,
    )

    before = _snapshot(source)

    with pytest.raises(
        RegistryMigrationError
    ) as exc_info:
        copy._copy_registry_payload(
            source,
            destination,
        )

    assert exc_info.value.__cause__ is error
    assert _snapshot(source) == before
    assert len(copied) == 1
    assert copied[0].is_file()


def test_source_change_after_copy_is_detected(
    roots,
    tmp_path,
    monkeypatch,
):
    source, destination = roots

    identity = _create_identity(
        source,
        tmp_path / "repository",
    )

    original = copy._copy_verified_file
    copied = []

    def changing_copy(source_file, target_file, evidence):
        original(
            source_file,
            target_file,
            evidence,
        )

        copied.append(target_file)

        if len(copied) == len(REGISTRY_JSON_FILES):
            path = identity / "module_slots.json"

            payload = json.loads(path.read_bytes())
            payload["changed"] = True

            path.write_text(
                json.dumps(payload),
                encoding="utf-8",
            )

    monkeypatch.setattr(
        copy,
        "_copy_verified_file",
        changing_copy,
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Source registry changed during copy",
    ):
        copy._copy_registry_payload(
            source,
            destination,
        )


def test_destination_mismatch_is_detected(
    roots,
    tmp_path,
    monkeypatch,
):
    source, destination = roots

    _create_identity(
        source,
        tmp_path / "repository",
    )

    original = copy._copy_verified_file

    def changing_copy(source_file, target_file, evidence):
        original(
            source_file,
            target_file,
            evidence,
        )

        if evidence.name == "module_slots.json":
            payload = json.loads(
                target_file.read_bytes()
            )

            payload["changed"] = True

            target_file.write_text(
                json.dumps(payload),
                encoding="utf-8",
            )

    monkeypatch.setattr(
        copy,
        "_copy_verified_file",
        changing_copy,
    )

    before = _snapshot(source)

    with pytest.raises(
        RegistryMigrationError,
        match="Copied registry payload does not match source",
    ):
        copy._copy_registry_payload(
            source,
            destination,
        )

    assert _snapshot(source) == before


def test_existing_payload_is_not_overwritten(
    roots,
    tmp_path,
):
    source, destination = roots

    identity = _create_identity(
        source,
        tmp_path / "repository",
    )

    inventory = (
        inspect_registry_root_for_migration(source)
    )

    evidence = (
        inventory.repositories[0].files[0]
    )

    target = destination / evidence.name
    target.write_bytes(b"preserved")

    with pytest.raises(FileExistsError):
        copy._copy_verified_file(
            identity / evidence.name,
            target,
            evidence,
        )

    assert target.read_bytes() == b"preserved"


def test_failed_fsync_prevents_success(
    roots,
    tmp_path,
    monkeypatch,
):
    source, destination = roots

    _create_identity(
        source,
        tmp_path / "repository",
    )

    error = OSError("Simulated fsync failure")

    def failing_fsync(descriptor):
        raise error

    monkeypatch.setattr(
        copy.os,
        "fsync",
        failing_fsync,
    )

    before = _snapshot(source)

    with pytest.raises(
        RegistryMigrationError
    ) as exc_info:
        copy._copy_registry_payload(
            source,
            destination,
        )

    assert exc_info.value.__cause__ is error
    assert _snapshot(source) == before


def test_copy_preserves_mixed_full_and_metadata_only_identities(
    roots,
    tmp_path,
):
    source, destination = roots

    complete = _create_identity(
        source,
        tmp_path / "complete",
    )

    metadata_only = _create_identity(
        source,
        tmp_path / "metadata_only",
    )

    for name in REGISTRY_JSON_FILES - {"repo.meta.json"}:
        (metadata_only / name).unlink()

    lock = metadata_only / ".lock"
    lock.write_bytes(b"")

    before = _snapshot(source)
    source_inventory = inspect_registry_root_for_migration(
        source
    )

    result = copy._copy_registry_payload(
        source,
        destination,
    )

    assert _snapshot(source) == before

    assert registry_root_payload_matches(
        source_inventory,
        result,
    )

    assert len(result.repositories) == len(
        source_inventory.repositories
    )

    expected_files = {
        complete.name: REGISTRY_JSON_FILES,
        metadata_only.name: {"repo.meta.json"},
    }

    for repository in result.repositories:
        names = {
            evidence.name
            for evidence in repository.files
        }

        assert names == expected_files[
            repository.directory.name
        ]

        for evidence in repository.files:
            original = (
                source
                / repository.directory.name
                / evidence.name
            )

            copied = (
                destination
                / repository.directory.name
                / evidence.name
            )

            assert copied.read_bytes() == original.read_bytes()

        assert (
            private.validate_private_directory(
                repository.directory
            )
            == repository.directory
        )

    assert not (
        destination / metadata_only.name / ".lock"
    ).exists()

    assert lock.is_file()
