import os

import pytest

from contextor.core import windows_private_directory as private


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Windows private directory security contract",
)


@pytest.fixture
def security():
    return pytest.importorskip("win32security")


@pytest.fixture
def principals(security):
    return {
        "current": private._current_token_user_sid(),
        "system": security.ConvertSidToStringSid(
            security.CreateWellKnownSid(
                security.WinLocalSystemSid
            )
        ),
        "administrators": security.ConvertSidToStringSid(
            security.CreateWellKnownSid(
                security.WinBuiltinAdministratorsSid
            )
        ),
        "everyone": security.ConvertSidToStringSid(
            security.CreateWellKnownSid(
                security.WinWorldSid
            )
        ),
    }


def _descriptor(security, sddl):
    return (
        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            sddl,
            security.SDDL_REVISION_1,
        )
    )


def _install_descriptor(
    monkeypatch,
    security,
    descriptor,
):
    monkeypatch.setattr(
        security,
        "GetFileSecurity",
        lambda path, information: descriptor,
    )


def _canonical_aces(principals):
    return [
        f"(A;OICI;FA;;;{principals['current']})",
        "(A;OICI;FA;;;SY)",
        "(A;OICI;FA;;;BA)",
    ]


def _sddl(owner, aces, *, protected=True):
    return (
        f"O:{owner}"
        + ("D:P" if protected else "D:")
        + "".join(aces)
    )


def test_accepts_canonical_descriptor(
    tmp_path,
    monkeypatch,
    security,
    principals,
):
    descriptor = _descriptor(
        security,
        _sddl(
            principals["current"],
            _canonical_aces(principals),
        ),
    )

    _install_descriptor(
        monkeypatch, security, descriptor
    )

    assert private.validate_private_directory(
        tmp_path
    ) == tmp_path


def test_accepts_reordered_allow_aces(
    tmp_path,
    monkeypatch,
    security,
    principals,
):
    descriptor = _descriptor(
        security,
        _sddl(
            principals["current"],
            list(reversed(_canonical_aces(principals))),
        ),
    )

    _install_descriptor(
        monkeypatch, security, descriptor
    )

    assert private.validate_private_directory(
        tmp_path
    ) == tmp_path


@pytest.mark.parametrize(
    "owner",
    ["system", "administrators", "everyone"],
)
def test_rejects_other_owner(
    tmp_path,
    monkeypatch,
    security,
    principals,
    owner,
):
    if principals[owner] == principals["current"]:
        pytest.skip(
            "Alternative owner equals current token SID"
        )

    descriptor = _descriptor(
        security,
        _sddl(
            principals[owner],
            _canonical_aces(principals),
        ),
    )

    _install_descriptor(
        monkeypatch, security, descriptor
    )

    with pytest.raises(
        private.PrivateDirectoryError,
        match="owner",
    ):
        private.validate_private_directory(tmp_path)


def test_rejects_unprotected_dacl(
    tmp_path,
    monkeypatch,
    security,
    principals,
):
    descriptor = _descriptor(
        security,
        _sddl(
            principals["current"],
            _canonical_aces(principals),
            protected=False,
        ),
    )

    _install_descriptor(
        monkeypatch, security, descriptor
    )

    with pytest.raises(
        private.PrivateDirectoryError,
        match="not protected",
    ):
        private.validate_private_directory(tmp_path)


@pytest.mark.parametrize(
    "variant",
    [
        "missing",
        "duplicate",
        "extra_read",
        "extra_write",
        "changed_mask",
        "changed_inheritance",
    ],
)
def test_rejects_noncanonical_acl(
    tmp_path,
    monkeypatch,
    security,
    principals,
    variant,
):
    aces = _canonical_aces(principals)

    if variant == "missing":
        aces.pop()
    elif variant == "duplicate":
        aces.append(aces[0])
    elif variant == "extra_read":
        aces.append(
            f"(A;;FR;;;{principals['everyone']})"
        )
    elif variant == "extra_write":
        aces.append(
            f"(A;;FA;;;{principals['everyone']})"
        )
    elif variant == "changed_mask":
        aces[0] = (
            f"(A;OICI;FR;;;{principals['current']})"
        )
    elif variant == "changed_inheritance":
        aces[0] = (
            f"(A;;FA;;;{principals['current']})"
        )

    descriptor = _descriptor(
        security,
        _sddl(principals["current"], aces),
    )

    _install_descriptor(
        monkeypatch, security, descriptor
    )

    with pytest.raises(
        private.PrivateDirectoryError,
        match="differs from creation policy",
    ):
        private.validate_private_directory(tmp_path)


def test_rejects_deny_ace(
    tmp_path,
    monkeypatch,
    security,
    principals,
):
    aces = [
        f"(D;;FW;;;{principals['everyone']})",
        *_canonical_aces(principals),
    ]

    descriptor = _descriptor(
        security,
        _sddl(principals["current"], aces),
    )

    _install_descriptor(
        monkeypatch, security, descriptor
    )

    with pytest.raises(
        private.PrivateDirectoryError,
        match="unsupported ACE type",
    ):
        private.validate_private_directory(tmp_path)


def test_rejects_null_dacl(
    tmp_path,
    monkeypatch,
    security,
    principals,
):
    descriptor = _descriptor(
        security,
        f"O:{principals['current']}D:NO_ACCESS_CONTROL",
    )

    _install_descriptor(
        monkeypatch, security, descriptor
    )

    with pytest.raises(
        private.PrivateDirectoryError,
        match="NULL DACL",
    ):
        private.validate_private_directory(tmp_path)


def test_rejects_missing_dacl(
    tmp_path,
    monkeypatch,
    security,
    principals,
):
    descriptor = _descriptor(
        security,
        f"O:{principals['current']}",
    )

    _install_descriptor(
        monkeypatch, security, descriptor
    )

    with pytest.raises(
        private.PrivateDirectoryError,
        match="incomplete or NULL DACL",
    ):
        private.validate_private_directory(tmp_path)


def test_rejects_relative_path():
    with pytest.raises(
        ValueError,
        match="absolute",
    ):
        private.validate_private_directory(
            "relative-directory"
        )


def test_rejects_missing_directory(tmp_path):
    path = tmp_path / "missing"

    with pytest.raises(private.PrivateDirectoryError):
        private.validate_private_directory(path)

    assert not path.exists()


def test_rejects_regular_file(tmp_path):
    path = tmp_path / "file"
    path.write_bytes(b"unchanged")

    with pytest.raises(
        private.PrivateDirectoryError,
        match="not a plain directory",
    ):
        private.validate_private_directory(path)

    assert path.read_bytes() == b"unchanged"


def test_rejects_directory_reparse_point(
    tmp_path,
    monkeypatch,
):
    import stat
    from pathlib import Path
    from types import SimpleNamespace

    monkeypatch.setattr(
        Path,
        "lstat",
        lambda self: SimpleNamespace(
            st_mode=stat.S_IFDIR,
            st_file_attributes=(
                stat.FILE_ATTRIBUTE_REPARSE_POINT
            ),
        ),
    )

    with pytest.raises(
        private.PrivateDirectoryError,
        match="not a plain directory",
    ):
        private.validate_private_directory(tmp_path)


def test_descriptor_read_failure_is_fail_closed(
    tmp_path,
    monkeypatch,
    security,
):
    def fail_read(*args):
        raise OSError("descriptor unavailable")

    monkeypatch.setattr(
        security,
        "GetFileSecurity",
        fail_read,
    )

    with pytest.raises(
        private.PrivateDirectoryError,
        match="Cannot verify private directory security",
    ) as exc_info:
        private.validate_private_directory(tmp_path)

    assert isinstance(
        exc_info.value.__cause__,
        OSError,
    )


def test_accepts_actually_created_private_directory(
    tmp_path,
    security,
    principals,
):
    parent = tmp_path / "trusted-parent"
    parent.mkdir()

    parent_descriptor = _descriptor(
        security,
        _sddl(
            principals["current"],
            _canonical_aces(principals),
        ),
    )

    parent_dacl = (
        parent_descriptor.GetSecurityDescriptorDacl()
    )

    assert parent_dacl is not None

    security.SetNamedSecurityInfo(
        str(parent),
        security.SE_FILE_OBJECT,
        security.DACL_SECURITY_INFORMATION
        | security.PROTECTED_DACL_SECURITY_INFORMATION,
        None,
        None,
        parent_dacl,
        None,
    )

    private._assert_trusted_parent_acl(parent)

    child = private.create_private_directory(
        parent,
        "private-child",
    )

    information = (
        security.OWNER_SECURITY_INFORMATION
        | security.DACL_SECURITY_INFORMATION
    )

    before = (
        security.GetFileSecurity(
            str(child),
            information,
        )
        .GetSecurityDescriptorBinaryForm()
    )

    assert private.validate_private_directory(
        child
    ) == child

    after = (
        security.GetFileSecurity(
            str(child),
            information,
        )
        .GetSecurityDescriptorBinaryForm()
    )

    assert after == before
