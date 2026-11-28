import multiprocessing
import time
from pathlib import Path

import pytest

from contextor.core.shared_exclusive_lock import (
    LockMode,
    LockUnavailableError,
    acquire_file_lock,
)


def _hold_lock(path: str, mode: LockMode, ready, release) -> None:
    try:
        with acquire_file_lock(Path(path), mode):
            ready.send_bytes(b"ready")
            ready.close()

            if not release.poll(20):
                raise TimeoutError(
                    "worker release was not signaled"
                )

            if release.recv_bytes() != b"release":
                raise RuntimeError(
                    "invalid worker release signal"
                )
    finally:
        ready.close()
        release.close()


def _start_holder(path: Path, mode: LockMode):
    context = multiprocessing.get_context("spawn")

    ready_receiver, ready_sender = context.Pipe(
        duplex=False
    )
    release_receiver, release_sender = context.Pipe(
        duplex=False
    )

    process = context.Process(
        target=_hold_lock,
        args=(
            str(path),
            mode,
            ready_sender,
            release_receiver,
        ),
    )

    try:
        process.start()
    except BaseException:
        ready_receiver.close()
        ready_sender.close()
        release_receiver.close()
        release_sender.close()
        raise

    ready_sender.close()
    release_receiver.close()

    try:
        if not ready_receiver.poll(10):
            pytest.fail("worker did not acquire lock")

        try:
            signal = ready_receiver.recv_bytes()
        except EOFError:
            pytest.fail(
                "worker exited before acquiring lock"
            )

        assert signal == b"ready"

        return process, release_sender

    except BaseException:
        _cleanup_holder(process, release_sender)
        raise

    finally:
        ready_receiver.close()


def _finish_holder(process, release) -> None:
    try:
        release.send_bytes(b"release")
    finally:
        release.close()

    process.join(timeout=10)
    assert process.exitcode == 0


def _cleanup_holder(process, release) -> None:
    release.close()

    process.join(timeout=3)

    if process.is_alive():
        process.terminate()
        process.join(timeout=5)

    if process.is_alive():
        process.kill()
        process.join(timeout=5)

    assert not process.is_alive(), (
        "worker could not be terminated"
    )

    process.close()


def test_shared_locks_coexist(tmp_path):
    path = tmp_path / "gate.lock"
    entered = []
    with acquire_file_lock(path, LockMode.SHARED):
        with acquire_file_lock(path, LockMode.SHARED):
            entered.append(True)
    assert entered == [True]


def test_shared_blocks_exclusive(tmp_path):
    path = tmp_path / "gate.lock"
    entered = []
    with acquire_file_lock(path, LockMode.SHARED):
        with pytest.raises(LockUnavailableError):
            with acquire_file_lock(path, LockMode.EXCLUSIVE):
                entered.append(True)
    assert entered == []


def test_exclusive_blocks_shared(tmp_path):
    path = tmp_path / "gate.lock"
    with acquire_file_lock(path, LockMode.EXCLUSIVE):
        with pytest.raises(LockUnavailableError):
            with acquire_file_lock(path, LockMode.SHARED):
                pytest.fail("shared lock entered")


def test_exclusive_blocks_exclusive(tmp_path):
    path = tmp_path / "gate.lock"
    with acquire_file_lock(path, LockMode.EXCLUSIVE):
        with pytest.raises(LockUnavailableError):
            with acquire_file_lock(path, LockMode.EXCLUSIVE):
                pytest.fail("second exclusive lock entered")


def test_exclusive_available_after_shared_release(tmp_path):
    path = tmp_path / "gate.lock"
    with acquire_file_lock(path, LockMode.SHARED):
        pass
    with acquire_file_lock(path, LockMode.EXCLUSIVE):
        pass


def test_shared_available_after_exclusive_release(tmp_path):
    path = tmp_path / "gate.lock"
    with acquire_file_lock(path, LockMode.EXCLUSIVE):
        pass
    with acquire_file_lock(path, LockMode.SHARED):
        pass


def test_exception_releases_lock(tmp_path):
    path = tmp_path / "gate.lock"
    with pytest.raises(ValueError, match="inside context"):
        with acquire_file_lock(path, LockMode.EXCLUSIVE):
            raise ValueError("inside context")
    with acquire_file_lock(path, LockMode.EXCLUSIVE):
        pass


def test_failed_acquisition_does_not_release_owner(tmp_path):
    path = tmp_path / "gate.lock"
    with acquire_file_lock(path, LockMode.EXCLUSIVE):
        for _ in range(2):
            with pytest.raises(LockUnavailableError):
                with acquire_file_lock(path, LockMode.SHARED):
                    pytest.fail("shared lock entered")
    with acquire_file_lock(path, LockMode.SHARED):
        pass


def test_lock_file_is_preserved(tmp_path):
    path = tmp_path / "gate.lock"
    path.write_bytes(b"original content")
    with acquire_file_lock(path, LockMode.SHARED):
        pass
    with acquire_file_lock(path, LockMode.EXCLUSIVE):
        pass
    assert path.is_file()
    assert path.read_bytes() == b"original content"


def test_missing_parent_is_not_created(tmp_path):
    parent = tmp_path / "missing"
    with pytest.raises(FileNotFoundError):
        with acquire_file_lock(parent / "gate.lock", LockMode.SHARED):
            pytest.fail("lock entered")
    assert not parent.exists()


def test_invalid_mode_is_rejected(tmp_path):
    path = tmp_path / "gate.lock"
    with pytest.raises(TypeError, match="LockMode"):
        with acquire_file_lock(path, "shared"):
            pytest.fail("lock entered")
    assert not path.exists()


def test_cross_process_shared_locks_coexist(tmp_path):
    path = tmp_path / "gate.lock"
    process, release = _start_holder(path, LockMode.SHARED)
    try:
        with acquire_file_lock(path, LockMode.SHARED):
            with pytest.raises(LockUnavailableError):
                with acquire_file_lock(path, LockMode.EXCLUSIVE):
                    pytest.fail("exclusive lock entered")
        _finish_holder(process, release)
    finally:
        _cleanup_holder(process, release)


def test_cross_process_shared_blocks_exclusive(tmp_path):
    path = tmp_path / "gate.lock"
    process, release = _start_holder(path, LockMode.SHARED)
    try:
        with pytest.raises(LockUnavailableError):
            with acquire_file_lock(path, LockMode.EXCLUSIVE):
                pytest.fail("exclusive lock entered")
        _finish_holder(process, release)
        with acquire_file_lock(path, LockMode.EXCLUSIVE):
            pass
    finally:
        _cleanup_holder(process, release)


def test_cross_process_exclusive_blocks_both_modes(tmp_path):
    path = tmp_path / "gate.lock"
    process, release = _start_holder(path, LockMode.EXCLUSIVE)
    try:
        for mode in (LockMode.SHARED, LockMode.EXCLUSIVE):
            with pytest.raises(LockUnavailableError):
                with acquire_file_lock(path, mode):
                    pytest.fail("conflicting lock entered")
        _finish_holder(process, release)
        for mode in (LockMode.SHARED, LockMode.EXCLUSIVE):
            with acquire_file_lock(path, mode):
                pass
    finally:
        _cleanup_holder(process, release)


def test_cross_process_owner_death_releases_lock(tmp_path):
    path = tmp_path / "gate.lock"
    process, release = _start_holder(path, LockMode.EXCLUSIVE)
    try:
        with pytest.raises(LockUnavailableError):
            with acquire_file_lock(path, LockMode.EXCLUSIVE):
                pytest.fail("conflicting lock entered")
        process.terminate()
        process.join(timeout=10)
        assert process.exitcode is not None

        deadline = time.monotonic() + 5
        while True:
            try:
                with acquire_file_lock(path, LockMode.EXCLUSIVE):
                    break
            except LockUnavailableError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.02)
    finally:
        _cleanup_holder(process, release)


def test_cross_process_shared_owner_death_preserves_other_owner(tmp_path):
    path = tmp_path / "gate.lock"
    process, release = _start_holder(path, LockMode.SHARED)
    try:
        with acquire_file_lock(path, LockMode.SHARED):
            process.terminate()
            process.join(timeout=10)
            assert process.exitcode is not None
            with pytest.raises(LockUnavailableError):
                with acquire_file_lock(path, LockMode.EXCLUSIVE):
                    pytest.fail("exclusive lock entered")
        with acquire_file_lock(path, LockMode.EXCLUSIVE):
            pass
    finally:
        _cleanup_holder(process, release)
