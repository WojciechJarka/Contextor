"""
contextor/core/paths.py

CENTRAL PATH RESOLUTION

Single source of truth for every location Contextor reads from or writes to.

Rules enforced here:

- Contextor never writes analysis artifacts into the analyzed repository.
  Opt-in semantic logs may be written into Contextor's own source checkout.
- No path is ever resolved against the current working directory.
- Cache is namespaced per analyzed repository by absolute-path hash,
  so two repositories with the same folder name never share state.
"""

import hashlib
import os
import uuid
from pathlib import Path

# ==========================================================
# INSTALLATION ROOT
# ==========================================================


def package_root() -> Path:
    """
    Directory containing the Contextor installation.

    contextor/core/paths.py -> contextor/ -> installation root.
    """

    return Path(__file__).resolve().parents[2]


def _legacy_runtime_logs_dir() -> Path:
    """Canonical per-user directory for Contextor runtime diagnostic traces."""

    return state_dir() / "logs"


def _resolve_runtime_logs_dir() -> Path:
    if os.name != "nt":
        return _legacy_runtime_logs_dir()

    from contextor.core.windows_private_storage import (
        private_resource_directory,
    )

    return private_resource_directory("logs")


def runtime_logs_dir() -> Path:
    return _resolve_runtime_logs_dir()


def _user_semantic_logs_dir() -> Path:
    return runtime_logs_dir() / "semantic"


def _resolve_semantic_logs_dir() -> Path:
    root = package_root()
    if not (root / "pyproject.toml").is_file() or not (root / ".git").exists():
        return _user_semantic_logs_dir()
    parent = root / "semantic_logs"
    directory = parent / "raw"
    for candidate in (parent, directory):
        if candidate.is_symlink() or candidate.is_junction():
            raise OSError("Refusing redirected semantic log directory.")
    return directory


def semantic_logs_dir() -> Path:
    """Semantic logs in the tool's source checkout, otherwise per-user storage."""
    return _resolve_semantic_logs_dir()


def semantic_logging_settings_path() -> Path:
    return state_dir() / "semantic_logging.json"


# ==========================================================
# RESOLUTION HELPERS
# ==========================================================


def _env_dir(variable: str) -> Path | None:
    """
    Directory named by an environment variable, if it is set.
    """

    value = os.environ.get(variable)

    return Path(value).expanduser().resolve() if value else None


def _platform_dir(windows_var: str, windows_sub: str, xdg_var: str, home_sub: Path) -> Path:
    """
    Per-user directory following the host platform's convention.
    """

    windows_base = os.environ.get(windows_var)

    if windows_base:
        return Path(windows_base) / windows_sub

    xdg_base = os.environ.get(xdg_var)

    if xdg_base:
        return Path(xdg_base) / "contextor"

    return Path.home() / home_sub


# ==========================================================
# OUTPUT
# ==========================================================


def output_dir() -> Path:
    """
    Directory receiving generated reports.

    Anchored to the installation, never to the process CWD, so that
    CLI and GUI always agree on where reports live.

    Override with the CONTEXTOR_OUTPUT_DIR environment variable.
    """

    return _env_dir("CONTEXTOR_OUTPUT_DIR") or package_root() / "output"


def repository_output_dir(
    repo_path: str | Path,
    *,
    base: str | Path | None = None,
) -> Path:
    """Resolve the output namespace of a registered repository."""
    from contextor.core.repository_identity import (
        RepositoryIdentityError,
        registry_meta_path,
    )

    meta_path = registry_meta_path(repo_path)

    if meta_path is None:
        raise RepositoryIdentityError(
            f"Repository is not registered: "
            f"{Path(repo_path).expanduser().resolve()}"
        )

    output_root = (
        output_dir()
        if base is None
        else Path(base).expanduser().resolve()
    )

    return (
        output_root
        / "repositories"
        / meta_path.parent.name
    )


def report_scope_dir(
    repo_path: str | Path,
    scope: str = "full",
    target: str | Path | None = None,
) -> Path:
    """Resolve a report namespace without creating directories."""
    root = Path(repo_path).expanduser().resolve()

    if scope == "full":
        if target is not None:
            raise ValueError(
                "FULL report scope cannot have a target"
            )

        return repository_output_dir(root) / "full"

    scope_dirs = {
        "layer": "layers",
        "automatic_layer": "automatic_layers",
        "single_file": "files",
    }

    if scope not in scope_dirs:
        raise ValueError(f"Unknown report scope: {scope}")

    if target is None:
        raise ValueError(
            f"Report scope {scope!r} requires a target"
        )

    candidate = Path(target).expanduser()

    if not candidate.is_absolute():
        candidate = root / candidate

    candidate = candidate.resolve()

    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError(
            "Report target is outside the repository"
        ) from exc

    if scope == "single_file" and relative == Path("."):
        raise ValueError(
            "Single-file report target cannot be the repository root"
        )

    scope_key = relative.as_posix()

    digest = hashlib.sha256(
        scope_key.encode("utf-8")
    ).hexdigest()

    return (
        repository_output_dir(root)
        / scope_dirs[scope]
        / digest
    )


def current_report_dir(
    repo_path: str | Path,
    scope: str = "full",
    target: str | Path | None = None,
) -> Path:
    """Resolve the current report directory for one scope."""
    return report_scope_dir(
        repo_path, scope, target
    ) / "current"


def new_report_run_id() -> str:
    """Create an analysis report run identity."""
    return uuid.uuid4().hex


def snapshot_report_dir(
    repo_path: str | Path,
    run_id: str,
    scope: str = "full",
    target: str | Path | None = None,
) -> Path:
    """Resolve one explicitly identified report snapshot."""
    if (
        not isinstance(run_id, str)
        or len(run_id) != 32
        or any(
            character not in "0123456789abcdef"
            for character in run_id
        )
    ):
        raise ValueError("Invalid report run identity")

    return (
        report_scope_dir(repo_path, scope, target)
        / "snapshots"
        / run_id
    )


def report_io_path(path: str | Path) -> Path:
    """Adapt a report path to the host filesystem API."""
    candidate = Path(path)

    if os.name != "nt":
        return candidate

    raw = str(candidate)

    if raw.startswith(("\\\\?\\", "\\\\.\\")):
        return candidate

    if not candidate.is_absolute():
        raw = os.path.abspath(raw)

    raw = os.path.normpath(raw)

    if raw.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + raw[2:])

    return Path("\\\\?\\" + raw)


def resolve_report_path(path: str | Path) -> Path:
    """
    Anchors a report path to the output directory.

    A relative path used to be resolved against the process working
    directory, so reports landed wherever the user happened to launch
    from and the GUI looked for them somewhere else entirely.

    Lives here rather than in the reporting package because that
    package's __init__ pulls in the whole reporting engine; writers that
    only need a path would otherwise have to import it lazily to dodge a
    cycle.
    """

    candidate = Path(path)

    if candidate.is_absolute():
        return candidate

    parts = candidate.parts

    # Callers historically prefixed paths with "output/"; that prefix is
    # now expressed by the output directory itself.
    if parts and parts[0] == "output":
        candidate = Path(*parts[1:]) if len(parts) > 1 else Path()

    return output_dir() / candidate


def atomic_write(path: str | Path, data: bytes | str, encoding: str = "utf-8") -> Path:
    """
    Writes a file via a temporary sibling and an atomic replace.

    An interrupted run must never leave a truncated report or cache entry
    that the next run would fail to read.
    """

    target = Path(path)

    ensure_dir(target.parent)

    payload = data.encode(encoding) if isinstance(data, str) else data

    temp_target = target.with_name(target.name + ".tmp")

    with open(temp_target, "wb") as handle:
        handle.write(payload)

    os.replace(temp_target, target)

    return target


# ==========================================================
# CACHE
# ==========================================================


def _legacy_app_cache_dir() -> Path:
    """
    User-level cache root for Contextor.

    Deliberately outside every analyzed repository: Contextor advertises
    read-only analysis and must not create files in inspected projects.

    Override with the CONTEXTOR_CACHE_DIR environment variable.
    """

    return (
        _env_dir("CONTEXTOR_CACHE_DIR")
        or _platform_dir(
            "LOCALAPPDATA",
            "Contextor/cache",
            "XDG_CACHE_HOME",
            Path(".cache") / "contextor",
        )
    ).resolve()


def _resolve_app_cache_dir() -> Path:
    if os.name != "nt":
        return _legacy_app_cache_dir()

    from contextor.core.windows_private_storage import (
        private_resource_directory,
        PrivateDirectoryError,
    )

    root = private_resource_directory("cache")
    configured = os.environ.get("CONTEXTOR_CACHE_DIR")

    if configured:
        candidate = Path(configured).expanduser()
        if (
            not candidate.is_absolute()
            or ".." in candidate.parts
            or candidate != root
        ):
            raise PrivateDirectoryError(
                "Cache override conflicts with protected storage"
            )

    return root


def app_cache_dir() -> Path:
    return _resolve_app_cache_dir()


def repo_key(root_path: str | Path) -> str:
    """
    Stable identifier for an analyzed repository.

    Derived from the absolute path, so repositories sharing a folder
    name ('/work/api' and '/private/api') stay isolated.
    """

    resolved = str(Path(root_path).expanduser().resolve())

    digest = hashlib.sha256(resolved.encode("utf-8")).hexdigest()[:16]

    return f"{Path(resolved).name}-{digest}"


def repo_cache_dir(root_path: str | Path) -> Path:
    """
    Cache directory dedicated to one analyzed repository identity.

    Registered repositories use their durable ``repo_id``. Before the first
    registration, callers retain the legacy path-derived cache location.
    """

    from contextor.core.repository_identity import read_repository_identity

    identity = read_repository_identity(root_path)
    if identity is not None:
        return app_cache_dir() / "repositories" / identity.repo_id
    return legacy_repo_cache_dir(root_path)


def legacy_repo_cache_dir(root_path: str | Path) -> Path:
    """Pre-identity cache location retained only for safe migration."""

    return app_cache_dir() / repo_key(root_path)


def prune_orphaned_repository_caches() -> dict[str, list[str]]:
    """Preserve repo-ID caches when registry authority is uncertain.

    Absence of an identity entry does not establish that its cache
    is disposable. Registry migration, unavailable storage or a
    temporarily incomplete registry can all produce missing IDs.

    Destructive cleanup requires a separate, explicit authority
    contract and must not run as an automatic startup operation.
    """
    return {"removed": [], "errors": []}


def prune_test_cache_entries() -> dict[str, list[str]]:
    """Preserve caches regardless of repository name.

    A test-like directory name is not evidence that the
    directory belongs to a disposable test fixture.
    """
    return {"removed": [], "errors": []}


def prune_superseded_legacy_repo_caches() -> dict[str, list[str]]:
    """Preserve legacy caches without verified deletion authority.

    The existence of engine_state.meta.json does not establish
    that a complete, usable committed generation supersedes
    the legacy cache.
    """
    return {"removed": [], "errors": []}


def prune_startup_caches() -> dict[str, dict[str, list[str]]]:
    """Run startup cleanup without deleting unverified cache data.

    Neither a missing registry identity, the presence of a
    snapshot metadata file, nor a test-like directory name
    establishes that a cache directory may be deleted.
    """
    empty_result = lambda: {"removed": [], "errors": []}

    return {
        "orphaned_repository_caches": (
            prune_orphaned_repository_caches()
        ),
        "superseded_legacy_repo_caches": empty_result(),
        "test_cache_entries": empty_result(),
    }


# ==========================================================
# STATE
# ==========================================================


def state_dir() -> Path:
    """
    Directory holding user-level UI state and exclude configuration.

    Kept out of the installation directory, which may be read-only.

    Override with the CONTEXTOR_STATE_DIR environment variable.
    """

    return _env_dir("CONTEXTOR_STATE_DIR") or _platform_dir(
        "APPDATA",
        "Contextor",
        "XDG_CONFIG_HOME",
        Path(".config") / "contextor",
    )


# ==========================================================
# HELPERS
# ==========================================================


# Directories never worth indexing, in any analyzed repository.
#
# Single source of truth: the indexer and the exclude configuration used
# to carry overlapping but unequal copies, so which directories were
# skipped depended on which entry point the user came through.
DEFAULT_IGNORED_DIRS = frozenset(
    {
        "__pycache__",
        ".git",
        ".tox",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "venv",
        ".venv",
        "python",
        "Python",
        "node_modules",
        "dist",
        "build",
        ".idea",
        ".vscode",
        "scratch",
        "legacy",
    }
)


def ensure_dir(path: str | Path) -> Path:
    """
    Creates a directory (with parents) and returns it.
    """

    resolved = Path(path)

    resolved.mkdir(parents=True, exist_ok=True)

    return resolved
