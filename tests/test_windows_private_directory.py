import os

import pytest

from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
    create_private_directory,
)


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Windows security descriptor contract",
)


@pytest.fixture
def trusted_parent(tmp_path):
    win32security = pytest.importorskip("win32security")

    from contextor.core.windows_private_directory import (
        _current_token_user_sid,
    )

    user = _current_token_user_sid()

    descriptor = (
        win32security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            f"O:{user}D:P"
            f"(A;OICI;FA;;;{user})"
            "(A;OICI;FA;;;SY)"
            "(A;OICI;FA;;;BA)",
            1,
        )
    )

    win32security.SetFileSecurity(
        str(tmp_path),
        win32security.DACL_SECURITY_INFORMATION,
        descriptor,
    )

    return tmp_path


def test_private_directory_is_created_and_writable(trusted_parent):
    target = create_private_directory(
        trusted_parent, "private-registry"
    )

    assert target.is_dir()

    marker = target / "marker.json"
    marker.write_text("{}", encoding="utf-8")
    assert marker.read_text(encoding="utf-8") == "{}"


def test_existing_directory_is_not_adopted(tmp_path):
    target = tmp_path / "existing"
    target.mkdir()

    marker = target / "marker.txt"
    marker.write_text("unchanged", encoding="utf-8")

    with pytest.raises(OSError):
        create_private_directory(tmp_path, "existing")

    assert marker.read_text(
        encoding="utf-8"
    ) == "unchanged"


def test_missing_parent_is_rejected(tmp_path):
    with pytest.raises(PrivateDirectoryError):
        create_private_directory(
            tmp_path / "missing", "private-registry"
        )


@pytest.mark.parametrize(
    "name",
    ["", ".", "..", "a/b", r"a\b", "a:b"],
)
def test_invalid_directory_names_are_rejected(
    tmp_path, name
):
    with pytest.raises(ValueError):
        create_private_directory(tmp_path, name)


def test_created_directory_has_protected_dacl(trusted_parent):
    win32security = pytest.importorskip("win32security")
    win32api = pytest.importorskip("win32api")

    target = create_private_directory(
        trusted_parent, "private-registry"
    )

    information = (
        win32security.OWNER_SECURITY_INFORMATION
        | win32security.DACL_SECURITY_INFORMATION
    )

    descriptor = win32security.GetFileSecurity(
        str(target), information
    )

    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(),
        win32security.TOKEN_QUERY,
    )

    current_user = win32security.GetTokenInformation(
        token,
        win32security.TokenUser,
    )[0]

    assert win32security.ConvertSidToStringSid(
        descriptor.GetSecurityDescriptorOwner()
    ) == win32security.ConvertSidToStringSid(
        current_user
    )

    control, _ = descriptor.GetSecurityDescriptorControl()
    assert control & win32security.SE_DACL_PROTECTED

    dacl = descriptor.GetSecurityDescriptorDacl()

    assert dacl is not None
    assert dacl.GetAceCount() == 3

    sid_strings = {
        win32security.ConvertSidToStringSid(
            dacl.GetAce(index)[2]
        )
        for index in range(dacl.GetAceCount())
    }

    assert win32security.ConvertSidToStringSid(
        current_user
    ) in sid_strings

    for index in range(dacl.GetAceCount()):
        ace = dacl.GetAce(index)
        assert (
            ace[0][0]
            == win32security.ACCESS_ALLOWED_ACE_TYPE
        )


def test_parent_with_delete_child_for_everyone_is_rejected(
    tmp_path,
):
    win32security = pytest.importorskip("win32security")

    from contextor.core.windows_private_directory import (
        _current_token_user_sid,
    )

    user = _current_token_user_sid()

    descriptor = (
        win32security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            f"O:{user}D:P"
            f"(A;OICI;FA;;;{user})"
            "(A;OICI;FA;;;SY)"
            "(A;OICI;FA;;;BA)"
            "(A;;0x40;;;WD)",
            1,
        )
    )

    win32security.SetFileSecurity(
        str(tmp_path),
        win32security.DACL_SECURITY_INFORMATION,
        descriptor,
    )

    with pytest.raises(
        PrivateDirectoryError,
        match="mutation rights",
    ):
        create_private_directory(
            tmp_path, "rejected-registry"
        )

    assert not (tmp_path / "rejected-registry").exists()


def test_parent_with_write_dac_for_everyone_is_rejected(
    tmp_path,
):
    win32security = pytest.importorskip("win32security")

    from contextor.core.windows_private_directory import (
        _current_token_user_sid,
    )

    user = _current_token_user_sid()

    descriptor = (
        win32security
        .ConvertStringSecurityDescriptorToSecurityDescriptor(
            f"O:{user}D:P"
            f"(A;OICI;FA;;;{user})"
            "(A;OICI;FA;;;SY)"
            "(A;OICI;FA;;;BA)"
            "(A;;0x40000;;;WD)",
            1,
        )
    )

    win32security.SetFileSecurity(
        str(tmp_path),
        win32security.DACL_SECURITY_INFORMATION,
        descriptor,
    )

    with pytest.raises(
        PrivateDirectoryError,
        match="mutation rights",
    ):
        create_private_directory(
            tmp_path, "rejected-registry"
        )

    assert not (tmp_path / "rejected-registry").exists()
