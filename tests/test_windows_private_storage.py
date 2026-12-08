"""Contract tests for the Windows private storage resolver."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from contextor.core.windows_private_directory import (
    PrivateDirectoryError,
)
from contextor.core.windows_private_storage import (
    APPLICATION_DIRECTORY_NAME,
    PRIVATE_STORAGE_DIRECTORY_NAME,
    private_storage_path,
    provision_private_storage,
    windows_application_data_directory,
)


_WINDOWS_ONLY = pytest.mark.skipif(
    os.name != "nt",
    reason="Requires the native Windows known-folder API",
)
_OVERRIDES = (
    "APPDATA",
    "LOCALAPPDATA",
    "USERPROFILE",
    "CONTEXTOR_STATE_DIR",
    "CONTEXTOR_CACHE_DIR",
    "CONTEXTOR_REGISTRY_DIR",
)


def test_non_windows_fails_closed(monkeypatch):
    from contextor.core import windows_private_storage

    monkeypatch.setattr(windows_private_storage.os, "name", "posix")
    with pytest.raises(PrivateDirectoryError, match="requires Windows"):
        windows_application_data_directory()


@_WINDOWS_ONLY
def test_matches_known_folder_for_current_token_without_creation():
    import win32api
    import win32con
    import win32security
    from win32com.shell import shell

    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(),
        win32con.TOKEN_QUERY
        | win32con.TOKEN_IMPERSONATE
        | win32con.TOKEN_DUPLICATE,
    )
    try:
        expected = Path(shell.SHGetKnownFolderPath(
            shell.FOLDERID_RoamingAppData, 0, token
        ))
    finally:
        token.Close()

    target = private_storage_path()
    assert windows_application_data_directory() == expected
    assert target == (
        expected / APPLICATION_DIRECTORY_NAME
        / PRIVATE_STORAGE_DIRECTORY_NAME
    )
    assert expected.is_dir()


@_WINDOWS_ONLY
@pytest.mark.parametrize("variable", _OVERRIDES)
def test_environment_override_does_not_redirect(
    monkeypatch, tmp_path, variable
):
    expected = private_storage_path()
    override = tmp_path / variable.lower()
    monkeypatch.setenv(variable, str(override))
    assert private_storage_path() == expected
    assert not override.exists()


def _read_child(environment):
    program = """
import json
import win32api
import win32con
import win32security
from contextor.core.windows_private_storage import private_storage_path
token = win32security.OpenProcessToken(
    win32api.GetCurrentProcess(), win32con.TOKEN_QUERY
)
try:
    sid = win32security.ConvertSidToStringSid(
        win32security.GetTokenInformation(
            token, win32security.TokenUser
        )[0]
    )
finally:
    token.Close()
print(json.dumps({"sid": sid, "path": str(private_storage_path())}))
"""
    completed = subprocess.run(
        [sys.executable, "-B", "-c", program],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return json.loads(completed.stdout)


@_WINDOWS_ONLY
def test_same_token_user_across_processes_with_distinct_overrides(tmp_path):
    import win32api
    import win32con
    import win32security

    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(), win32con.TOKEN_QUERY
    )
    try:
        expected_sid = win32security.ConvertSidToStringSid(
            win32security.GetTokenInformation(
                token, win32security.TokenUser
            )[0]
        )
    finally:
        token.Close()

    expected_path = private_storage_path()
    results = []
    for index in (1, 2):
        environment = os.environ.copy()
        environment.update({
            name: str(tmp_path / str(index) / name.lower())
            for name in _OVERRIDES
        })
        results.append(_read_child(environment))

    assert results == [
        {"sid": expected_sid, "path": str(expected_path)},
        {"sid": expected_sid, "path": str(expected_path)},
    ]


class _Token:
    def __init__(self):
        self.closes = 0

    def Close(self):
        self.closes += 1


@_WINDOWS_ONLY
def test_token_closed_once_on_success(monkeypatch, tmp_path):
    import win32con
    import win32security
    from win32com.shell import shell

    token = _Token()
    calls = []

    def open_token(process, flags):
        calls.append((process, flags))
        return token

    def known_folder(folder, flags, received_token):
        assert folder == shell.FOLDERID_RoamingAppData
        assert flags == 0
        assert received_token is token
        return str(tmp_path)

    monkeypatch.setattr(win32security, "OpenProcessToken", open_token)
    monkeypatch.setattr(shell, "SHGetKnownFolderPath", known_folder)
    assert windows_application_data_directory() == tmp_path
    assert token.closes == 1
    assert len(calls) == 1
    assert calls[0][1] == (
        win32con.TOKEN_QUERY
        | win32con.TOKEN_IMPERSONATE
        | win32con.TOKEN_DUPLICATE
    )


@_WINDOWS_ONLY
def test_token_closed_once_on_known_folder_error(monkeypatch):
    import win32security
    from win32com.shell import shell

    token = _Token()
    monkeypatch.setattr(
        win32security, "OpenProcessToken", lambda *_: token
    )

    def fail(*_):
        raise OSError("known folder unavailable")

    monkeypatch.setattr(shell, "SHGetKnownFolderPath", fail)
    with pytest.raises(PrivateDirectoryError, match="Cannot resolve"):
        windows_application_data_directory()
    assert token.closes == 1


@_WINDOWS_ONLY
def test_open_process_token_error_fails_closed(monkeypatch):
    import win32security

    def fail(*_):
        raise OSError("token unavailable")

    monkeypatch.setattr(win32security, "OpenProcessToken", fail)
    with pytest.raises(PrivateDirectoryError, match="Cannot resolve"):
        windows_application_data_directory()


@_WINDOWS_ONLY
@pytest.mark.parametrize("value", ("", "relative/path"))
def test_empty_or_relative_system_path_fails_closed(
    monkeypatch, value
):
    from win32com.shell import shell

    monkeypatch.setattr(shell, "SHGetKnownFolderPath", lambda *_: value)
    with pytest.raises(PrivateDirectoryError):
        private_storage_path()


@_WINDOWS_ONLY
def test_missing_system_path_fails_without_creation(monkeypatch, tmp_path):
    from win32com.shell import shell

    absent = tmp_path / "absent"
    monkeypatch.setattr(
        shell, "SHGetKnownFolderPath", lambda *_: str(absent)
    )
    with pytest.raises(PrivateDirectoryError):
        private_storage_path()
    assert not absent.exists()


@_WINDOWS_ONLY
def test_reparse_point_fails_closed(monkeypatch, tmp_path):
    from win32com.shell import shell

    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Cannot create a test reparse point: {exc}")

    monkeypatch.setattr(
        shell, "SHGetKnownFolderPath", lambda *_: str(link)
    )
    with pytest.raises(PrivateDirectoryError):
        private_storage_path()


@pytest.fixture
def trusted_base(tmp_path, monkeypatch):
    security = pytest.importorskip("win32security")
    from contextor.core import windows_private_storage as storage
    from contextor.core.windows_private_directory import (
        _current_token_user_sid,
        _private_directory_sddl,
    )

    descriptor = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        _private_directory_sddl(_current_token_user_sid()),
        security.SDDL_REVISION_1,
    )
    security.SetFileSecurity(
        str(tmp_path), security.DACL_SECURITY_INFORMATION, descriptor
    )
    # Pytest's temporary hierarchy is outside the production path policy.
    # Keep the real checks on base, application, and private storage.
    monkeypatch.setattr(
        storage, "_assert_existing_ancestor_acl", lambda ancestor: None
    )
    return tmp_path


def _acl_signature(path):
    import win32security as security

    descriptor = security.GetFileSecurity(
        str(path),
        security.OWNER_SECURITY_INFORMATION
        | security.DACL_SECURITY_INFORMATION,
    )
    control, _ = descriptor.GetSecurityDescriptorControl()
    acl = descriptor.GetSecurityDescriptorDacl()
    return (
        security.ConvertSidToStringSid(
            descriptor.GetSecurityDescriptorOwner()
        ),
        control,
        tuple(
            (
                acl.GetAce(i)[0],
                acl.GetAce(i)[1],
                security.ConvertSidToStringSid(acl.GetAce(i)[2]),
            )
            for i in range(acl.GetAceCount())
        ),
    )


def _add_untrusted_ace(path, mask):
    import win32security as security

    descriptor = security.GetFileSecurity(
        str(path),
        security.OWNER_SECURITY_INFORMATION
        | security.DACL_SECURITY_INFORMATION,
    )
    dacl = descriptor.GetSecurityDescriptorDacl()
    dacl.AddAccessAllowedAce(
        security.ACL_REVISION,
        mask,
        security.CreateWellKnownSid(security.WinWorldSid),
    )
    descriptor.SetSecurityDescriptorDacl(True, dacl, False)
    security.SetFileSecurity(
        str(path), security.DACL_SECURITY_INFORMATION, descriptor
    )


@_WINDOWS_ONLY
def test_provision_creates_missing_application(
    monkeypatch, trusted_base
):
    from contextor.core import windows_private_storage as storage
    from contextor.core.windows_private_directory import (
        validate_private_directory,
    )

    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )
    target = provision_private_storage()
    assert target == (
        trusted_base / APPLICATION_DIRECTORY_NAME
        / PRIVATE_STORAGE_DIRECTORY_NAME
    )
    assert validate_private_directory(target.parent) == target.parent
    assert validate_private_directory(target) == target


@_WINDOWS_ONLY
def test_provision_preserves_existing_trusted_application(
    monkeypatch, trusted_base
):
    from contextor.core import windows_private_storage as storage
    from contextor.core.windows_private_directory import (
        ensure_private_directory,
    )

    app = ensure_private_directory(
        trusted_base, APPLICATION_DIRECTORY_NAME
    )
    marker = app / "existing.txt"
    marker.write_text("preserved", encoding="utf-8")
    before = _acl_signature(app)
    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )

    target = provision_private_storage()
    assert target == app / PRIVATE_STORAGE_DIRECTORY_NAME
    assert _acl_signature(app) == before
    assert marker.read_text(encoding="utf-8") == "preserved"


@_WINDOWS_ONLY
@pytest.mark.protected_storage
def test_runtime_resources_use_private_storage(monkeypatch, trusted_base):
    from contextor.core import windows_private_storage as storage
    from contextor.core.paths import app_cache_dir, runtime_logs_dir
    from contextor.mcp_backend_state import backend_state_dir
    from contextor.core.windows_private_directory import validate_private_directory

    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )
    monkeypatch.delenv("CONTEXTOR_CACHE_DIR", raising=False)
    private = provision_private_storage()
    for resolved, name in (
        (app_cache_dir(), "cache"),
        (runtime_logs_dir(), "logs"),
        (backend_state_dir(), "mcp_backend"),
    ):
        assert resolved == private / name
        assert validate_private_directory(resolved) == resolved


@_WINDOWS_ONLY
@pytest.mark.protected_storage
def test_runtime_cache_override_conflict_has_no_legacy_fallback(
    monkeypatch, trusted_base, tmp_path
):
    from contextor.core import windows_private_storage as storage
    from contextor.core.paths import app_cache_dir

    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )
    provision_private_storage()
    legacy = tmp_path / "legacy-cache"
    monkeypatch.setenv("CONTEXTOR_CACHE_DIR", str(legacy))
    with pytest.raises(PrivateDirectoryError, match="override conflicts"):
        app_cache_dir()
    assert not legacy.exists()


@_WINDOWS_ONLY
@pytest.mark.protected_storage
def test_runtime_resource_rejects_bad_dacl_without_fallback(
    monkeypatch, trusted_base
):
    import ntsecuritycon
    from contextor.core import windows_private_storage as storage
    from contextor.core.paths import app_cache_dir

    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )
    monkeypatch.delenv("CONTEXTOR_CACHE_DIR", raising=False)
    private = provision_private_storage()
    cache = app_cache_dir()
    _add_untrusted_ace(cache, ntsecuritycon.FILE_GENERIC_READ)
    before = _acl_signature(cache)
    with pytest.raises(PrivateDirectoryError):
        app_cache_dir()
    assert _acl_signature(cache) == before
    assert cache == private / "cache"


@_WINDOWS_ONLY
def test_provision_rejects_untrusted_base(monkeypatch, trusted_base):
    import ntsecuritycon
    from contextor.core import windows_private_storage as storage

    _add_untrusted_ace(trusted_base, ntsecuritycon.WRITE_DAC)
    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )
    with pytest.raises(PrivateDirectoryError):
        provision_private_storage()
    assert not (trusted_base / APPLICATION_DIRECTORY_NAME).exists()


@_WINDOWS_ONLY
def test_provision_rejects_untrusted_application(
    monkeypatch, trusted_base
):
    import ntsecuritycon
    from contextor.core import windows_private_storage as storage
    from contextor.core.windows_private_directory import (
        ensure_private_directory,
    )

    app = ensure_private_directory(
        trusted_base, APPLICATION_DIRECTORY_NAME
    )
    _add_untrusted_ace(app, ntsecuritycon.WRITE_DAC)
    before = _acl_signature(app)
    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )
    with pytest.raises(PrivateDirectoryError):
        provision_private_storage()
    assert _acl_signature(app) == before
    assert not (app / PRIVATE_STORAGE_DIRECTORY_NAME).exists()


@_WINDOWS_ONLY
def test_provision_rejects_application_file(monkeypatch, trusted_base):
    from contextor.core import windows_private_storage as storage

    app = trusted_base / APPLICATION_DIRECTORY_NAME
    app.write_text("not a directory", encoding="utf-8")
    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )
    with pytest.raises(PrivateDirectoryError):
        provision_private_storage()
    assert app.read_text(encoding="utf-8") == "not a directory"


@_WINDOWS_ONLY
def test_provision_rejects_application_reparse_point(
    monkeypatch, trusted_base
):
    from contextor.core import windows_private_storage as storage

    target = trusted_base / "target"
    target.mkdir()
    app = trusted_base / APPLICATION_DIRECTORY_NAME
    try:
        app.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Cannot create a test reparse point: {exc}")
    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )
    with pytest.raises(PrivateDirectoryError):
        provision_private_storage()
    assert not (target / PRIVATE_STORAGE_DIRECTORY_NAME).exists()


@_WINDOWS_ONLY
def test_provision_rejects_existing_private_dacl_without_repair(
    monkeypatch, trusted_base
):
    import ntsecuritycon
    from contextor.core import windows_private_storage as storage
    from contextor.core.windows_private_directory import (
        ensure_private_directory,
    )

    app = ensure_private_directory(
        trusted_base, APPLICATION_DIRECTORY_NAME
    )
    private = ensure_private_directory(
        app, PRIVATE_STORAGE_DIRECTORY_NAME
    )
    marker = private / "existing.txt"
    marker.write_text("preserved", encoding="utf-8")
    _add_untrusted_ace(private, ntsecuritycon.FILE_GENERIC_READ)
    before = _acl_signature(private)
    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: trusted_base
    )

    with pytest.raises(PrivateDirectoryError, match="differs"):
        provision_private_storage()
    assert _acl_signature(private) == before
    assert marker.read_text(encoding="utf-8") == "preserved"


@_WINDOWS_ONLY
def test_resolver_error_stops_provisioning(monkeypatch):
    from contextor.core import windows_private_storage as storage

    def fail():
        raise PrivateDirectoryError("system resolver unavailable")

    monkeypatch.setattr(storage, "windows_application_data_directory", fail)
    monkeypatch.setattr(
        storage,
        "ensure_private_directory",
        lambda *_args, **_kwargs: pytest.fail("must not create"),
    )
    with pytest.raises(PrivateDirectoryError, match="system resolver"):
        provision_private_storage()


@_WINDOWS_ONLY
def test_provision_calls_resolver_once(monkeypatch, trusted_base):
    from contextor.core import windows_private_storage as storage

    calls = []

    def resolve():
        calls.append(None)
        return trusted_base

    monkeypatch.setattr(storage, "windows_application_data_directory", resolve)
    provision_private_storage()
    assert len(calls) == 1


@_WINDOWS_ONLY
def test_ancestor_chain_checks_root_to_base_in_order(
    monkeypatch, tmp_path
):
    from contextor.core import windows_private_storage as storage

    calls = []
    monkeypatch.setattr(
        storage,
        "_assert_existing_ancestor_acl",
        lambda ancestor: calls.append(("ancestor", ancestor)),
    )
    monkeypatch.setattr(
        storage,
        "_assert_trusted_parent_acl",
        lambda base, **kwargs: calls.append(("base", base, kwargs)),
    )
    assert storage._assert_storage_ancestor_chain(tmp_path) == tmp_path
    assert calls == [
        *( ("ancestor", ancestor) for ancestor in reversed(tmp_path.parents) ),
        ("base", tmp_path, {"allow_system_owner": True}),
    ]


@_WINDOWS_ONLY
def test_ancestor_chain_fails_at_untrusted_component_without_creation(
    monkeypatch, tmp_path
):
    from contextor.core import windows_private_storage as storage

    ancestors = tuple(reversed(tmp_path.parents))
    rejected = ancestors[0]
    calls = []

    def check(ancestor):
        calls.append(ancestor)
        if ancestor == rejected:
            raise PrivateDirectoryError("untrusted ancestor")

    monkeypatch.setattr(storage, "_assert_existing_ancestor_acl", check)
    for rejected in ancestors:
        calls.clear()
        with pytest.raises(PrivateDirectoryError, match="untrusted ancestor"):
            storage._assert_storage_ancestor_chain(tmp_path)
        assert calls == list(ancestors[:ancestors.index(rejected) + 1])

    rejected = ancestors[0]
    calls.clear()
    monkeypatch.setattr(
        storage, "windows_application_data_directory", lambda: tmp_path
    )
    monkeypatch.setattr(
        storage,
        "ensure_private_directory",
        lambda *_args, **_kwargs: pytest.fail("must not create"),
    )
    with pytest.raises(PrivateDirectoryError, match="untrusted ancestor"):
        provision_private_storage()
    assert calls == [rejected]
    assert not (tmp_path / APPLICATION_DIRECTORY_NAME).exists()


@_WINDOWS_ONLY
def test_ancestor_chain_rejects_missing_component(tmp_path):
    from contextor.core import windows_private_storage as storage
    from contextor.core.registry_migration_inventory import (
        RegistryMigrationError,
    )

    with pytest.raises(RegistryMigrationError, match="inaccessible"):
        storage._assert_storage_ancestor_chain(tmp_path / "missing")


@_WINDOWS_ONLY
def test_ancestor_chain_rejects_symlink(monkeypatch, tmp_path):
    from contextor.core import windows_private_storage as storage
    from contextor.core.registry_migration_inventory import (
        RegistryMigrationError,
    )

    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Cannot create a test reparse point: {exc}")
    with pytest.raises(
        RegistryMigrationError, match="symbolic link|reparse point"
    ):
        storage._assert_storage_ancestor_chain(link)


@_WINDOWS_ONLY
def test_ancestor_chain_rejects_junction(tmp_path):
    from contextor.core import windows_private_storage as storage
    from contextor.core.registry_migration_inventory import (
        RegistryMigrationError,
    )

    target = tmp_path / "target"
    target.mkdir()
    junction = tmp_path / "junction"
    completed = subprocess.run(
        ["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(target)],
        capture_output=True,
        text=True,
    )
    if completed.returncode:
        pytest.skip("Cannot create a test junction")
    assert junction.is_junction()
    with pytest.raises(RegistryMigrationError, match="reparse point"):
        storage._assert_storage_ancestor_chain(junction)


@_WINDOWS_ONLY
def test_ancestor_chain_rejects_junction_or_other_reparse(
    monkeypatch, tmp_path
):
    import stat
    from types import SimpleNamespace
    from contextor.core import windows_private_storage as storage
    from contextor.core.registry_migration_inventory import (
        RegistryMigrationError,
    )

    plain_lstat = Path.lstat

    def reparse_lstat(path):
        if path == tmp_path:
            return SimpleNamespace(
                st_mode=stat.S_IFDIR,
                st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
            )
        return plain_lstat(path)

    monkeypatch.setattr(Path, "lstat", reparse_lstat)
    with pytest.raises(RegistryMigrationError, match="reparse point"):
        storage._assert_storage_ancestor_chain(tmp_path)


@_WINDOWS_ONLY
def test_ancestor_chain_rejects_relative_and_unc_paths():
    from contextor.core import windows_private_storage as storage

    with pytest.raises(PrivateDirectoryError, match="absolute plain"):
        storage._assert_storage_ancestor_chain(Path("relative"))
    with pytest.raises(PrivateDirectoryError, match="local fixed volume"):
        storage._assert_storage_ancestor_chain(Path(r"\\server\share\folder"))


@_WINDOWS_ONLY
def test_ancestor_chain_rejects_network_volume(monkeypatch, tmp_path):
    import win32con
    import win32file
    from contextor.core import windows_private_storage as storage

    monkeypatch.setattr(
        win32file, "GetDriveType", lambda anchor: win32con.DRIVE_REMOTE
    )
    with pytest.raises(PrivateDirectoryError, match="local fixed volume"):
        storage._assert_storage_ancestor_chain(tmp_path)


@_WINDOWS_ONLY
def test_ancestor_chain_keeps_strict_base_policy(monkeypatch, tmp_path):
    from contextor.core import windows_private_storage as storage

    monkeypatch.setattr(
        storage, "_assert_existing_ancestor_acl", lambda ancestor: None
    )

    def reject(base, **kwargs):
        assert base == tmp_path
        assert kwargs == {"allow_system_owner": True}
        raise PrivateDirectoryError("untrusted base")

    monkeypatch.setattr(storage, "_assert_trusted_parent_acl", reject)
    with pytest.raises(PrivateDirectoryError, match="untrusted base"):
        storage._assert_storage_ancestor_chain(tmp_path)
