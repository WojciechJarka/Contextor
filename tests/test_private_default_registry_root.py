import os

import pytest

from contextor.core import repository_storage as storage
from contextor.core import windows_user_profile
from contextor.core import windows_private_directory as private


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Requires native Windows ACL",
)


@pytest.fixture
def isolated_profile(tmp_path, monkeypatch):
    security = pytest.importorskip("win32security")

    user = private._current_token_user_sid()

    descriptor = (
        security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            private._private_directory_sddl(user),
            security.SDDL_REVISION_1,
        )
    )

    security.SetNamedSecurityInfo(
        str(tmp_path),
        security.SE_FILE_OBJECT,
        security.DACL_SECURITY_INFORMATION
        | security.PROTECTED_DACL_SECURITY_INFORMATION,
        None,
        None,
        descriptor.GetSecurityDescriptorDacl(),
        None,
    )

    monkeypatch.setattr(
        windows_user_profile,
        "current_windows_user_profile",
        lambda: tmp_path,
    )

    monkeypatch.setattr(
        storage,
        "_legacy_installation_registry_path",
        lambda: tmp_path / "legacy" / "repositories",
    )

    monkeypatch.delenv(
        "CONTEXTOR_REGISTRY_DIR",
        raising=False,
    )

    return tmp_path


def test_fresh_default_creates_private_registry(
    isolated_profile,
):
    expected = (
        isolated_profile
        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
    )

    assert storage._registry_root_before_resolution() == expected
    assert not expected.exists()

    result = storage._resolve_repository_registry_root()

    assert result == expected
    assert private.validate_private_directory(result) == result


def test_existing_private_registry_is_reused(
    isolated_profile,
):
    first = storage._resolve_repository_registry_root()

    marker = first / "marker.json"
    marker.write_bytes(b"preserved")

    second = storage._resolve_repository_registry_root()

    assert second == first
    assert marker.read_bytes() == b"preserved"


def test_invalid_private_registry_is_rejected(
    isolated_profile,
):
    target = (
        isolated_profile
        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
    )
    target.mkdir()

    with pytest.raises(private.PrivateDirectoryError):
        storage._resolve_repository_registry_root()


def test_existing_legacy_registry_blocks_fresh_reset(
    isolated_profile,
):
    legacy = (
        storage._legacy_installation_registry_path()
    )
    legacy.mkdir(parents=True)
    (legacy / "repo.meta.json").write_bytes(b"preserved")

    with pytest.raises(RuntimeError, match="Legacy installation registry"):
        storage._resolve_repository_registry_root()

    with pytest.raises(RuntimeError, match="Legacy installation registry"):
        storage._registry_root_before_resolution()

    assert (legacy / "repo.meta.json").read_bytes() == b"preserved"

    assert not (
        isolated_profile
        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
    ).exists()


def test_state_override_does_not_change_default_registry(
    isolated_profile,
    monkeypatch,
):
    monkeypatch.setenv(
        "CONTEXTOR_STATE_DIR",
        str(isolated_profile / "different-state"),
    )

    expected = (
        isolated_profile
        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
    )

    assert storage._registry_root_before_resolution() == expected
    assert storage._resolve_repository_registry_root() == expected


def test_explicit_registry_override_remains_supported(
    isolated_profile,
    monkeypatch,
):
    configured = isolated_profile / "custom-registry"

    monkeypatch.setenv(
        "CONTEXTOR_REGISTRY_DIR",
        str(configured),
    )

    assert (
        storage._registry_root_before_resolution()
        == configured.absolute()
    )
    assert (
        storage._resolve_repository_registry_root()
        == configured.resolve()
    )

    assert not configured.exists()


def test_public_provider_uses_fresh_private_registry(
    isolated_profile,
    monkeypatch,
):
    monkeypatch.setattr(
        storage,
        "_ensure_registry_runtime_admission",
        lambda: None,
    )
    monkeypatch.setattr(
        storage,
        "_published_registry_root",
        lambda: None,
    )

    expected = (
        isolated_profile
        / storage.PRIVATE_REGISTRY_DIRECTORY_NAME
    )

    assert storage.repository_registry_root() == expected
    assert private.validate_private_directory(expected) == expected
