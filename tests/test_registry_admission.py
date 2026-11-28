
import os

import pytest

from contextor.core import registry_admission as admission


pytestmark = pytest.mark.skipif(
    os.name != "nt",
    reason="Windows registry admission contract",
)


@pytest.fixture
def directory(tmp_path, monkeypatch):
    directory = tmp_path / "admission"
    directory.mkdir()

    monkeypatch.setattr(
        admission,
        "provision_registry_admission_directory",
        lambda: directory,
    )

    return directory


def test_runtime_consumers_can_coexist(directory):
    with admission.registry_runtime_admission():
        with admission.registry_runtime_admission():
            pass


def test_runtime_blocks_migration(directory):
    with admission.registry_runtime_admission():
        with pytest.raises(
            admission.RegistryAdmissionUnavailableError
        ):
            with admission.registry_migration_admission():
                pytest.fail("Migration was admitted")


def test_migration_blocks_runtime(directory):
    with admission.registry_migration_admission():
        with pytest.raises(
            admission.RegistryAdmissionUnavailableError
        ):
            with admission.registry_runtime_admission():
                pytest.fail("Runtime was admitted")


def test_migration_blocks_second_migration(directory):
    with admission.registry_migration_admission():
        with pytest.raises(
            admission.RegistryAdmissionUnavailableError
        ):
            with admission.registry_migration_admission():
                pytest.fail("Second migration was admitted")


def test_migration_available_after_runtime_release(directory):
    with admission.registry_runtime_admission():
        pass

    with admission.registry_migration_admission():
        pass


def test_runtime_available_after_migration_release(directory):
    with admission.registry_migration_admission():
        pass

    with admission.registry_runtime_admission():
        pass


@pytest.mark.parametrize(
    "factory",
    [
        admission.registry_runtime_admission,
        admission.registry_migration_admission,
    ],
)
def test_body_exception_is_preserved(directory, factory):
    error = OSError("consumer operation failed")

    with pytest.raises(OSError) as exc_info:
        with factory():
            raise error

    assert exc_info.value is error

    with admission.registry_migration_admission():
        pass


def test_body_lock_error_is_not_reclassified(directory):
    from contextor.core.shared_exclusive_lock import (
        LockUnavailableError,
    )

    error = LockUnavailableError(
        "consumer operation failed"
    )

    with pytest.raises(
        LockUnavailableError
    ) as exc_info:
        with admission.registry_runtime_admission():
            raise error

    assert exc_info.value is error


def test_lock_file_is_preserved(directory):
    path = directory / admission.ADMISSION_LOCK_NAME

    path.write_bytes(b"preserved")

    with admission.registry_runtime_admission():
        pass

    with admission.registry_migration_admission():
        pass

    assert path.is_file()
    assert path.read_bytes() == b"preserved"


def test_rejects_directory_at_lock_path(directory):
    path = directory / admission.ADMISSION_LOCK_NAME
    path.mkdir()

    with pytest.raises(
        admission.RegistryAdmissionError,
        match="not a plain file",
    ):
        with admission.registry_runtime_admission():
            pytest.fail("Invalid lock file was accepted")

    assert path.is_dir()


def test_rejects_hardlinked_lock_file(directory):
    original = directory / "original"
    original.write_bytes(b"preserved")

    path = directory / admission.ADMISSION_LOCK_NAME

    os.link(original, path)

    with pytest.raises(
        admission.RegistryAdmissionError,
        match="not a plain file",
    ):
        with admission.registry_runtime_admission():
            pytest.fail("Hardlinked lock file was accepted")

    assert original.read_bytes() == b"preserved"
    assert path.read_bytes() == b"preserved"


def test_provisioning_failure_prevents_acquisition(
    monkeypatch,
):
    error = OSError("Admission directory unavailable")

    def fail_provisioning():
        raise error

    def unexpected_acquisition(*args, **kwargs):
        pytest.fail(
            "Acquisition followed failed provisioning"
        )

    monkeypatch.setattr(
        admission,
        "provision_registry_admission_directory",
        fail_provisioning,
    )

    monkeypatch.setattr(
        admission,
        "acquire_file_lock",
        unexpected_acquisition,
    )

    with pytest.raises(
        admission.RegistryAdmissionError
    ) as exc_info:
        with admission.registry_runtime_admission():
            pytest.fail("Runtime was admitted")

    assert exc_info.value.__cause__ is error


def test_environment_does_not_change_lock_selection(
    directory,
    monkeypatch,
    tmp_path,
):
    overrides = {
        "CONTEXTOR_STATE_DIR": tmp_path / "state",
        "CONTEXTOR_REGISTRY_DIR": tmp_path / "registry",
        "APPDATA": tmp_path / "appdata",
        "USERPROFILE": tmp_path / "profile",
    }

    with admission.registry_runtime_admission():
        for key, value in overrides.items():
            monkeypatch.setenv(key, str(value))

        with pytest.raises(
            admission.RegistryAdmissionUnavailableError
        ):
            with admission.registry_migration_admission():
                pytest.fail("Admission domain was split")

    assert all(
        not path.exists()
        for path in overrides.values()
    )


def test_post_acquisition_validation_failure_releases_lock(
    directory,
    monkeypatch,
):
    original = admission._validate_lock_file
    calls = []

    def validate(path):
        original(path)
        calls.append(path)

        if len(calls) == 2:
            raise admission.RegistryAdmissionError(
                "Post-acquisition validation failed"
            )

    with monkeypatch.context() as patch:
        patch.setattr(
            admission,
            "_validate_lock_file",
            validate,
        )

        with pytest.raises(
            admission.RegistryAdmissionError,
            match="Post-acquisition validation failed",
        ):
            with admission.registry_runtime_admission():
                pytest.fail("Invalid admission was accepted")

    assert len(calls) == 2

    with admission.registry_migration_admission():
        pass


def _hold_runtime(directory, connection):
    from pathlib import Path

    from contextor.core import registry_admission as worker

    worker.provision_registry_admission_directory = (
        lambda: Path(directory)
    )

    try:
        with worker.registry_runtime_admission():
            connection.send("ready")

            if not connection.poll(20):
                raise TimeoutError(
                    "Worker release was not signaled"
                )

            if connection.recv() != "release":
                raise RuntimeError(
                    "Invalid release signal"
                )
    finally:
        connection.close()


def test_cross_process_runtime_blocks_migration(directory):
    import multiprocessing

    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe()

    process = context.Process(
        target=_hold_runtime,
        args=(str(directory), child),
    )

    try:
        process.start()
    except BaseException:
        parent.close()
        child.close()
        process.close()
        raise

    child.close()

    try:
        assert parent.poll(20)
        assert parent.recv() == "ready"

        with admission.registry_runtime_admission():
            with pytest.raises(
                admission.RegistryAdmissionUnavailableError
            ):
                with admission.registry_migration_admission():
                    pytest.fail("Migration was admitted")

        parent.send("release")

        process.join(timeout=10)
        assert process.exitcode == 0

        with admission.registry_migration_admission():
            pass

    finally:
        parent.close()

        process.join(timeout=3)

        if process.is_alive():
            process.terminate()
            process.join(timeout=5)

        if process.is_alive():
            process.kill()
            process.join(timeout=5)

        assert not process.is_alive()
        process.close()

