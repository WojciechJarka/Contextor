
import os

import pytest

from contextor.core import registry_admission_directory as admission
from contextor.core import windows_private_directory as private


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Windows admission directory contract",
)


@pytest.fixture
def security():
    return pytest.importorskip("win32security")


@pytest.fixture
def profile(tmp_path, monkeypatch, security):
    directory = tmp_path / "isolated-profile"
    directory.mkdir()

    user_sid = private._current_token_user_sid()

    descriptor = (
        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            (
                f"O:{user_sid}"
                "D:P"
                f"(A;OICI;FA;;;{user_sid})"
                "(A;OICI;FA;;;SY)"
                "(A;OICI;FA;;;BA)"
            ),
            security.SDDL_REVISION_1,
        )
    )

    security.SetNamedSecurityInfo(
        str(directory),
        security.SE_FILE_OBJECT,
        security.DACL_SECURITY_INFORMATION
        | security.PROTECTED_DACL_SECURITY_INFORMATION,
        None,
        None,
        descriptor.GetSecurityDescriptorDacl(),
        None,
    )

    private._assert_trusted_parent_acl(directory)

    monkeypatch.setattr(
        admission,
        "current_windows_user_profile",
        lambda: directory,
    )

    return directory


def _read_descriptor(security, path):
    return bytes(
        security.GetFileSecurity(
            str(path),
            security.OWNER_SECURITY_INFORMATION
            | security.DACL_SECURITY_INFORMATION,
        )
    )


def test_provisions_missing_directory(profile):
    expected = (
        profile / admission.ADMISSION_DIRECTORY_NAME
    )

    assert not expected.exists()

    result = (
        admission.provision_registry_admission_directory()
    )

    assert result == expected
    assert private.validate_private_directory(result) == result


def test_reuses_valid_existing_directory(
    profile,
    security,
):
    first = (
        admission.provision_registry_admission_directory()
    )

    before = _read_descriptor(security, first)

    sentinel = first / "sentinel"
    sentinel.write_bytes(b"preserved")

    second = (
        admission.provision_registry_admission_directory()
    )

    assert second == first
    assert sentinel.read_bytes() == b"preserved"
    assert _read_descriptor(security, second) == before


def test_rejects_noncanonical_existing_directory(
    profile,
    security,
):
    target = (
        profile / admission.ADMISSION_DIRECTORY_NAME
    )

    target.mkdir()

    user_sid = private._current_token_user_sid()

    descriptor = (
        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            (
                f"O:{user_sid}"
                "D:P"
                f"(A;OICI;FA;;;{user_sid})"
                "(A;OICI;FA;;;SY)"
                "(A;OICI;FA;;;BA)"
                "(A;;FR;;;WD)"
            ),
            security.SDDL_REVISION_1,
        )
    )

    security.SetNamedSecurityInfo(
        str(target),
        security.SE_FILE_OBJECT,
        security.DACL_SECURITY_INFORMATION
        | security.PROTECTED_DACL_SECURITY_INFORMATION,
        None,
        None,
        descriptor.GetSecurityDescriptorDacl(),
        None,
    )

    before = _read_descriptor(security, target)

    with pytest.raises(private.PrivateDirectoryError):
        admission.provision_registry_admission_directory()

    assert target.is_dir()
    assert _read_descriptor(security, target) == before


def test_rejects_existing_regular_file(profile):
    target = (
        profile / admission.ADMISSION_DIRECTORY_NAME
    )

    target.write_bytes(b"preserved")

    with pytest.raises(private.PrivateDirectoryError):
        admission.provision_registry_admission_directory()

    assert target.is_file()
    assert target.read_bytes() == b"preserved"


def test_rejects_untrusted_profile(
    profile,
    security,
):
    user_sid = private._current_token_user_sid()

    descriptor = (
        security.ConvertStringSecurityDescriptorToSecurityDescriptor(
            (
                f"O:{user_sid}"
                "D:P"
                f"(A;OICI;FA;;;{user_sid})"
                "(A;OICI;FA;;;SY)"
                "(A;OICI;FA;;;BA)"
                "(A;;0x00000040;;;WD)"
            ),
            security.SDDL_REVISION_1,
        )
    )

    security.SetNamedSecurityInfo(
        str(profile),
        security.SE_FILE_OBJECT,
        security.DACL_SECURITY_INFORMATION
        | security.PROTECTED_DACL_SECURITY_INFORMATION,
        None,
        None,
        descriptor.GetSecurityDescriptorDacl(),
        None,
    )

    with pytest.raises(
        private.PrivateDirectoryError,
        match="mutation rights",
    ):
        admission.provision_registry_admission_directory()

    assert not (
        profile / admission.ADMISSION_DIRECTORY_NAME
    ).exists()


def test_unexpected_creation_failure_is_not_adopted(
    profile,
    monkeypatch,
):
    error = PermissionError("creation denied")

    def fail_creation(*args, **kwargs):
        raise error

    def unexpected_validation(*args, **kwargs):
        pytest.fail(
            "Validation must not follow unexpected creation failure"
        )

    monkeypatch.setattr(
        admission,
        "create_private_directory",
        fail_creation,
    )

    monkeypatch.setattr(
        admission,
        "validate_private_directory",
        unexpected_validation,
    )

    with pytest.raises(
        private.PrivateDirectoryError
    ) as exc_info:
        admission.provision_registry_admission_directory()

    assert exc_info.value.__cause__ is error


def test_new_directory_must_pass_validation(
    profile,
    monkeypatch,
):
    error = private.PrivateDirectoryError(
        "validation rejected directory"
    )

    def fail_validation(path):
        assert path.is_dir()
        raise error

    monkeypatch.setattr(
        admission,
        "validate_private_directory",
        fail_validation,
    )

    with pytest.raises(
        private.PrivateDirectoryError
    ) as exc_info:
        admission.provision_registry_admission_directory()

    assert exc_info.value is error

    assert (
        profile / admission.ADMISSION_DIRECTORY_NAME
    ).is_dir()


def test_profile_resolution_failure_has_no_fallback(
    monkeypatch,
):
    from contextor.core.windows_user_profile import (
        WindowsUserProfileError,
    )

    error = WindowsUserProfileError(
        "profile unavailable"
    )

    def fail_profile():
        raise error

    def unexpected_creation(*args, **kwargs):
        pytest.fail(
            "Creation must not follow profile resolution failure"
        )

    monkeypatch.setattr(
        admission,
        "current_windows_user_profile",
        fail_profile,
    )

    monkeypatch.setattr(
        admission,
        "create_private_directory",
        unexpected_creation,
    )

    with pytest.raises(
        WindowsUserProfileError
    ) as exc_info:
        admission.provision_registry_admission_directory()

    assert exc_info.value is error


def _provision_worker(profile, connection):
    from pathlib import Path

    from contextor.core import (
        registry_admission_directory as worker_admission,
    )

    worker_admission.current_windows_user_profile = (
        lambda: Path(profile)
    )

    try:
        connection.send("ready")

        if not connection.poll(20):
            raise TimeoutError(
                "Worker start was not signaled"
            )

        if connection.recv() != "start":
            raise RuntimeError(
                "Invalid worker start signal"
            )

        result = (
            worker_admission
            .provision_registry_admission_directory()
        )

        connection.send(str(result))

    finally:
        connection.close()


def test_cross_process_provisioning_converges(
    profile,
):
    import multiprocessing
    from pathlib import Path

    context = multiprocessing.get_context("spawn")
    workers = []

    expected = (
        profile / admission.ADMISSION_DIRECTORY_NAME
    )

    assert not expected.exists()

    try:
        for _ in range(2):
            parent_connection, child_connection = (
                context.Pipe()
            )

            process = context.Process(
                target=_provision_worker,
                args=(
                    str(profile),
                    child_connection,
                ),
            )

            try:
                process.start()
            except BaseException:
                parent_connection.close()
                child_connection.close()
                process.close()
                raise

            child_connection.close()

            workers.append(
                (process, parent_connection)
            )

        for process, connection in workers:
            assert connection.poll(20)
            assert connection.recv() == "ready"

        for process, connection in workers:
            connection.send("start")

        results = []

        for process, connection in workers:
            assert connection.poll(20)
            results.append(
                Path(connection.recv())
            )

        for process, connection in workers:
            process.join(timeout=10)
            assert process.exitcode == 0

        assert results == [
            expected,
            expected,
        ]

        assert private.validate_private_directory(
            expected
        ) == expected

    finally:
        for process, connection in workers:
            connection.close()

            process.join(timeout=3)

            if process.is_alive():
                process.terminate()
                process.join(timeout=5)

            if process.is_alive():
                process.kill()
                process.join(timeout=5)

            assert not process.is_alive()
            process.close()

