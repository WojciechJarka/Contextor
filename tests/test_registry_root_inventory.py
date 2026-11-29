
import json
import shutil
import uuid

import pytest

from contextor.core.registry_migration_inventory import (
    REGISTRY_JSON_FILES,
    RegistryMigrationError,
)

from contextor.core import registry_root_inventory as inventory


def _create_repository(
    registry_root,
    repo_root,
    *,
    repo_id=None,
):
    repo_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    if repo_id is None:
        repo_id = f"ctx_{uuid.uuid4().hex[:8]}"

    directory = (
        registry_root
        / f"{repo_root.name}__{repo_id}"
    )

    directory.mkdir(
        parents=True,
        exist_ok=False,
    )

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

        (directory / name).write_text(
            json.dumps(payload),
            encoding="utf-8",
        )

    return directory


@pytest.fixture
def registry_root(tmp_path):
    root = tmp_path / "registry"
    root.mkdir()
    return root


def test_empty_registry_is_valid(registry_root):
    result = (
        inventory.inspect_registry_root_for_migration(
            registry_root
        )
    )

    assert result.directory == registry_root
    assert result.repositories == ()


def test_missing_registry_is_rejected(tmp_path):
    with pytest.raises(RegistryMigrationError):
        inventory.inspect_registry_root_for_migration(
            tmp_path / "missing"
        )


def test_inventory_aggregates_all_identities(
    registry_root,
    tmp_path,
):
    second = _create_repository(
        registry_root,
        tmp_path / "second",
    )

    first = _create_repository(
        registry_root,
        tmp_path / "first",
    )

    result = (
        inventory.inspect_registry_root_for_migration(
            registry_root
        )
    )

    assert tuple(
        item.directory
        for item in result.repositories
    ) == (first, second)

    for item in result.repositories:
        assert {
            evidence.name
            for evidence in item.files
        } == REGISTRY_JSON_FILES


def test_unexpected_root_file_is_rejected(
    registry_root,
):
    unexpected = registry_root / "unexpected"
    unexpected.write_bytes(b"preserved")

    with pytest.raises(RegistryMigrationError):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )

    assert unexpected.read_bytes() == b"preserved"


def test_invalid_identity_directory_is_rejected(
    registry_root,
):
    (registry_root / "unexpected").mkdir()

    with pytest.raises(RegistryMigrationError):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )


def test_duplicate_repository_identifier_is_rejected(
    registry_root,
    tmp_path,
):
    repo_id = f"ctx_{uuid.uuid4().hex[:8]}"

    _create_repository(
        registry_root,
        tmp_path / "first",
        repo_id=repo_id,
    )

    _create_repository(
        registry_root,
        tmp_path / "second",
        repo_id=repo_id,
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Duplicate repository identity identifier",
    ):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )


def test_duplicate_repository_root_is_rejected(
    registry_root,
    tmp_path,
):
    repo_root = tmp_path / "repository"

    _create_repository(
        registry_root,
        repo_root,
    )

    _create_repository(
        registry_root,
        repo_root,
    )

    with pytest.raises(
        RegistryMigrationError,
        match="Duplicate repository root",
    ):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )


def test_missing_payload_rejects_entire_registry(
    registry_root,
    tmp_path,
):
    _create_repository(
        registry_root,
        tmp_path / "first",
    )

    invalid = _create_repository(
        registry_root,
        tmp_path / "second",
    )

    (invalid / "module_slots.json").unlink()

    with pytest.raises(
        RegistryMigrationError,
        match="missing required files",
    ):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )


def test_pending_transaction_rejects_entire_registry(
    registry_root,
    tmp_path,
):
    directory = _create_repository(
        registry_root,
        tmp_path / "repository",
    )

    marker = directory / "transaction.tmp"
    marker.write_bytes(b"preserved")

    with pytest.raises(
        RegistryMigrationError,
        match="unfinished transaction",
    ):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )

    assert marker.read_bytes() == b"preserved"


def test_unknown_identity_file_is_rejected(
    registry_root,
    tmp_path,
):
    directory = _create_repository(
        registry_root,
        tmp_path / "repository",
    )

    unknown = directory / "unknown"
    unknown.write_bytes(b"preserved")

    with pytest.raises(
        RegistryMigrationError,
        match="unexpected files",
    ):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )

    assert unknown.read_bytes() == b"preserved"


def test_inventory_is_read_only(
    registry_root,
    tmp_path,
):
    directory = _create_repository(
        registry_root,
        tmp_path / "repository",
    )

    lock = directory / ".lock"
    lock.write_bytes(b"preserved")

    before = {
        file.relative_to(registry_root): file.read_bytes()
        for file in registry_root.rglob("*")
        if file.is_file()
    }

    result = (
        inventory.inspect_registry_root_for_migration(
            registry_root
        )
    )

    after = {
        file.relative_to(registry_root): file.read_bytes()
        for file in registry_root.rglob("*")
        if file.is_file()
    }

    assert after == before

    assert {
        item.name
        for item in result.repositories[0].files
    } == REGISTRY_JSON_FILES


def test_payload_matches_across_physical_locations(
    registry_root,
    tmp_path,
):
    directory = _create_repository(
        registry_root,
        tmp_path / "repository",
    )

    (directory / ".lock").write_bytes(
        b"source lock"
    )

    destination = tmp_path / "destination"

    shutil.copytree(
        registry_root,
        destination,
        ignore=shutil.ignore_patterns(".lock"),
    )

    first = (
        inventory.inspect_registry_root_for_migration(
            registry_root
        )
    )

    second = (
        inventory.inspect_registry_root_for_migration(
            destination
        )
    )

    assert first.directory != second.directory
    assert first != second

    assert inventory.registry_root_payload_matches(
        first,
        second,
    )


def test_payload_difference_is_detected(
    registry_root,
    tmp_path,
):
    directory = _create_repository(
        registry_root,
        tmp_path / "repository",
    )

    destination = tmp_path / "destination"

    shutil.copytree(
        registry_root,
        destination,
    )

    changed = (
        destination
        / directory.name
        / "module_slots.json"
    )

    changed.write_text(
        json.dumps({
            "schema_version": 1,
            "additional_value": True,
        }),
        encoding="utf-8",
    )

    first = (
        inventory.inspect_registry_root_for_migration(
            registry_root
        )
    )

    second = (
        inventory.inspect_registry_root_for_migration(
            destination
        )
    )

    assert not inventory.registry_root_payload_matches(
        first,
        second,
    )


def test_missing_identity_is_detected_by_comparison(
    registry_root,
    tmp_path,
):
    _create_repository(
        registry_root,
        tmp_path / "repository",
    )

    destination = tmp_path / "destination"
    destination.mkdir()

    first = (
        inventory.inspect_registry_root_for_migration(
            registry_root
        )
    )

    second = (
        inventory.inspect_registry_root_for_migration(
            destination
        )
    )

    assert not inventory.registry_root_payload_matches(
        first,
        second,
    )


def test_metadata_change_is_detected(
    registry_root,
    tmp_path,
    monkeypatch,
):
    directory = _create_repository(
        registry_root,
        tmp_path / "repository",
    )

    original = (
        inventory.inspect_registry_for_migration
    )

    def changed_inventory(repo_root, registry_directory):
        metadata = (
            directory / "repo.meta.json"
        )

        payload = json.loads(
            metadata.read_bytes()
        )

        payload["additional_value"] = True

        metadata.write_text(
            json.dumps(payload),
            encoding="utf-8",
        )

        return original(
            repo_root,
            registry_directory,
        )

    monkeypatch.setattr(
        inventory,
        "inspect_registry_for_migration",
        changed_inventory,
    )

    with pytest.raises(
        RegistryMigrationError,
        match="metadata changed during root inventory",
    ):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )


def test_root_entry_change_is_detected(
    registry_root,
    tmp_path,
    monkeypatch,
):
    _create_repository(
        registry_root,
        tmp_path / "repository",
    )

    original = (
        inventory.inspect_registry_for_migration
    )

    def changed_inventory(repo_root, registry_directory):
        result = original(
            repo_root,
            registry_directory,
        )

        (registry_root / "unexpected").mkdir()

        return result

    monkeypatch.setattr(
        inventory,
        "inspect_registry_for_migration",
        changed_inventory,
    )

    with pytest.raises(
        RegistryMigrationError,
        match="entries changed during inventory",
    ):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )


def test_relative_metadata_root_is_rejected(
    registry_root,
    tmp_path,
):
    directory = _create_repository(
        registry_root,
        tmp_path / "repository",
    )

    metadata = directory / "repo.meta.json"

    payload = json.loads(
        metadata.read_bytes()
    )

    payload["root_path"] = "relative-repository"

    metadata.write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    with pytest.raises(
        RegistryMigrationError,
        match="invalid root path",
    ):
        inventory.inspect_registry_root_for_migration(
            registry_root
        )


def test_mixed_full_and_metadata_only_registry(
    registry_root,
    tmp_path,
):
    complete = _create_repository(
        registry_root,
        tmp_path / "complete",
    )

    metadata_only = _create_repository(
        registry_root,
        tmp_path / "metadata_only",
    )

    for name in REGISTRY_JSON_FILES - {"repo.meta.json"}:
        (metadata_only / name).unlink()

    (metadata_only / ".lock").write_bytes(b"")

    result = inventory.inspect_registry_root_for_migration(
        registry_root
    )

    assert len(result.repositories) == 2

    files_by_directory = {
        item.directory.name: {
            evidence.name for evidence in item.files
        }
        for item in result.repositories
    }

    assert files_by_directory[complete.name] == (
        REGISTRY_JSON_FILES
    )
    assert files_by_directory[metadata_only.name] == {
        "repo.meta.json"
    }


def test_metadata_only_identity_is_required_for_payload_match(
    registry_root,
    tmp_path,
):
    _create_repository(
        registry_root,
        tmp_path / "complete",
    )

    metadata_only = _create_repository(
        registry_root,
        tmp_path / "metadata_only",
    )

    for name in REGISTRY_JSON_FILES - {"repo.meta.json"}:
        (metadata_only / name).unlink()

    destination = tmp_path / "destination"

    shutil.copytree(
        registry_root,
        destination,
    )

    first = inventory.inspect_registry_root_for_migration(
        registry_root
    )

    second = inventory.inspect_registry_root_for_migration(
        destination
    )

    assert inventory.registry_root_payload_matches(
        first,
        second,
    )

    shutil.rmtree(
        destination / metadata_only.name
    )

    incomplete = inventory.inspect_registry_root_for_migration(
        destination
    )

    assert not inventory.registry_root_payload_matches(
        first,
        incomplete,
    )
