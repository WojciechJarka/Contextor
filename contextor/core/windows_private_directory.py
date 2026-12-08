"""Create a Windows directory with a protected DACL at creation."""

from __future__ import annotations

import ctypes
import os
import stat
from ctypes import wintypes
from pathlib import Path


class PrivateDirectoryError(OSError):
    """Private directory creation failed."""


class _SecurityAttributes(ctypes.Structure):
    _fields_ = [
        ("nLength", wintypes.DWORD),
        ("lpSecurityDescriptor", ctypes.c_void_p),
        ("bInheritHandle", wintypes.BOOL),
    ]


class _SidAndAttributes(ctypes.Structure):
    _fields_ = [
        ("Sid", ctypes.c_void_p),
        ("Attributes", wintypes.DWORD),
    ]


class _TokenUser(ctypes.Structure):
    _fields_ = [("User", _SidAndAttributes)]


def _current_token_user_sid() -> str:
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)

    kernel.GetCurrentProcess.argtypes = []
    kernel.GetCurrentProcess.restype = ctypes.c_void_p

    advapi.OpenProcessToken.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi.OpenProcessToken.restype = wintypes.BOOL

    advapi.GetTokenInformation.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi.GetTokenInformation.restype = wintypes.BOOL

    advapi.ConvertSidToStringSidW.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi.ConvertSidToStringSidW.restype = wintypes.BOOL

    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.restype = wintypes.BOOL

    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p

    token = ctypes.c_void_p()

    # TOKEN_QUERY
    if not advapi.OpenProcessToken(
        kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        # TokenUser information class
        required = wintypes.DWORD()

        advapi.GetTokenInformation(
            token, 1, None, 0, ctypes.byref(required)
        )

        if required.value < ctypes.sizeof(_TokenUser):
            raise PrivateDirectoryError(
                "Cannot determine token user SID"
            )

        buffer = ctypes.create_string_buffer(required.value)

        if not advapi.GetTokenInformation(
            token,
            1,
            buffer,
            required.value,
            ctypes.byref(required),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        token_user = ctypes.cast(
            buffer, ctypes.POINTER(_TokenUser)
        ).contents

        sid_string = ctypes.c_void_p()

        if not advapi.ConvertSidToStringSidW(
            token_user.User.Sid,
            ctypes.byref(sid_string),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        try:
            return ctypes.wstring_at(sid_string.value)
        finally:
            kernel.LocalFree(sid_string)

    finally:
        kernel.CloseHandle(token)


def _assert_filesystem_object_acl(
    parent: Path,
    *,
    allow_system_owner: bool = False,
    existing_ancestor: bool = False,
) -> None:
    """Check one filesystem object against the selected ACL policy.

    Immediate parents require the current user as owner, or
    SYSTEM when explicitly allowed. Existing ancestors use
    the separate owner and access policy. This checks only
    one object and gives no atomic path-replacement guarantee.
    """
    import win32api
    import win32security

    security = win32security

    descriptor = security.GetFileSecurity(
        str(parent),
        security.OWNER_SECURITY_INFORMATION
        | security.DACL_SECURITY_INFORMATION,
    )

    owner = descriptor.GetSecurityDescriptorOwner()
    control, _ = descriptor.GetSecurityDescriptorControl()
    dacl = descriptor.GetSecurityDescriptorDacl()

    if (
        owner is None
        or not (control & security.SE_DACL_PRESENT)
        or dacl is None
    ):
        raise PrivateDirectoryError(
            "Parent has an incomplete or NULL DACL"
        )

    current_user = security.ConvertStringSidToSid(
        _current_token_user_sid()
    )

    current_sid = security.ConvertSidToStringSid(
        current_user
    )

    system_sid = security.ConvertSidToStringSid(
        security.CreateWellKnownSid(
            security.WinLocalSystemSid
        )
    )

    administrators_sid = security.ConvertSidToStringSid(
        security.CreateWellKnownSid(
            security.WinBuiltinAdministratorsSid
        )
    )

    trusted = {
        current_sid,
        system_sid,
        administrators_sid,
    }

    owner_sid = security.ConvertSidToStringSid(owner)

    if existing_ancestor:
        if owner_sid not in trusted:
            installer_sid, _, _ = security.LookupAccountName(
                None,
                r"NT SERVICE\TrustedInstaller",
            )
            installer_sid = security.ConvertSidToStringSid(
                installer_sid
            )

            if owner_sid != installer_sid:
                raise PrivateDirectoryError(
                    "Ancestor owner is not trusted"
                )

            trusted.add(installer_sid)

    elif owner_sid != current_sid:
        if not allow_system_owner:
            raise PrivateDirectoryError(
                "Parent owner is not the current user"
            )

        if owner_sid != system_sid:
            raise PrivateDirectoryError(
                "Parent owner is neither the current user nor SYSTEM"
            )

    # Only read, traverse and execute permissions
    # are acceptable for untrusted principals.
    # These are Windows file-object access masks.
    harmless = (
        0x00000001  # FILE_LIST_DIRECTORY
        | 0x00000008  # FILE_READ_EA
        | 0x00000020  # FILE_TRAVERSE
        | 0x00000080  # FILE_READ_ATTRIBUTES
        | 0x00020000  # READ_CONTROL
        | 0x00100000  # SYNCHRONIZE
        | 0x80000000  # GENERIC_READ
        | 0x20000000  # GENERIC_EXECUTE
    )

    if existing_ancestor:
        import ntsecuritycon

        harmless |= (
            ntsecuritycon.FILE_ADD_FILE
            | ntsecuritycon.FILE_ADD_SUBDIRECTORY
        )

    for index in range(dacl.GetAceCount()):
        ace = dacl.GetAce(index)
        ace_type, ace_flags = ace[0]

        if ace_type != security.ACCESS_ALLOWED_ACE_TYPE:
            raise PrivateDirectoryError(
                "Parent contains an unsupported ACE type"
            )

        if ace_flags & security.INHERIT_ONLY_ACE:
            continue

        mask = ace[1]
        sid = security.ConvertSidToStringSid(ace[2])

        if sid in trusted:
            continue

        if mask & ~harmless:
            raise PrivateDirectoryError(
                "Parent grants mutation rights to "
                "an untrusted principal"
            )


def _assert_trusted_parent_acl(
    parent: Path,
    *,
    allow_system_owner: bool = False,
) -> None:
    """Reject unauthorized mutation of the immediate parent."""
    _assert_filesystem_object_acl(
        parent,
        allow_system_owner=allow_system_owner,
    )


def _assert_existing_ancestor_acl(
    ancestor: Path,
) -> None:
    """Reject unauthorized mutation of an existing path component."""
    _assert_filesystem_object_acl(
        ancestor,
        existing_ancestor=True,
    )


def _private_directory_sddl(user_sid: str) -> str:
    """Return the canonical private-directory security policy."""
    return (
        f"O:{user_sid}"
        "D:P"
        f"(A;OICI;FA;;;{user_sid})"
        "(A;OICI;FA;;;SY)"
        "(A;OICI;FA;;;BA)"
    )


def create_private_directory(
    parent: str | Path,
    name: str,
    *,
    allow_system_owner: bool = False,
) -> Path:
    """
    Create a new directory with a protected Windows DACL.

    The caller must independently verify that the parent
    and its ancestors are trusted and cannot be replaced
    by an unauthorized principal.

    SYSTEM ownership of the parent is accepted only
    when explicitly enabled by the caller. All other
    parent security requirements remain unchanged.

    Existing directories are never adopted or modified.
    This function does not authorize registry migration.
    """
    if os.name != "nt":
        raise PrivateDirectoryError(
            "Private Windows directory requires Windows"
        )

    if (
        not isinstance(name, str)
        or not name
        or name in (".", "..")
        or Path(name).name != name
        or "/" in name
        or "\\" in name
        or ":" in name
        or "\x00" in name
    ):
        raise ValueError("Invalid directory name")

    parent_path = Path(parent).expanduser()

    if not parent_path.is_absolute():
        raise ValueError("Parent directory must be absolute")

    if (
        not parent_path.is_dir()
        or parent_path.is_symlink()
        or parent_path.is_junction()
    ):
        raise PrivateDirectoryError(
            "Parent is not a plain existing directory"
        )

    try:
        _assert_trusted_parent_acl(
            parent_path,
            allow_system_owner=allow_system_owner,
        )
    except PrivateDirectoryError:
        raise
    except Exception as exc:
        raise PrivateDirectoryError(
            "Cannot verify parent directory security"
        ) from exc

    target = parent_path / name

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)

    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = (
        wintypes.BOOL
    )

    kernel.CreateDirectoryW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.POINTER(_SecurityAttributes),
    ]
    kernel.CreateDirectoryW.restype = wintypes.BOOL

    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p

    user_sid = _current_token_user_sid()

    # SY and BA are Windows-defined well-known SDDL aliases.
    # D:P prevents inheritance of the parent's DACL.
    # OI/CI propagates the chosen ACL to ordinary children.
    sddl = _private_directory_sddl(user_sid)

    descriptor = ctypes.c_void_p()

    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        sddl,
        1,
        ctypes.byref(descriptor),
        None,
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        attributes = _SecurityAttributes(
            ctypes.sizeof(_SecurityAttributes),
            descriptor,
            False,
        )

        if not kernel.CreateDirectoryW(
            str(target),
            ctypes.byref(attributes),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        return target

    finally:
        kernel.LocalFree(descriptor)


def validate_private_directory(
    path: str | Path,
) -> Path:
    """Validate an existing directory against the creation policy.

    This operation is read-only. It never repairs or changes ACLs.

    The caller remains responsible for ancestor trust and
    protection against concurrent path replacement.
    """
    if os.name != "nt":
        raise PrivateDirectoryError(
            "Private Windows directory requires Windows"
        )

    import win32security

    security = win32security
    directory = Path(path)

    if not directory.is_absolute():
        raise ValueError(
            "Private directory must be absolute"
        )

    try:
        metadata = directory.lstat()

        if (
            not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_file_attributes
            & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise PrivateDirectoryError(
                "Private directory is not a plain directory"
            )

        descriptor = security.GetFileSecurity(
            str(directory),
            security.OWNER_SECURITY_INFORMATION
            | security.DACL_SECURITY_INFORMATION,
        )

        user_sid = _current_token_user_sid()

        owner = descriptor.GetSecurityDescriptorOwner()
        control, _ = descriptor.GetSecurityDescriptorControl()
        dacl = descriptor.GetSecurityDescriptorDacl()

        if (
            owner is None
            or security.ConvertSidToStringSid(owner)
            != user_sid
        ):
            raise PrivateDirectoryError(
                "Private directory owner is not the current user"
            )

        if (
            not control & security.SE_DACL_PRESENT
            or dacl is None
        ):
            raise PrivateDirectoryError(
                "Private directory has an incomplete or NULL DACL"
            )

        if not control & security.SE_DACL_PROTECTED:
            raise PrivateDirectoryError(
                "Private directory DACL is not protected"
            )

        expected_descriptor = (
            security.ConvertStringSecurityDescriptorToSecurityDescriptor(
                _private_directory_sddl(user_sid),
                security.SDDL_REVISION_1,
            )
        )

        expected_dacl = (
            expected_descriptor.GetSecurityDescriptorDacl()
        )

        def ace_signature(acl, index):
            ace = acl.GetAce(index)
            ace_type, ace_flags = ace[0]

            if ace_type != security.ACCESS_ALLOWED_ACE_TYPE:
                raise PrivateDirectoryError(
                    "Private directory contains an unsupported ACE type"
                )

            return (
                ace_type,
                ace_flags,
                ace[1],
                security.ConvertSidToStringSid(ace[2]),
            )

        actual_aces = sorted(
            ace_signature(dacl, index)
            for index in range(dacl.GetAceCount())
        )

        expected_aces = sorted(
            ace_signature(expected_dacl, index)
            for index in range(expected_dacl.GetAceCount())
        )

        if actual_aces != expected_aces:
            raise PrivateDirectoryError(
                "Private directory DACL differs from creation policy"
            )

    except PrivateDirectoryError:
        raise
    except Exception as exc:
        raise PrivateDirectoryError(
            "Cannot verify private directory security"
        ) from exc

    return directory


def ensure_private_directory(
    parent: str | Path,
    name: str,
    *,
    allow_system_owner: bool = False,
) -> Path:
    """Create or validate a private directory without repairing it.

    Ancestor trust remains the caller's responsibility.
    """
    try:
        directory = create_private_directory(
            parent,
            name,
            allow_system_owner=allow_system_owner,
        )
    except PrivateDirectoryError:
        raise
    except OSError as exc:
        from winerror import ERROR_ALREADY_EXISTS

        if getattr(exc, "winerror", None) != ERROR_ALREADY_EXISTS:
            raise

        directory = Path(parent).expanduser() / name

    return validate_private_directory(directory)
