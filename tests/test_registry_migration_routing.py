
import json
import os

import pytest

from contextor.core import (
    registry_migration_routing as routing,
)
from contextor.core import (
    windows_private_directory as private,
)
from contextor.core.private_registry_provisioning import (
    provision_private_registry_root,
)
from contextor.core.registry_migration_inventory import (
    RegistryMigrationError,
)


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Requires Windows registry routing",
)


@pytest.fixture
def directory(tmp_path):
    import win32security

    parent = tmp_path / "trusted-parent"
    parent.mkdir()

    sid = private._current_token_user_sid()

    descriptor = (
        win32security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            private._private_directory_sddl(sid),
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

    private._assert_trusted_parent_acl(parent)

    return private.create_private_directory(
        parent,
        "admission",
    )


def _generation(directory):
    name = routing._new_registry_generation_name()

    root = provision_private_registry_root(
        directory / name
    )

    return name, root


def _record(directory):
    return directory / routing.ROUTING_FILE_NAME


def _write_record(directory, payload):
    _record(directory).write_text(
        json.dumps(payload),
        encoding="utf-8",
    )


def test_missing_record_returns_none(directory):
    assert (
        routing._read_published_registry_root(directory)
        is None
    )

    assert list(directory.iterdir()) == []


def test_generation_names_are_unique():
    first = routing._new_registry_generation_name()
    second = routing._new_registry_generation_name()

    assert first != second

    assert routing._generation_name_is_valid(first)
    assert routing._generation_name_is_valid(second)


def test_publish_and_read(directory):
    generation, destination = _generation(
        directory
    )

    assert (
        routing._publish_registry_root(
            directory,
            generation,
        )
        == destination
    )

    assert (
        routing._read_published_registry_root(directory)
        == destination
    )

    assert json.loads(
        _record(directory).read_bytes()
    ) == {
        "schema_version": routing.ROUTING_SCHEMA_VERSION,
        "generation": generation,
    }


def test_published_record_is_not_overwritten(directory):
    first, first_root = _generation(directory)
    second, second_root = _generation(directory)

    routing._publish_registry_root(
        directory,
        first,
    )

    before = _record(directory).read_bytes()

    with pytest.raises(
        RegistryMigrationError,
        match="already published",
    ):
        routing._publish_registry_root(
            directory,
            second,
        )

    assert _record(directory).read_bytes() == before

    assert (
        routing._read_published_registry_root(directory)
        == first_root
    )

    assert second_root.is_dir()


def test_malformed_record_is_not_missing(directory):
    path = _record(directory)
    path.write_bytes(b"invalid JSON")

    with pytest.raises(RegistryMigrationError):
        routing._read_published_registry_root(directory)

    assert path.read_bytes() == b"invalid JSON"


@pytest.mark.parametrize(
    "schema",
    [
        None,
        True,
        "1",
        routing.ROUTING_SCHEMA_VERSION + 1,
    ],
)
def test_invalid_schema_is_rejected(directory, schema):
    generation, _ = _generation(directory)

    _write_record(
        directory,
        {
            "schema_version": schema,
            "generation": generation,
        },
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Invalid registry routing record",
    ):
        routing._read_published_registry_root(directory)


@pytest.mark.parametrize(
    "generation",
    [
        "",
        "..",
        "../outside",
        "registry-data-invalid",
        None,
    ],
)
def test_invalid_generation_is_rejected(
    directory,
    generation,
):
    _write_record(
        directory,
        {
            "schema_version": routing.ROUTING_SCHEMA_VERSION,
            "generation": generation,
        },
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Invalid registry generation name",
    ):
        routing._read_published_registry_root(directory)


def test_absolute_generation_is_rejected(
    directory,
    tmp_path,
):
    _write_record(
        directory,
        {
            "schema_version": routing.ROUTING_SCHEMA_VERSION,
            "generation": str(tmp_path.resolve()),
        },
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Invalid registry generation name",
    ):
        routing._read_published_registry_root(directory)


def test_missing_destination_is_rejected(directory):
    _write_record(
        directory,
        {
            "schema_version": routing.ROUTING_SCHEMA_VERSION,
            "generation": routing._new_registry_generation_name(),
        },
    )

    with pytest.raises(RegistryMigrationError):
        routing._read_published_registry_root(directory)

    assert _record(directory).is_file()


def test_extra_record_field_is_rejected(directory):
    generation, _ = _generation(directory)

    _write_record(
        directory,
        {
            "schema_version": routing.ROUTING_SCHEMA_VERSION,
            "generation": generation,
            "unexpected": True,
        },
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Invalid registry routing record",
    ):
        routing._read_published_registry_root(directory)


def test_directory_at_record_path_is_rejected(directory):
    path = _record(directory)
    path.mkdir()

    with pytest.raises(
        RegistryMigrationError,
        match="Invalid registry routing file",
    ):
        routing._read_published_registry_root(directory)

    assert path.is_dir()


def test_hardlinked_record_is_rejected(directory):
    generation, _ = _generation(directory)

    routing._publish_registry_root(
        directory,
        generation,
    )

    alias = directory / "routing-alias"

    os.link(
        _record(directory),
        alias,
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Invalid registry routing file",
    ):
        routing._read_published_registry_root(directory)


def test_untrusted_destination_is_rejected(directory):
    import win32security

    generation, destination = _generation(
        directory
    )

    sid = private._current_token_user_sid()

    descriptor = (
        win32security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            (
                private._private_directory_sddl(sid)
                + "(A;;FR;;;WD)"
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

    with pytest.raises(RegistryMigrationError):
        routing._publish_registry_root(
            directory,
            generation,
        )

    assert not _record(directory).exists()


def test_fsync_failure_prevents_publication(
    directory,
    monkeypatch,
):
    generation, destination = _generation(
        directory
    )

    error = OSError("Simulated fsync failure")

    def fail(descriptor):
        raise error

    monkeypatch.setattr(
        routing.os,
        "fsync",
        fail,
    )

    with pytest.raises(
        RegistryMigrationError
    ) as exc_info:
        routing._publish_registry_root(
            directory,
            generation,
        )

    assert exc_info.value.__cause__ is error

    assert not _record(directory).exists()

    assert destination.is_dir()

    assert list(directory.iterdir()) == [
        destination.parent
    ]


def test_rename_failure_prevents_publication(
    directory,
    monkeypatch,
):
    generation, destination = _generation(
        directory
    )

    error = OSError("Simulated rename failure")

    def fail(source, target):
        raise error

    monkeypatch.setattr(
        routing.os,
        "rename",
        fail,
    )

    with pytest.raises(
        RegistryMigrationError
    ) as exc_info:
        routing._publish_registry_root(
            directory,
            generation,
        )

    assert exc_info.value.__cause__ is error

    assert not _record(directory).exists()

    assert destination.is_dir()

    assert list(directory.iterdir()) == [
        destination.parent
    ]


def test_publication_does_not_replace_racing_record(
    directory,
    monkeypatch,
):
    generation, _ = _generation(directory)

    other, other_root = _generation(directory)

    original = routing.os.rename

    competing_record = json.dumps(
        {
            "schema_version": routing.ROUTING_SCHEMA_VERSION,
            "generation": other,
        }
    ).encode("utf-8")

    def competing_rename(source, target):
        with target.open("xb") as stream:
            stream.write(competing_record)

        original(source, target)

    monkeypatch.setattr(
        routing.os,
        "rename",
        competing_rename,
    )

    with pytest.raises(RegistryMigrationError):
        routing._publish_registry_root(
            directory,
            generation,
        )

    assert (
        _record(directory).read_bytes()
        == competing_record
    )

    assert (
        routing._read_published_registry_root(directory)
        == other_root
    )


def test_unpublished_generation_is_not_adopted(directory):
    _, destination = _generation(directory)

    assert destination.is_dir()

    assert (
        routing._read_published_registry_root(directory)
        is None
    )

