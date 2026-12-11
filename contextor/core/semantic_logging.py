"""Opt-in per-invocation semantic evidence, separate from runtime tracing."""

import json
import logging
import os
import tempfile
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path

from contextor.core.paths import semantic_logging_settings_path, semantic_logs_dir


MAX_SAMPLE_LIMIT = 100
SEMANTIC_LOG_SUPPRESSION_ENV = "CONTEXTOR_SEMANTIC_LOG_SUPPRESSED"
_suppressed = ContextVar("semantic_logging_suppressed", default=False)
_logger = logging.getLogger(__name__)


def load_sample_limit() -> int:
    try:
        value = json.loads(semantic_logging_settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return 0
    return value if type(value) is int and 0 <= value <= MAX_SAMPLE_LIMIT else 0


def save_sample_limit(value: int) -> None:
    if type(value) is not int or not 0 <= value <= MAX_SAMPLE_LIMIT:
        raise ValueError(f"Semantic sample limit must be an integer from 0 to {MAX_SAMPLE_LIMIT}.")
    target = semantic_logging_settings_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent,
            prefix=target.name + ".", suffix=".tmp", delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump(value, handle)
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


@contextmanager
def suppress_semantic_logging():
    token = _suppressed.set(True)
    try:
        yield
    finally:
        _suppressed.reset(token)


def _warn_stopped(exc: Exception) -> None:
    try:
        _logger.warning("Semantic logging stopped for this invocation (%s).", type(exc).__name__)
    except Exception:
        # A logging handler may itself fail. Never propagate that failure.
        pass


def begin_semantic_log(tool: str) -> "SemanticLog | None":
    try:
        if _suppressed.get() or os.environ.get(SEMANTIC_LOG_SUPPRESSION_ENV) == "1":
            return None
        limit = load_sample_limit()
        if limit == 0:
            return None
        return SemanticLog(tool, limit)
    except Exception as exc:
        _warn_stopped(exc)
        return None


def _quarantine(path: Path) -> None:
    try:
        path.rename(path.with_suffix(".partial"))
    except Exception:
        # Storage may be unavailable even for quarantine. Readers must validate.
        pass


def _recover_failed_write(path: Path, *, created: bool, offset: int | None) -> None:
    try:
        if created:
            path.unlink(missing_ok=True)
        elif offset is not None:
            with path.open("r+b", buffering=0) as handle:
                handle.truncate(offset)
    except Exception:
        _quarantine(path)


def _write_record(handle, line: bytes) -> None:
    if handle.write(line) != len(line):
        raise OSError("Incomplete semantic log record write.")


class SemanticLog:
    """One synchronous invocation's recorder; never shared across invocations."""

    def __init__(self, tool: str, limit: int):
        if not tool.isidentifier():
            raise ValueError("Invalid semantic log tool identifier.")
        self._tool = tool
        self._limit = limit
        self._invocation_id = uuid.uuid4().hex
        self._counts: dict[str, int] = {}
        self._sequence = 0
        self._path: Path | None = None
        self._failed = False

    def wants(self, point: str) -> bool:
        return not self._failed and self._counts.get(point, 0) < self._limit

    def emit(self, point: str, **facts: object) -> None:
        if not self.wants(point):
            return
        path = self._path
        created = False
        offset = None
        try:
            now = datetime.now(timezone.utc)
            record = {
                "schema_version": 1,
                "tool": self._tool,
                "invocation_id": self._invocation_id,
                "sequence": self._sequence + 1,
                "timestamp": now.isoformat(),
                "point": point,
                "facts": facts,
            }
            line = (json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
            if path is None:
                directory = semantic_logs_dir()
                directory.mkdir(parents=True, exist_ok=True)
                stamp = now.strftime("%Y%m%dT%H%M%S%fZ")
                path = directory / f"{self._tool}_{stamp}_{self._invocation_id}.jsonl"
                with path.open("xb", buffering=0) as handle:
                    created = True
                    _write_record(handle, line)
            else:
                with path.open("r+b", buffering=0) as handle:
                    offset = handle.seek(0, os.SEEK_END)
                    _write_record(handle, line)
            self._path = path
            self._sequence += 1
            self._counts[point] = self._counts.get(point, 0) + 1
        except Exception as exc:
            self._failed = True
            if path is not None:
                _recover_failed_write(path, created=created, offset=offset)
            _warn_stopped(exc)
