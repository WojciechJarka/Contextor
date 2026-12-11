import json
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import pytest

from contextor.core import semantic_logging as sl
from contextor.core.paths import semantic_logging_settings_path, semantic_logs_dir


@pytest.fixture(autouse=True)
def isolated_semantic_settings(isolated_dirs, monkeypatch, suppress_semantic_logging_in_tests):
    monkeypatch.delenv(sl.SEMANTIC_LOG_SUPPRESSION_ENV, raising=False)


def records():
    return [
        [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for path in sorted(semantic_logs_dir().glob("*.jsonl"))
    ]


def test_default_and_zero_do_not_allocate_recorder_or_resolve_logs(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("disabled logger must not allocate or resolve log storage")
    monkeypatch.setattr(sl, "SemanticLog", forbidden)
    monkeypatch.setattr(sl, "semantic_logs_dir", forbidden)
    assert sl.load_sample_limit() == 0
    assert sl.begin_semantic_log("tool") is None
    assert not semantic_logging_settings_path().exists()
    sl.save_sample_limit(0)
    assert sl.begin_semantic_log("tool") is None
    assert not semantic_logs_dir().exists()


@pytest.mark.parametrize("value", [-1, 101, True, 1.0, "1", None, {}])
def test_invalid_setting_fails_closed(value):
    with pytest.raises(ValueError):
        sl.save_sample_limit(value)
    path = semantic_logging_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    assert sl.begin_semantic_log("tool") is None


def test_lazy_per_point_limits_and_next_invocation_setting():
    sl.save_sample_limit(2)
    first = sl.begin_semantic_log("tool")
    assert first is not None
    assert not semantic_logs_dir().exists()
    sl.save_sample_limit(1)
    second = sl.begin_semantic_log("tool")
    assert second is not None
    for n in range(4):
        first.emit("read", n=n)
        first.emit("decision", n=n)
        second.emit("read", n=n)
    assert not first.wants("read")
    assert first.wants("new_point")
    assert not second.wants("read")
    by_size = sorted(records(), key=len)
    assert [len(group) for group in by_size] == [1, 4]
    assert [row["sequence"] for row in by_size[1]] == [1, 2, 3, 4]
    assert [row["facts"]["n"] for row in by_size[1]] == [0, 0, 1, 1]
    assert len({row["invocation_id"] for group in by_size for row in group}) == 2
    for group in by_size:
        assert len({row["invocation_id"] for row in group}) == 1
        assert all(row["tool"] == "tool" and row["schema_version"] == 1 for row in group)
    sl.save_sample_limit(0)
    assert sl.begin_semantic_log("tool") is None


def test_concurrent_invocations_have_separate_files():
    sl.save_sample_limit(1)
    def run(index):
        log = sl.begin_semantic_log("tool")
        log.emit("point", index=index)
        log.emit("point", index=-1)
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(run, range(16)))
    groups = records()
    assert len(groups) == 16
    assert all(len(group) == 1 for group in groups)
    assert {group[0]["facts"]["index"] for group in groups} == set(range(16))
    assert len({group[0]["invocation_id"] for group in groups}) == 16


def test_atomic_replace_failure_preserves_previous_value(monkeypatch):
    sl.save_sample_limit(3)
    def fail(*args):
        raise OSError("replace failed")
    monkeypatch.setattr(sl.os, "replace", fail)
    with pytest.raises(OSError):
        sl.save_sample_limit(5)
    assert sl.load_sample_limit() == 3
    assert list(semantic_logging_settings_path().parent.glob("semantic_logging.json.*.tmp")) == []


def test_logger_io_failure_does_not_escape(monkeypatch, caplog):
    sl.save_sample_limit(1)
    log = sl.begin_semantic_log("tool")
    def fail():
        raise OSError("sensitive detail")
    monkeypatch.setattr(sl, "semantic_logs_dir", fail)
    log.emit("point", text="sensitive fact")
    assert not log.wants("point")
    assert not semantic_logs_dir().exists()
    assert "Semantic logging stopped" in caplog.text
    assert "sensitive detail" not in caplog.text
    assert "sensitive fact" not in caplog.text


def test_logger_warning_handler_failure_does_not_escape(monkeypatch):
    sl.save_sample_limit(1)
    log = sl.begin_semantic_log("tool")
    class BrokenHandler(logging.Handler):
        def emit(self, record):
            raise OSError("handler failed")
    handler = BrokenHandler()
    sl._logger.addHandler(handler)
    previous_level = sl._logger.level
    sl._logger.setLevel(logging.WARNING)
    def fail():
        raise OSError("storage failed")
    monkeypatch.setattr(sl, "semantic_logs_dir", fail)
    try:
        # Positive witness: the handler really does propagate an exception.
        with pytest.raises(OSError, match="handler failed"):
            sl._logger.warning("probe")
        log.emit("point", value=1)
        assert not log.wants("point")
        # Failure during setup also cannot escape, including its warning.
        monkeypatch.setattr(sl, "load_sample_limit", fail)
        assert sl.begin_semantic_log("tool") is None
    finally:
        sl._logger.removeHandler(handler)
        sl._logger.setLevel(previous_level)
        handler.close()


@pytest.mark.parametrize("short_write", [False, True])
@pytest.mark.parametrize("first_record", [False, True])
def test_failed_write_restores_last_complete_record(monkeypatch, short_write, first_record):
    sl.save_sample_limit(2)
    log = sl.begin_semantic_log("tool")
    before = None
    path = None
    if not first_record:
        log.emit("point", n=1)
        path, = semantic_logs_dir().glob("*.jsonl")
        before = path.read_bytes()
    real_open = Path.open
    injected = False

    @contextmanager
    def broken_open(self, mode="r", *args, **kwargs):
        nonlocal injected
        with real_open(self, mode, *args, **kwargs) as handle:
            if not injected and self.suffix == ".jsonl" and mode == ("xb" if first_record else "r+b"):
                injected = True
                class PartialWriter:
                    def seek(self, *args):
                        return handle.seek(*args)
                    def write(self, data):
                        count = handle.write(data[:7])
                        assert count == 7
                        if short_write:
                            return count
                        raise OSError("injected after writing bytes")
                yield PartialWriter()
            else:
                yield handle

    monkeypatch.setattr(Path, "open", broken_open)
    log.emit("point", n=2)
    assert injected
    assert not log.wants("point")
    assert not log.wants("another_point")
    if first_record:
        assert list(semantic_logs_dir().iterdir()) == []
    else:
        assert path.read_bytes() == before
        assert records()[0][0]["facts"] == {"n": 1}
        assert len(records()[0]) == 1
    assert log._sequence == (0 if first_record else 1)


@pytest.mark.parametrize("rename_fails", [False, True])
def test_rollback_failure_quarantines_when_possible(monkeypatch, rename_fails):
    sl.save_sample_limit(2)
    log = sl.begin_semantic_log("tool")
    log.emit("point", n=1)
    path, = semantic_logs_dir().glob("*.jsonl")
    before = path.read_bytes()
    real_open = Path.open
    calls = 0

    @contextmanager
    def broken_open(self, mode="r", *args, **kwargs):
        nonlocal calls
        if self == path and mode == "r+b":
            calls += 1
            if calls == 2:
                raise OSError("rollback unavailable")
            with real_open(self, mode, *args, **kwargs) as handle:
                class PartialWriter:
                    def seek(self, *args):
                        return handle.seek(*args)
                    def write(self, data):
                        assert handle.write(data[:7]) == 7
                        raise OSError("write failed")
                yield PartialWriter()
        else:
            with real_open(self, mode, *args, **kwargs) as handle:
                yield handle

    monkeypatch.setattr(Path, "open", broken_open)
    if rename_fails:
        def fail_rename(*args, **kwargs):
            raise OSError("rename unavailable")
        monkeypatch.setattr(Path, "rename", fail_rename)
    log.emit("point", n=2)
    assert calls == 2
    assert not log.wants("point")
    if rename_fails:
        # Explicit limitation: no possible guarantee when recovery I/O also fails.
        assert path.read_bytes().startswith(before)
        assert not path.read_bytes().endswith(b"\n")
    else:
        assert not path.exists()
        assert path.with_suffix(".partial").read_bytes().startswith(before)
        assert records() == []


def test_serialization_failure_does_not_damage_existing_log():
    sl.save_sample_limit(2)
    log = sl.begin_semantic_log("tool")
    log.emit("point", n=1)
    path, = semantic_logs_dir().glob("*.jsonl")
    before = path.read_bytes()
    log.emit("point", n=float("nan"))
    assert not log.wants("point")
    assert path.read_bytes() == before


def test_suppression_precedes_configuration_access_and_restores(monkeypatch):
    sl.save_sample_limit(1)
    def forbidden():
        pytest.fail("profiling must not read semantic logging settings")
    with monkeypatch.context() as patch:
        patch.setattr(sl, "load_sample_limit", forbidden)
        with pytest.raises(RuntimeError):
            with sl.suppress_semantic_logging():
                assert sl.begin_semantic_log("tool") is None
                with sl.suppress_semantic_logging():
                    assert sl.begin_semantic_log("tool") is None
                raise RuntimeError("profile failed")
        patch.setenv(sl.SEMANTIC_LOG_SUPPRESSION_ENV, "1")
        assert sl.begin_semantic_log("tool") is None
    assert sl.begin_semantic_log("tool") is not None
    assert not semantic_logs_dir().exists()


def test_full_profile_suppresses_semantic_logging(tmp_path, monkeypatch):
    from contextor.core.analysis import profile_runner
    sl.save_sample_limit(1)
    def fake_run(*args, **kwargs):
        assert sl.begin_semantic_log("tool") is None
    monkeypatch.setattr(profile_runner, "run_full_analysis_exclusive", fake_run)
    monkeypatch.setattr(profile_runner, "build_analysis_profile", lambda *a, **k: {})
    profile_runner.run_analysis_profile(tmp_path)
    assert sl.begin_semantic_log("tool") is not None


def test_probe_suppresses_warmup_and_samples(tmp_path, monkeypatch):
    from contextor.core.profiling import runner
    from types import SimpleNamespace
    sl.save_sample_limit(1)
    calls = []
    def run_scope(*args):
        assert sl.begin_semantic_log("tool") is None
        calls.append(True)
        return {"status": "ok"}
    monkeypatch.setattr(runner, "validate_probe_request", lambda *a: ("ping",))
    monkeypatch.setattr(runner, "get_scope", lambda *a: SimpleNamespace(run_scope=run_scope))
    result = runner.run_probe(tmp_path, "live.ping", ["ping"], 2, 1, "summary")
    assert result["status"] == "ok"
    assert len(calls) == 3
    assert sl.begin_semantic_log("tool") is not None
