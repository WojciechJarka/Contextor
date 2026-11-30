import asyncio
from contextlib import contextmanager
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from contextor import mcp_process_registry
from contextor.core.analysis.full_analysis_coordinator import run_full_analysis_exclusive
from contextor.core.api.facade import ContextorFacade
from contextor.core.errors import AnalysisCancelled
from contextor.mcp import runtime as mcp_runtime
from contextor.mcp.query_helpers import bounded_items
from contextor.mcp_process_registry import registry_dir


_analysis_lock = threading.Condition()
_analysis_execution_active = False
_analysis_job_lock = threading.RLock()
_analysis_tasks: dict[str, threading.Thread] = {}
_analysis_jobs_by_repo: dict[str, str] = {}
_analysis_requests: dict[str, tuple[str, Path | None, tuple[str, ...]]] = {}
_analysis_shutdown_event = threading.Event()
_ANALYSIS_JOB_REPLACE_ATTEMPTS = 4
_ANALYSIS_JOB_REPLACE_RETRY_SECONDS = 0.05


def _analysis_shutdown_requested() -> bool:
    return _analysis_shutdown_event.is_set()


@contextmanager
def _analysis_execution():
    global _analysis_execution_active

    with _analysis_lock:
        _analysis_lock.wait_for(
            lambda: (
                _analysis_shutdown_requested()
                or not _analysis_execution_active
            )
        )

        if _analysis_shutdown_requested():
            raise AnalysisCancelled("Analysis cancelled before execution.")

        _analysis_execution_active = True

    try:
        yield
    finally:
        with _analysis_lock:
            _analysis_execution_active = False
            _analysis_lock.notify_all()


def _analysis_progress_callback(
    *_args,
) -> bool:
    return not _analysis_shutdown_event.is_set()


def request_analysis_shutdown(
    *,
    timeout: float = 1.5,
) -> int:
    with _analysis_job_lock:
        _analysis_shutdown_event.set()
        tasks = tuple(_analysis_tasks.values())
    with _analysis_lock:
        _analysis_lock.notify_all()
    deadline = time.monotonic() + max(
        0.0,
        timeout,
    )
    current = threading.current_thread()
    for task in tasks:
        if task is current:
            continue
        remaining = max(
            0.0,
            deadline - time.monotonic(),
        )
        task.join(timeout=remaining)
    return sum(
        1
        for task in tasks
        if task is not current and task.is_alive()
    )


def _mcp_cache_root(root: Path) -> Path:
    from contextor.core.paths import app_cache_dir

    return app_cache_dir()


def _analysis_job_dir(root: Path) -> Path:
    return root / ".contextor" / "analysis_jobs"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _job_path(root: Path, job_id: str) -> Path:
    if len(job_id) != 32 or any(char not in "0123456789abcdef" for char in job_id):
        raise ValueError("Invalid analysis job ID.")
    return _analysis_job_dir(root) / f"{job_id}.json"


def _write_analysis_job(root: Path, job: dict) -> None:
    directory = _analysis_job_dir(root)
    directory.mkdir(parents=True, exist_ok=True)
    target = _job_path(root, str(job["job_id"]))
    temporary = target.with_name(f"{target.name}.{uuid4().hex}.tmp")
    payload = {**job, "updated_at": _utc_now()}
    with _analysis_job_lock:
        temporary.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        for attempt in range(_ANALYSIS_JOB_REPLACE_ATTEMPTS):
            try:
                os.replace(temporary, target)
                break
            except PermissionError:
                if attempt + 1 >= _ANALYSIS_JOB_REPLACE_ATTEMPTS:
                    raise
                time.sleep(_ANALYSIS_JOB_REPLACE_RETRY_SECONDS)


def _read_analysis_job(root: Path, job_id: str) -> dict | None:
    try:
        path = _job_path(root, job_id)
    except ValueError:
        return None
    try:
        with _analysis_job_lock:
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _latest_analysis_job(root: Path) -> dict | None:
    directory = _analysis_job_dir(root)
    if not directory.is_dir():
        return None
    candidates = sorted(
        directory.glob("*.json"),
        key=lambda path: path.stat().st_mtime_ns,
        reverse=True,
    )
    for path in candidates:
        job = _read_analysis_job(root, path.stem)
        if job is not None:
            return job
    return None


def _is_current_process_analysis_task_active(job_id: str) -> bool:
    with _analysis_job_lock:
        task = _analysis_tasks.get(job_id)
        return task is not None and task.is_alive()


def _analysis_job_interruption(job: dict) -> tuple[str, str] | None:
    owner_pid = job.get("owner_pid")

    if type(owner_pid) is not int or owner_pid <= 0:
        return None

    if mcp_process_registry.sys_platform_is_windows():
        owner_state = mcp_process_registry.classify_registered_windows_process(
            {
                "pid": owner_pid,
                "creation_time": job.get("owner_creation_time"),
                "executable": job.get("owner_executable"),
            }
        )
    else:
        probe = mcp_process_registry.probe_process_identity(owner_pid)
        owner_state = "DEAD" if probe.state == "dead" else "UNKNOWN"

    if owner_state == "DEAD":
        return (
            "owner_process_changed",
            "The process that owned this analysis job is no longer active.",
        )

    if owner_state == "IDENTITY_MISMATCH":
        return (
            "owner_process_changed",
            "The recorded owner process identity no longer matches.",
        )

    if owner_pid == os.getpid():
        if not _is_current_process_analysis_task_active(
            str(job.get("job_id") or "")
        ):
            return (
                "worker_not_active",
                "The analysis worker for this job is no longer active.",
            )

    return None


def _reconcile_analysis_job(root: Path, job: dict) -> dict:
    if job.get("status") not in {"queued", "running"}:
        return job

    job_id = str(job.get("job_id") or "")

    with _analysis_job_lock:
        current = _read_analysis_job(root, job_id)

        if not isinstance(current, dict):
            return job

        if current.get("status") not in {"queued", "running"}:
            return current

        interruption = _analysis_job_interruption(current)

        if interruption is None:
            return current

        latest = _read_analysis_job(root, job_id)

        if not isinstance(latest, dict):
            return current

        if latest.get("status") not in {"queued", "running"}:
            return latest

        identity_fields = (
            "job_id",
            "owner_pid",
            "owner_creation_time",
            "owner_executable",
        )

        if any(
            latest.get(field) != current.get(field)
            for field in identity_fields
        ):
            return latest

        interruption_error, interruption_message = interruption

        reconciled = {
            **latest,
            "status": "interrupted",
            "completed_at": _utc_now(),
            "message": interruption_message,
            "error": interruption_error,
        }

        try:
            _write_analysis_job(root, reconciled)
        except OSError as exc:
            reconciled = {
                **reconciled,
                "message": (
                    f"{interruption_message} "
                    "Durable reconciliation persistence failed: "
                    f"{type(exc).__name__}: {exc}"
                ),
            }

        return reconciled


def _active_analysis_jobs(root: Path) -> list[dict]:
    """Return readable queued/running jobs without confirmed
    interruption, in deterministic newest-first order."""
    directory = _analysis_job_dir(root)
    if not directory.is_dir():
        return []

    candidates: list[tuple[int, str, dict]] = []

    for path in directory.glob("*.json"):
        job = _read_analysis_job(root, path.stem)
        if job is None or job.get("status") not in {"queued", "running"}:
            continue
        if _analysis_job_interruption(job) is not None:
            continue

        try:
            mtime_ns = path.stat().st_mtime_ns
        except OSError:
            continue

        candidates.append(
            (
                mtime_ns,
                path.stem,
                job,
            )
        )

    candidates.sort(
        key=lambda item: (
            -item[0],
            item[1],
        )
    )

    return [
        item[2]
        for item in candidates
    ]





def _public_job(
    job: dict,
    *,
    reused: bool = False,
    max_skipped_files: int | None = 10,
) -> dict:
    visible = {
        key: job.get(key)
        for key in (
            "job_id", "operation", "repo_path", "target", "status",
            "created_at", "started_at", "completed_at", "updated_at",
            "message", "error", "live_publish_status",
            "live_publish_revision", "live_publish_warning",
            "live_publish_idempotency_key",
            "live_publish_job_id", "live_publish_service_instance_id",
            "live_publish_process_start_identity",
            "live_publish_expected_state_id", "live_publish_expected_revision",
        )
    }
    visible["source"] = job.get("source", "mcp")
    if "skipped_python_files" in job:
        skipped_files = list(job["skipped_python_files"])
        selected, total, truncated = bounded_items(skipped_files, max_skipped_files)
        visible["analysis_coverage"] = {
            "skipped_python_files": {
                "total": total,
                "syntax_error_count": sum(
                    "not valid Python" in str(item.get("reason", ""))
                    for item in skipped_files
                ),
                "truncated": truncated,
                "items": selected,
            }
        }
    visible["reused"] = reused
    return visible


def _stderr_log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


async def _run_analysis_worker(
    operation: str,
    root: Path,
    target: Path | None = None,
    exclude_paths: list[str] | None = None,
    log=None,
) -> dict:
    effective_log = log or _stderr_log

    def run() -> dict:
        with _analysis_execution():
            previous_cache = os.environ.get("CONTEXTOR_CACHE_DIR")
            previous_registry = os.environ.get("CONTEXTOR_MCP_PROCESS_REGISTRY")
            os.environ["CONTEXTOR_CACHE_DIR"] = str(_mcp_cache_root(root))
            if previous_registry is None:
                os.environ[
                    "CONTEXTOR_MCP_PROCESS_REGISTRY"
                ] = str(registry_dir(root))
            try:
                if operation == "project":
                    _, result = run_full_analysis_exclusive(
                        str(root),
                        owner="mcp_analysis",
                        log=effective_log,
                        progress_callback=_analysis_progress_callback,
                        additional_excludes=exclude_paths,
                        is_cancelled=_analysis_shutdown_requested,
                    )
                    if result is None:
                        raise RuntimeError("Analysis returned no canonical state.")
                    skipped_files = (getattr(result, "summary_data", {}) or {}).get(
                        "skipped_files", []
                    )
                    if not isinstance(skipped_files, list):
                        skipped_files = []
                    return {
                        "skipped_python_files": skipped_files,
                        "live_publish_status": getattr(
                            result,
                            "live_publish_status",
                            "not_attempted",
                        ),
                        "live_publish_revision": getattr(
                            result,
                            "live_publish_revision",
                            None,
                        ),
                        "live_publish_warning": getattr(
                            result,
                            "live_publish_warning",
                            None,
                        ),
                        "live_publish_idempotency_key": getattr(result, "live_publish_idempotency_key", None),
                        "live_publish_job_id": getattr(result, "live_publish_job_id", None),
                        "live_publish_service_instance_id": getattr(result, "live_publish_service_instance_id", None),
                        "live_publish_process_start_identity": getattr(result, "live_publish_process_start_identity", None),
                        "live_publish_expected_state_id": getattr(result, "live_publish_expected_state_id", None),
                        "live_publish_expected_revision": getattr(result, "live_publish_expected_revision", None),
                    }
                if operation == "layer":
                    ContextorFacade.analyze_layer(
                        str(root), str(target), log=effective_log,
                        progress_callback=_analysis_progress_callback,
                        additional_excludes=exclude_paths,
                        is_cancelled=_analysis_shutdown_requested,
                    )
                elif operation == "single_file":
                    ContextorFacade.analyze_single_file(
                        str(target), str(root), log=effective_log,
                        progress_callback=_analysis_progress_callback,
                        additional_excludes=exclude_paths,
                        is_cancelled=_analysis_shutdown_requested,
                    )
                else:
                    raise ValueError(f"Unsupported analysis operation: {operation}")
                return {}
            finally:
                if previous_cache is None:
                    os.environ.pop("CONTEXTOR_CACHE_DIR", None)
                else:
                    os.environ["CONTEXTOR_CACHE_DIR"] = previous_cache
                if previous_registry is None:
                    os.environ.pop("CONTEXTOR_MCP_PROCESS_REGISTRY", None)
                else:
                    os.environ["CONTEXTOR_MCP_PROCESS_REGISTRY"] = previous_registry

    return await asyncio.to_thread(run)


async def _execute_analysis_job(
    root: Path,
    job: dict,
    target: Path | None,
    exclude_paths: list[str] | None,
) -> None:
    job = {
        **job, "status": "running", "started_at": _utc_now(),
        "message": "Analysis started.",
    }

    def persist_job(phase: str) -> bool:
        try:
            _write_analysis_job(root, job)
        except OSError as exc:
            _stderr_log(
                f"[analysis-job-persistence] phase={phase} "
                f"job_id={job.get('job_id')} "
                f"{type(exc).__name__}: {exc}"
            )
            return False
        return True

    persist_job("initial_running")

    def job_log(message: str) -> None:
        nonlocal job
        _stderr_log(message)
        job = {**job, "message": str(message)}
        persist_job("progress")

    def verify_canonical_engine(cache_key: str, engine: object, published_rev: object) -> None:
        if engine is None:
            mcp_runtime._live_engines.pop(cache_key, None)
            mcp_runtime._live_engine_revisions.pop(cache_key, None)
            raise RuntimeError(
                "Analysis completed and LIVE publication returned, "
                "but canonical state could not be loaded."
            )

        engine_state = getattr(engine, "state", None)
        canonical_rev = getattr(engine_state, "revision", None)
        if canonical_rev is None:
            mcp_runtime._live_engines.pop(cache_key, None)
            mcp_runtime._live_engine_revisions.pop(cache_key, None)
            raise RuntimeError(
                "Canonical state loaded after analysis without a revision."
            )

        canonical_rev = int(canonical_rev)
        published_rev = int(published_rev)
        if canonical_rev != published_rev:
            mcp_runtime._live_engines.pop(cache_key, None)
            mcp_runtime._live_engine_revisions.pop(cache_key, None)
            raise RuntimeError(
                "Canonical revision mismatch after full analysis: "
                f"loaded={canonical_rev}, published={published_rev}."
            )

        mcp_runtime._live_engine_revisions[cache_key] = canonical_rev

    try:
        analysis_outcome = await _run_analysis_worker(
            str(job["operation"]), root, target, exclude_paths, log=job_log
        )
        if job["operation"] == "project":
            pub_status = (
                (analysis_outcome or {}).get("live_publish_status")
            )
            pub_rev = (
                (analysis_outcome or {}).get("live_publish_revision")
            )
            pub_warn = (
                (analysis_outcome or {}).get("live_publish_warning")
            )
            job = {
                **job,
                "live_publish_status": pub_status or "failed",
                "live_publish_revision": pub_rev,
                "live_publish_warning": pub_warn,
                **{
                    key: (analysis_outcome or {}).get(key)
                    for key in (
                        "live_publish_idempotency_key",
                        "live_publish_job_id",
                        "live_publish_service_instance_id",
                        "live_publish_process_start_identity",
                        "live_publish_expected_state_id",
                        "live_publish_expected_revision",
                    )
                },
            }

            cold_migration = False
            with mcp_runtime._engine_cache_transaction(root) as cache_key:
                if pub_status == "success" and pub_rev is not None:
                    mcp_runtime._live_engines.pop(cache_key, None)
                    mcp_runtime._live_engine_revisions.pop(cache_key, None)
                    engine = mcp_runtime.get_or_init_engine(
                        root, _defer_migration=True
                    )
                    cold_migration = engine is mcp_runtime._MIGRATION_NEEDED
                    if not cold_migration:
                        verify_canonical_engine(cache_key, engine, pub_rev)
                else:
                    mcp_runtime._live_engines.pop(cache_key, None)
                    mcp_runtime._live_engine_revisions.pop(cache_key, None)
            if cold_migration:
                mcp_runtime.get_or_init_engine(root)
                with mcp_runtime._engine_cache_transaction(root) as cache_key:
                    engine = mcp_runtime._live_engines.get(cache_key)
                    verify_canonical_engine(cache_key, engine, pub_rev)
        publish_status = job.get("live_publish_status")
        completed_message = "Analysis completed successfully."
        if job["operation"] == "project" and publish_status == "recovery_required":
            completed_message = (
                "Analysis completed; canonical LIVE publication was accepted "
                "but recovery verification is required."
            )
        elif job["operation"] == "project" and publish_status != "success":
            completed_message = (
                "Analysis completed, but canonical LIVE publish "
                f"{publish_status or 'failed'}."
            )
        job = {
            **job, **(analysis_outcome or {}), "status": "completed",
            "completed_at": _utc_now(), "message": completed_message, "error": None,
        }
        persist_job("completed")
    except AnalysisCancelled as exc:
        live_publish_status = job.get("live_publish_status")
        if live_publish_status == "pending":
            live_publish_status = "not_attempted"
        job = {
            **job,
            "status": "cancelled",
            "completed_at": _utc_now(),
            "message": str(exc),
            "error": None,
            "live_publish_status": live_publish_status,
        }
        persist_job("cancelled")
    except Exception as exc:
        live_publish_status = job.get("live_publish_status")
        if job.get("operation") == "project" and live_publish_status == "pending":
            live_publish_status = "not_attempted"
        job = {
            **job, "status": "failed", "completed_at": _utc_now(),
            "message": "Analysis failed.",
            "error": f"{type(exc).__name__}: {exc}",
            "live_publish_status": live_publish_status,
        }
        persist_job("failed")
    finally:
        with _analysis_job_lock:
            _analysis_tasks.pop(str(job["job_id"]), None)
            _analysis_requests.pop(str(job["job_id"]), None)
            if _analysis_jobs_by_repo.get(str(root)) == job["job_id"]:
                _analysis_jobs_by_repo.pop(str(root), None)


def _start_analysis_job(
    operation: str,
    root: Path,
    target: Path | None = None,
    exclude_paths: list[str] | None = None,
) -> dict:
    request_excludes = tuple(exclude_paths or ())
    request_identity = (operation, target, request_excludes)
    repo_key = str(root)
    with _analysis_job_lock:
        if _analysis_shutdown_event.is_set():
            return {
                "status": "rejected",
                "reason": "analysis_shutdown_requested",
                "reused": False,
                "message": (
                    "The analysis service is shutting down "
                    "and cannot accept analysis requests."
                ),
            }
        active_id = _analysis_jobs_by_repo.get(repo_key)
        active_task = _analysis_tasks.get(active_id) if active_id else None
        if active_id and active_task is not None and active_task.is_alive():
            if _analysis_requests.get(active_id) == request_identity:
                existing = _read_analysis_job(root, active_id)
                if (
                    isinstance(existing, dict)
                    and existing.get("job_id") == active_id
                    and existing.get("repo_path") == repo_key
                    and existing.get("operation") == operation
                    and existing.get("target") == (
                        str(target) if target is not None else None
                    )
                    and existing.get("exclude_paths") == list(request_excludes)
                ):
                    return _public_job(existing, reused=True)
            return {
                "status": "rejected",
                "reason": "another_analysis_active",
                "active_job_id": active_id,
                "reused": False,
                "message": (
                    "An analysis is already active for this repository. "
                    "Use get_analysis_status with active_job_id."
                ),
            }
        job_id = uuid4().hex
        owner_pid = os.getpid()
        owner_identity = mcp_process_registry.probe_process_identity(owner_pid)
        job = {
            "job_id": job_id, "operation": operation, "repo_path": repo_key,
            "target": str(target) if target is not None else None,
            "exclude_paths": list(request_excludes), "status": "queued",
            "created_at": _utc_now(), "started_at": None, "completed_at": None,
            "message": "Analysis accepted.", "error": None,
            "live_publish_status": (
                "pending" if operation == "project" else "not_applicable"
            ),
            "live_publish_revision": None, "live_publish_warning": None,
            "live_publish_idempotency_key": None,
            "live_publish_job_id": None,
            "live_publish_service_instance_id": None,
            "live_publish_process_start_identity": None,
            "live_publish_expected_state_id": None,
            "live_publish_expected_revision": None,
            "owner_pid": owner_pid,
            "owner_creation_time": (
                owner_identity.creation_time
                if owner_identity.state == "alive"
                else None
            ),
            "owner_executable": (
                owner_identity.image
                if owner_identity.state == "alive"
                else None
            ),
        }
        _write_analysis_job(root, job)
        def run_job() -> None:
            asyncio.run(_execute_analysis_job(root, job, target, list(request_excludes)))
        try:
            task = threading.Thread(
                target=run_job, name=f"contextor-analysis-{job_id}", daemon=True
            )
            _analysis_jobs_by_repo[repo_key] = job_id
            _analysis_tasks[job_id] = task
            _analysis_requests[job_id] = request_identity
            task.start()
        except Exception as exc:
            _analysis_tasks.pop(job_id, None)
            _analysis_requests.pop(job_id, None)
            if _analysis_jobs_by_repo.get(repo_key) == job_id:
                _analysis_jobs_by_repo.pop(repo_key, None)
            failed_job = {
                **job,
                "status": "failed",
                "completed_at": _utc_now(),
                "message": "Analysis could not be started.",
                "error": f"{type(exc).__name__}: {exc}",
                "live_publish_status": (
                    "not_attempted" if operation == "project"
                    else job["live_publish_status"]
                ),
            }
            try:
                _write_analysis_job(root, failed_job)
            except OSError as persistence_exc:
                _stderr_log(
                    f"[analysis-job-persistence] phase=start_failed "
                    f"job_id={job_id} "
                    f"{type(persistence_exc).__name__}: {persistence_exc}"
                )
            raise
        return _public_job(job)
