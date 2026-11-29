
import json
import os
import uuid

import pytest

from contextor.core import registry_admission
from contextor.core import registry_migration as migration
from contextor.core import registry_migration_routing as routing
from contextor.core import registry_process_admission
from contextor.core import repository_storage
from contextor.core import repository_identity
from contextor.core import windows_private_directory as private

from contextor.core.registry_admission import (
    RegistryAdmissionUnavailableError,
)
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
    reason="Requires native Windows registry migration",
)


@pytest.fixture
def migration_domain(tmp_path, monkeypatch):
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

    directory = private.create_private_directory(
        parent,
        "admission",
    )

    source = parent / "source"
    source.mkdir()

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(source),
    )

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

    try:
        yield source, directory, owner
    finally:
        owner._close_at_exit()


@pytest.fixture(autouse=True)
def isolate_registry_process_admission(
    migration_domain,
):
    """Replace ordinary pytest isolation with real isolated routing."""

    yield


def _create_identity(source, repo_root):
    repo_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    repo_id = f"ctx_{uuid.uuid4().hex[:8]}"

    directory = (
        source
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

        (directory / name).write_bytes(
            json.dumps(
                payload,
                indent=2,
            ).encode("utf-8")
        )

    return directory, repo_id


def _snapshot(directory):
    return {
        item.relative_to(directory): item.read_bytes()
        for item in directory.rglob("*")
        if item.is_file()
    }


def _routing_file(directory):
    return directory / routing.ROUTING_FILE_NAME


def _generations(directory):
    return {
        item.name
        for item in directory.iterdir()
        if routing._generation_name_is_valid(
            item.name
        )
    }


def test_legacy_routing_before_migration(
    migration_domain,
):
    source, directory, _ = migration_domain

    assert (
        repository_storage.repository_registry_root()
        == source
    )

    assert not _routing_file(directory).exists()


def test_migration_preserves_payload_and_identity(
    migration_domain,
    tmp_path,
    monkeypatch,
):
    source, directory, _ = migration_domain

    repo = tmp_path / "repository"

    original, repo_id = _create_identity(
        source,
        repo,
    )

    before = _snapshot(source)

    destination = (
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )
    )

    assert _snapshot(source) == before
    assert _snapshot(destination) == before

    assert (
        routing._read_published_registry_root(directory)
        == destination
    )

    assert registry_root_payload_matches(
        inspect_registry_root_for_migration(source),
        inspect_registry_root_for_migration(destination),
    )

    monkeypatch.delenv(
        "CONTEXTOR_REGISTRY_DIR",
        raising=False,
    )

    assert (
        repository_storage.repository_registry_root()
        == destination
    )

    identity, registry_directory = (
        repository_identity.ensure_repository_identity(
            repo
        )
    )

    assert identity.repo_id == repo_id
    assert registry_directory.parent == destination
    assert registry_directory.name == original.name
    assert _snapshot(source) == before


def test_matching_override_is_accepted(
    migration_domain,
    monkeypatch,
):
    destination = (
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )
    )

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(destination),
    )

    assert (
        repository_storage.repository_registry_root()
        == destination
    )


def test_stale_override_is_rejected(
    migration_domain,
):
    source, directory, _ = migration_domain

    destination = (
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )
    )

    assert destination != source

    with pytest.raises(
        RegistryMigrationError,
        match="override conflicts",
    ):
        repository_storage.repository_registry_root()

    assert source.is_dir()

    assert (
        routing._read_published_registry_root(directory)
        == destination
    )


def test_corrupt_routing_never_falls_back(
    migration_domain,
):
    source, directory, _ = migration_domain

    record = _routing_file(directory)
    record.write_bytes(b"invalid routing")

    with pytest.raises(RegistryMigrationError):
        repository_storage.repository_registry_root()

    assert source.is_dir()
    assert record.read_bytes() == b"invalid routing"


def test_runtime_blocks_migration(
    migration_domain,
):
    source, directory, _ = migration_domain

    assert (
        repository_storage.repository_registry_root()
        == source
    )

    with pytest.raises(
        RegistryAdmissionUnavailableError
    ):
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert not _routing_file(directory).exists()
    assert _generations(directory) == set()


def test_exclusive_blocks_runtime_before_routing(
    migration_domain,
    monkeypatch,
):
    def unexpected_routing():
        pytest.fail(
            "Routing reached after admission failure"
        )

    monkeypatch.setattr(
        repository_storage,
        "_published_registry_root",
        unexpected_routing,
    )

    with registry_admission.registry_migration_admission():
        with pytest.raises(
            RegistryAdmissionUnavailableError
        ):
            repository_storage.repository_registry_root()


def test_existing_routing_blocks_second_migration(
    migration_domain,
):
    source, directory, _ = migration_domain

    destination = (
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )
    )

    before = _routing_file(directory).read_bytes()
    generations = _generations(directory)

    with pytest.raises(
        RegistryMigrationError,
        match="already published",
    ):
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert (
        _routing_file(directory).read_bytes()
        == before
    )

    assert _generations(directory) == generations

    assert (
        routing._read_published_registry_root(directory)
        == destination
    )


def test_invalid_source_prevents_generation_creation(
    migration_domain,
):
    source, directory, _ = migration_domain

    marker = source / "unexpected"
    marker.write_bytes(b"preserved")

    with pytest.raises(RegistryMigrationError):
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert marker.read_bytes() == b"preserved"
    assert not _routing_file(directory).exists()
    assert _generations(directory) == set()


def test_missing_source_prevents_generation_creation(
    migration_domain,
    monkeypatch,
    tmp_path,
):
    _, directory, _ = migration_domain

    missing = tmp_path / "missing-registry"

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(missing),
    )

    with pytest.raises(RegistryMigrationError):
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert not missing.exists()
    assert not _routing_file(directory).exists()
    assert _generations(directory) == set()


def test_copy_failure_preserves_routing_and_source(
    migration_domain,
    tmp_path,
    monkeypatch,
):
    source, directory, _ = migration_domain

    _create_identity(
        source,
        tmp_path / "repository",
    )

    before = _snapshot(source)

    error = RegistryMigrationError(
        "Simulated copy failure"
    )

    def fail(source_root, destination_root):
        (destination_root / "partial").write_bytes(
            b"incomplete"
        )

        raise error

    monkeypatch.setattr(
        migration,
        "_copy_registry_payload",
        fail,
    )

    with pytest.raises(
        RegistryMigrationError
    ) as exc_info:
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert exc_info.value is error
    assert _snapshot(source) == before
    assert not _routing_file(directory).exists()
    assert len(_generations(directory)) == 1

    assert (
        repository_storage.repository_registry_root()
        == source
    )


def test_publication_failure_allows_fresh_retry(
    migration_domain,
    tmp_path,
    monkeypatch,
):
    source, directory, _ = migration_domain

    _create_identity(
        source,
        tmp_path / "repository",
    )

    before = _snapshot(source)

    original = migration._publish_registry_root

    error = RegistryMigrationError(
        "Simulated publication failure"
    )

    def fail(admission_directory, generation):
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(
            migration,
            "_publish_registry_root",
            fail,
        )

        with pytest.raises(
            RegistryMigrationError
        ) as exc_info:
            migration.migrate_registry_offline(
                accept_unverified_legacy_payload=True,
            )

        assert exc_info.value is error

    assert (
        migration._publish_registry_root
        is original
    )

    assert _snapshot(source) == before
    assert not _routing_file(directory).exists()

    previous = _generations(directory)

    assert len(previous) == 1

    destination = (
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )
    )

    current = _generations(directory)

    assert previous < current
    assert len(current) == 2

    assert (
        destination.parent.name
        not in previous
    )

    assert _snapshot(source) == before
    assert _snapshot(destination) == before


def test_exclusive_is_held_during_copy_and_publication(
    migration_domain,
    monkeypatch,
):
    original_copy = (
        migration._copy_registry_payload
    )

    original_publish = (
        migration._publish_registry_root
    )

    events = []

    def assert_runtime_blocked():
        with pytest.raises(
            RegistryAdmissionUnavailableError
        ):
            with registry_admission.registry_runtime_admission():
                pytest.fail(
                    "Runtime admitted during migration"
                )

    def checked_copy(source, destination):
        assert_runtime_blocked()
        events.append("copy")

        return original_copy(
            source,
            destination,
        )

    def checked_publish(directory, generation):
        assert_runtime_blocked()
        events.append("publish")

        return original_publish(
            directory,
            generation,
        )

    monkeypatch.setattr(
        migration,
        "_copy_registry_payload",
        checked_copy,
    )

    monkeypatch.setattr(
        migration,
        "_publish_registry_root",
        checked_publish,
    )

    migration.migrate_registry_offline(
        accept_unverified_legacy_payload=True,
    )

    assert events == [
        "copy",
        "publish",
    ]

    with registry_admission.registry_runtime_admission():
        pass


def test_unpublished_generation_is_not_runtime_root(
    migration_domain,
):
    source, directory, _ = migration_domain

    generation = routing._new_registry_generation_name()

    from contextor.core.private_registry_provisioning import (
        provision_private_registry_root,
    )

    destination = provision_private_registry_root(
        directory / generation
    )

    assert destination.is_dir()

    assert (
        repository_storage.repository_registry_root()
        == source
    )

    assert not _routing_file(directory).exists()


def test_source_inside_admission_is_rejected(
    migration_domain,
    monkeypatch,
):
    _, directory, _ = migration_domain

    nested = private.create_private_directory(
        directory,
        "nested-source",
    )

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(nested),
    )

    with pytest.raises(
        RegistryMigrationError,
        match="roots overlap",
    ):
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert nested.is_dir()
    assert not _routing_file(directory).exists()
    assert _generations(directory) == set()


def test_source_symlink_is_rejected_before_publication(
    migration_domain,
    monkeypatch,
    tmp_path,
):
    source, directory, _ = migration_domain

    _create_identity(
        source,
        tmp_path / "repository",
    )

    before = _snapshot(source)

    alias = tmp_path / "registry-alias"

    alias.symlink_to(
        source,
        target_is_directory=True,
    )

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(alias),
    )

    assert alias.resolve() == source.resolve()

    with pytest.raises(
        RegistryMigrationError,
        match="symbolic link|reparse point",
    ):
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert _snapshot(source) == before
    assert alias.is_symlink()
    assert not _routing_file(directory).exists()
    assert _generations(directory) == set()


def test_source_ancestor_symlink_is_rejected(
    migration_domain,
    monkeypatch,
    tmp_path,
):
    source, directory, _ = migration_domain

    _create_identity(
        source,
        tmp_path / "repository",
    )

    before = _snapshot(source)

    alias = tmp_path / "parent-alias"

    alias.symlink_to(
        source.parent,
        target_is_directory=True,
    )

    configured = alias / source.name

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(configured),
    )

    assert configured.resolve() == source.resolve()

    with pytest.raises(
        RegistryMigrationError,
        match="symbolic link|reparse point",
    ):
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert _snapshot(source) == before
    assert not _routing_file(directory).exists()
    assert _generations(directory) == set()


def test_source_parent_traversal_is_rejected(
    migration_domain,
    monkeypatch,
):
    source, directory, _ = migration_domain

    before = _snapshot(source)

    configured = (
        source
        / ".."
        / source.name
    )

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(configured),
    )

    assert configured.resolve() == source.resolve()

    with pytest.raises(
        RegistryMigrationError,
        match="parent traversal",
    ):
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert _snapshot(source) == before
    assert not _routing_file(directory).exists()
    assert _generations(directory) == set()
@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"accept_unverified_legacy_payload": False},
        {"accept_unverified_legacy_payload": None},
        {"accept_unverified_legacy_payload": 1},
        {"accept_unverified_legacy_payload": "true"},
    ],
)
def test_unverified_legacy_payload_requires_explicit_acceptance(
    migration_domain,
    tmp_path,
    monkeypatch,
    kwargs,
):
    source, directory, _ = migration_domain

    _create_identity(
        source,
        tmp_path / "repository",
    )

    before = _snapshot(source)
    admission_before = set(directory.iterdir())

    def unexpected_admission():
        pytest.fail(
            "Migration admission reached without explicit acceptance"
        )

    monkeypatch.setattr(
        registry_admission,
        "registry_migration_admission",
        unexpected_admission,
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Historical registry authenticity is unverified",
    ):
        migration.migrate_registry_offline(**kwargs)

    assert _snapshot(source) == before
    assert set(directory.iterdir()) == admission_before
    assert not _routing_file(directory).exists()
    assert _generations(directory) == set()


def test_explicit_legacy_acceptance_preserves_existing_payload(
    migration_domain,
    tmp_path,
):
    source, directory, _ = migration_domain

    original, repo_id = _create_identity(
        source,
        tmp_path / "repository",
    )

    before = _snapshot(source)

    destination = migration.migrate_registry_offline(
        accept_unverified_legacy_payload=True,
    )

    assert _snapshot(source) == before
    assert _snapshot(destination) == before

    assert (
        routing._read_published_registry_root(directory)
        == destination
    )

    copied_metadata = json.loads(
        (
            destination
            / original.name
            / "repo.meta.json"
        ).read_bytes()
    )

    assert copied_metadata["repo_id"] == repo_id


def test_legacy_acceptance_is_not_persisted_after_failure(
    migration_domain,
    monkeypatch,
):
    source, directory, _ = migration_domain

    marker = source / "unexpected"
    marker.write_bytes(b"preserved")

    with pytest.raises(RegistryMigrationError):
        migration.migrate_registry_offline(
            accept_unverified_legacy_payload=True,
        )

    assert not _routing_file(directory).exists()
    assert _generations(directory) == set()

    def unexpected_admission():
        pytest.fail(
            "Previous acceptance was reused implicitly"
        )

    monkeypatch.setattr(
        registry_admission,
        "registry_migration_admission",
        unexpected_admission,
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Historical registry authenticity is unverified",
    ):
        migration.migrate_registry_offline()

    assert marker.read_bytes() == b"preserved"
    assert not _routing_file(directory).exists()
