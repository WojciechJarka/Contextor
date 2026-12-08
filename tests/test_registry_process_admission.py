
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import pytest

from contextor.core import (
    registry_process_admission as process_admission,
)
from contextor.core.registry_admission import (
    RegistryAdmissionError,
    RegistryAdmissionUnavailableError,
)


@pytest.fixture
def owner():
    instance = (
        process_admission._ProcessRegistryAdmission()
    )

    try:
        yield instance
    finally:
        instance._close_at_exit()


@pytest.fixture
def lifecycle(monkeypatch, tmp_path):
    events = []
    directory = tmp_path / "admission"
    root = tmp_path / "registry"

    @contextmanager
    def acquire():
        events.append("acquired")
        try:
            yield directory
        finally:
            events.append("released")

    monkeypatch.setattr(
        process_admission,
        "registry_runtime_admission",
        acquire,
    )
    monkeypatch.setattr(
        process_admission,
        "_read_authoritative_root",
        lambda _: root,
    )
    monkeypatch.setattr(
        process_admission,
        "_verify_legacy_retirement",
        lambda: None,
    )

    return events


def test_constructor_does_not_acquire(
    owner,
    lifecycle,
):
    assert lifecycle == []


def test_first_ensure_retains_admission(
    owner,
    lifecycle,
):
    owner.ensure()

    assert lifecycle == ["acquired"]


def test_repeated_ensure_acquires_only_once(
    owner,
    lifecycle,
):
    owner.ensure()
    owner.ensure()
    owner.ensure()

    assert lifecycle == ["acquired"]


def test_shutdown_releases_admission_once(
    owner,
    lifecycle,
):
    owner.ensure()

    owner._close_at_exit()
    owner._close_at_exit()

    assert lifecycle == [
        "acquired",
        "released",
    ]


def test_shutdown_without_acquisition(
    owner,
    lifecycle,
):
    owner._close_at_exit()

    assert lifecycle == []


def test_closed_owner_rejects_acquisition(
    owner,
    lifecycle,
):
    owner._close_at_exit()

    with pytest.raises(
        RegistryAdmissionError,
        match="closed",
    ):
        owner.ensure()

    assert lifecycle == []


def test_closed_owner_cannot_reacquire(
    owner,
    lifecycle,
):
    owner.ensure()
    owner._close_at_exit()

    with pytest.raises(
        RegistryAdmissionError,
        match="closed",
    ):
        owner.ensure()

    assert lifecycle == [
        "acquired",
        "released",
    ]


def test_failed_acquisition_is_not_cached(
    owner,
    monkeypatch,
    tmp_path,
):
    attempts = []

    error = RegistryAdmissionUnavailableError(
        "Migration is active"
    )

    @contextmanager
    def acquire():
        attempts.append("attempt")

        if len(attempts) == 1:
            raise error

        yield tmp_path

    monkeypatch.setattr(
        process_admission,
        "registry_runtime_admission",
        acquire,
    )
    monkeypatch.setattr(
        process_admission,
        "_read_authoritative_root",
        lambda _: tmp_path / "registry",
    )
    monkeypatch.setattr(
        process_admission,
        "_verify_legacy_retirement",
        lambda: None,
    )

    with pytest.raises(
        RegistryAdmissionUnavailableError
    ) as exc_info:
        owner.ensure()

    assert exc_info.value is error
    assert attempts == ["attempt"]

    owner.ensure()
    owner.ensure()

    assert attempts == [
        "attempt",
        "attempt",
    ]


def test_concurrent_ensure_acquires_only_once(
    owner,
    lifecycle,
):
    workers = 8

    barrier = threading.Barrier(
        workers
    )

    def ensure():
        barrier.wait(timeout=10)
        owner.ensure()

    with ThreadPoolExecutor(
        max_workers=workers
    ) as executor:
        futures = [
            executor.submit(ensure)
            for _ in range(workers)
        ]

        for future in futures:
            future.result(timeout=15)

    assert lifecycle == ["acquired"]


def test_inherited_owner_rejects_acquisition(
    owner,
    lifecycle,
    monkeypatch,
):
    original_pid = os.getpid()

    with monkeypatch.context() as patch:
        patch.setattr(
            process_admission.os,
            "getpid",
            lambda: original_pid + 1,
        )

        with pytest.raises(
            RegistryAdmissionError,
            match="Inherited",
        ):
            owner.ensure()

    assert lifecycle == []


def test_inherited_shutdown_does_not_release(
    owner,
    lifecycle,
    monkeypatch,
):
    owner.ensure()

    original_pid = os.getpid()

    with monkeypatch.context() as patch:
        patch.setattr(
            process_admission.os,
            "getpid",
            lambda: original_pid + 1,
        )

        owner._close_at_exit()

    assert lifecycle == ["acquired"]

    owner._close_at_exit()

    assert lifecycle == [
        "acquired",
        "released",
    ]


def test_public_api_delegates_to_process_owner(
    owner,
    lifecycle,
    monkeypatch,
):
    monkeypatch.setattr(
        process_admission,
        "_process_admission",
        owner,
    )

    process_admission.ensure_process_registry_admission()
    process_admission.ensure_process_registry_admission()

    assert lifecycle == ["acquired"]


@pytest.mark.skipif(
    os.name != "nt",
    reason="Requires native Windows registry admission",
)
def test_real_admission_retained_until_shutdown(
    owner,
    tmp_path,
    monkeypatch,
):
    from contextor.core import registry_admission

    directory = tmp_path / "admission"
    directory.mkdir()

    monkeypatch.setattr(
        registry_admission,
        "_registry_coordination_directory",
        lambda: directory,
    )

    monkeypatch.setattr(
        process_admission,
        "_read_authoritative_root",
        lambda _: tmp_path / "registry",
    )
    monkeypatch.setattr(
        process_admission,
        "_verify_legacy_retirement",
        lambda: None,
    )

    owner.ensure()
    owner.ensure()

    with pytest.raises(
        RegistryAdmissionUnavailableError
    ):
        with registry_admission.registry_migration_admission():
            pytest.fail(
                "Migration admitted during runtime ownership"
            )

    owner._close_at_exit()

    with registry_admission.registry_migration_admission():
        pass

