import os

import pytest

from contextor.core.private_registry_provisioning import (
    provision_private_registry_root,
)
from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
    _current_token_user_sid,
    create_private_directory,
)


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Windows security descriptor contract",
)


@pytest.fixture
def trusted_base(tmp_path):
    security = pytest.importorskip("win32security")

    user = _current_token_user_sid()

    descriptor = (
        security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            f"O:{user}D:P"
            f"(A;OICI;FA;;;{user})"
            "(A;OICI;FA;;;SY)"
            "(A;OICI;FA;;;BA)",
            1,
        )
    )

    security.SetFileSecurity(
        str(tmp_path),
        security.DACL_SECURITY_INFORMATION,
        descriptor,
    )

    return tmp_path


def test_provisions_state_and_registry_atomically(
    trusted_base,
):
    state = trusted_base / "Contextor"

    registry = provision_private_registry_root(
        state
    )

    assert registry == state / "repositories"
    assert registry.is_dir()

    marker = registry / "marker.json"
    marker.write_text("{}", encoding="utf-8")
    assert marker.read_text(encoding="utf-8") == "{}"


def test_reuses_trusted_state_directory(
    trusted_base,
):
    state = create_private_directory(
        trusted_base,
        "Contextor",
    )

    registry = provision_private_registry_root(
        state
    )

    assert registry.is_dir()


def test_refuses_existing_registry_root(
    trusted_base,
):
    state = create_private_directory(
        trusted_base,
        "Contextor",
    )

    registry = create_private_directory(
        state,
        "repositories",
    )

    marker = registry / "identity.txt"
    marker.write_text(
        "preserved",
        encoding="utf-8",
    )

    with pytest.raises(OSError):
        provision_private_registry_root(state)

    assert marker.read_text(
        encoding="utf-8"
    ) == "preserved"


def test_rejects_unsafe_state_parent(
    trusted_base,
):
    security = pytest.importorskip("win32security")

    state = create_private_directory(
        trusted_base,
        "Contextor",
    )

    user = _current_token_user_sid()

    descriptor = (
        security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            f"O:{user}D:P"
            f"(A;OICI;FA;;;{user})"
            "(A;OICI;FA;;;SY)"
            "(A;OICI;FA;;;BA)"
            "(A;;0x40;;;WD)",
            1,
        )
    )

    security.SetFileSecurity(
        str(state),
        security.DACL_SECURITY_INFORMATION,
        descriptor,
    )

    with pytest.raises(
        PrivateDirectoryError,
        match="mutation rights",
    ):
        provision_private_registry_root(state)

    assert not (state / "repositories").exists()


def test_rejects_relative_state_path():
    with pytest.raises(
        ValueError,
        match="absolute",
    ):
        provision_private_registry_root(
            "relative-state"
        )
