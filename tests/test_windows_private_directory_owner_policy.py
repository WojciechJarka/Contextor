import os

import pytest

from contextor.core import windows_private_directory


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Windows security descriptor contract",
)


@pytest.fixture
def security():
    return pytest.importorskip("win32security")


@pytest.fixture
def principals(security):
    current = (
        windows_private_directory._current_token_user_sid()
    )

    system = security.ConvertSidToStringSid(
        security.CreateWellKnownSid(
            security.WinLocalSystemSid
        )
    )

    administrators = security.ConvertSidToStringSid(
        security.CreateWellKnownSid(
            security.WinBuiltinAdministratorsSid
        )
    )

    everyone = security.ConvertSidToStringSid(
        security.CreateWellKnownSid(
            security.WinWorldSid
        )
    )

    assert current != system
    assert current != administrators
    assert current != everyone

    return {
        "current": current,
        "system": system,
        "administrators": administrators,
        "everyone": everyone,
    }


@pytest.mark.parametrize(
    ("owner", "allow_system_owner", "accepted"),
    [
        ("current", False, True),
        ("current", True, True),
        ("system", False, False),
        ("system", True, True),
        ("administrators", False, False),
        ("administrators", True, False),
        ("everyone", False, False),
        ("everyone", True, False),
    ],
)
def test_parent_owner_policy(
    tmp_path,
    monkeypatch,
    security,
    principals,
    owner,
    allow_system_owner,
    accepted,
):
    sddl = (
        f"O:{principals[owner]}"
        "D:P"
        f"(A;;FA;;;{principals['current']})"
        f"(A;;FA;;;{principals['system']})"
        f"(A;;FA;;;{principals['administrators']})"
    )

    descriptor = (
        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            sddl,
            security.SDDL_REVISION_1,
        )
    )

    def read_descriptor(path, information):
        assert path == str(tmp_path)
        assert information == (
            security.OWNER_SECURITY_INFORMATION
            | security.DACL_SECURITY_INFORMATION
        )
        return descriptor

    monkeypatch.setattr(
        security,
        "GetFileSecurity",
        read_descriptor,
    )

    if accepted:
        windows_private_directory._assert_trusted_parent_acl(
            tmp_path,
            allow_system_owner=allow_system_owner,
        )
    else:
        with pytest.raises(
            windows_private_directory.PrivateDirectoryError,
            match="Parent owner",
        ):
            windows_private_directory._assert_trusted_parent_acl(
                tmp_path,
                allow_system_owner=allow_system_owner,
            )


def test_system_owner_remains_rejected_by_default(
    tmp_path,
    monkeypatch,
    security,
    principals,
):
    sddl = (
        f"O:{principals['system']}"
        "D:P"
        f"(A;;FA;;;{principals['current']})"
        f"(A;;FA;;;{principals['system']})"
    )

    descriptor = (
        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            sddl,
            security.SDDL_REVISION_1,
        )
    )

    monkeypatch.setattr(
        security,
        "GetFileSecurity",
        lambda path, information: descriptor,
    )

    with pytest.raises(
        windows_private_directory.PrivateDirectoryError,
        match="Parent owner is not the current user",
    ):
        windows_private_directory._assert_trusted_parent_acl(
            tmp_path
        )


@pytest.mark.parametrize(
    "mutation_right",
    [
        "0x00000002",  # FILE_ADD_FILE
        "0x00000004",  # FILE_ADD_SUBDIRECTORY
        "0x00000040",  # FILE_DELETE_CHILD
        "0x00010000",  # DELETE
        "0x00040000",  # WRITE_DAC
        "0x00080000",  # WRITE_OWNER
    ],
)
def test_system_owner_does_not_bypass_mutation_policy(
    tmp_path,
    monkeypatch,
    security,
    principals,
    mutation_right,
):
    sddl = (
        f"O:{principals['system']}"
        "D:P"
        f"(A;;FA;;;{principals['current']})"
        f"(A;;FA;;;{principals['system']})"
        f"(A;;{mutation_right};;;{principals['everyone']})"
    )

    descriptor = (
        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            sddl,
            security.SDDL_REVISION_1,
        )
    )

    monkeypatch.setattr(
        security,
        "GetFileSecurity",
        lambda path, information: descriptor,
    )

    with pytest.raises(
        windows_private_directory.PrivateDirectoryError,
        match="mutation rights",
    ):
        windows_private_directory._assert_trusted_parent_acl(
            tmp_path,
            allow_system_owner=True,
        )


@pytest.mark.parametrize(
    "allow_system_owner",
    [False, True],
)
def test_create_private_directory_forwards_owner_policy(
    tmp_path,
    monkeypatch,
    allow_system_owner,
):
    class ValidationReached(Exception):
        pass

    calls = []

    def validate(parent, *, allow_system_owner=False):
        calls.append(
            (parent, allow_system_owner)
        )
        raise ValidationReached()

    monkeypatch.setattr(
        windows_private_directory,
        "_assert_trusted_parent_acl",
        validate,
    )

    with pytest.raises(
        windows_private_directory.PrivateDirectoryError
    ) as exc_info:
        windows_private_directory.create_private_directory(
            tmp_path,
            "private-child",
            allow_system_owner=allow_system_owner,
        )

    assert isinstance(
        exc_info.value.__cause__,
        ValidationReached,
    )

    assert calls == [
        (tmp_path, allow_system_owner)
    ]

    assert not (tmp_path / "private-child").exists()
